"""Stage 1 runner: Gemini proposes labels and IDs in chunks; code owns quote text."""
import hashlib, json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
import pandas as pd
from google import genai
from google.genai import types
from config import (
    FEE_CODES_WITH_SOURCES, GEMINI_MAX_OUTPUT_TOKENS, GEMINI_MODEL, GEMINI_TEMPERATURE,
    INSIGHTS_JSON, MAX_FEE_EVIDENCE_IDS, MAX_REVIEW_IDS_PER_THEME, MAX_THEMES,
    MIN_FEE_EVIDENCE_IDS, OUTPUT_DIR, QUOTE_COUNT, REVIEW_PROMPT_TEXT_CHARS, ROOT,
    STAGE1_CHUNK_SIZE, STAGE1_MODELS_JSON, STAGE1_REVIEW_LIMIT, TOP_THEME_COUNT,
)
from src.insight_builder import build_insights, safe_reviews
JSON_RETRIES = 2
QUOTA_RETRIES = 6
RETRY_TOKENS = ("429", "503", "quota", "unavailable", "overloaded", "high demand")
def load_inputs(path: Path) -> tuple[pd.DataFrame, dict]:
    """Load only the selected-range review CSV and its manifest."""
    frame = pd.read_csv(path, dtype={"review_id": str})
    manifest = json.loads((OUTPUT_DIR / "reviews_manifest.json").read_text(encoding="utf-8"))
    return frame, manifest
def prompt_sample(frame: pd.DataFrame) -> pd.DataFrame:
    """Pick evenly spaced eligible reviews so prompts stay small but span the window."""
    limit = min(len(frame), STAGE1_REVIEW_LIMIT)
    if limit == len(frame):
        return frame.reset_index(drop=True)
    last = len(frame) - 1
    indices = sorted({(i * last) // (limit - 1) for i in range(limit)})
    return frame.iloc[indices].reset_index(drop=True)


def cache_key(path: Path, manifest: dict) -> dict:
    """Identify checkpoint models tied to one CSV, date range, and prompt shape."""
    return {
        "csv_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "start_date": manifest["start_date"], "end_date": manifest["end_date"],
        "model": GEMINI_MODEL, "chunk_size": STAGE1_CHUNK_SIZE,
        "prompt_limit": STAGE1_REVIEW_LIMIT, "prompt_chars": REVIEW_PROMPT_TEXT_CHARS,
        "fee_codes": ",".join(FEE_CODES_WITH_SOURCES),
    }
def load_saved_models(key: dict) -> list[dict]:
    """Load checkpointed chunk models only when the key matches exactly."""
    if not STAGE1_MODELS_JSON.exists(): return []
    data = json.loads(STAGE1_MODELS_JSON.read_text(encoding="utf-8"))
    return list(data["models"]) if all(data.get(name) == value for name, value in key.items()) else []
def save_models(key: dict, models: list[dict]) -> None:
    """Checkpoint successful chunk models after every Gemini call."""
    STAGE1_MODELS_JSON.write_text(json.dumps({**key, "models": models}, indent=2) + "\n", encoding="utf-8")
def build_prompt(frame: pd.DataFrame) -> str:
    """Build an ID-only prompt for one review chunk."""
    lines = []
    for row in frame.itertuples(index=False):
        text = str(row.text)[:REVIEW_PROMPT_TEXT_CHARS].replace("\n", " ")
        lines.append(json.dumps({"review_id": row.review_id, "text": text}))
    codes = ", ".join(FEE_CODES_WITH_SOURCES)
    shape = (
        '{"themes":[{"theme_id":"T1","label":"Short label","review_ids":["id"]}],'
        '"top_theme_ids":["T1","T2","T3"],"quote_review_ids":["id","id","id"],'
        '"fee_issue":{"found":true,"fee_code":"brokerage","evidence_review_ids":["id","id"]}}'
    )
    return f"""Analyze these Groww Play Store reviews. Return JSON only. Do not write quotes.
Propose at most {MAX_THEMES} short theme labels and assign {MIN_FEE_EVIDENCE_IDS}-{MAX_REVIEW_IDS_PER_THEME} representative REVIEW IDs per theme.
Pick the top {TOP_THEME_COUNT} theme IDs in descending assigned-count order and {QUOTE_COUNT} quote IDs, one per top theme.
Pick one recurring fee/charge confusion with a fee_code from [{codes}] and {MIN_FEE_EVIDENCE_IDS}-{MAX_FEE_EVIDENCE_IDS} evidence IDs. If none exists, return null.
Use only labels, theme IDs, and review IDs from this chunk. Never return review text.
JSON SHAPE: {shape}
REVIEWS:\n{chr(10).join(lines)}"""
def validate_model(model: dict) -> dict:
    """Validate parsed JSON shape before merging."""
    if not isinstance(model, dict) or not isinstance(model.get("themes"), list): raise ValueError("Gemini JSON must contain a themes list.")
    for item in model["themes"]:
        if not isinstance(item, dict) or not str(item.get("label") or "").strip() or not isinstance(item.get("review_ids"), list):
            raise ValueError("Gemini theme item is invalid.")
    fee = model.get("fee_issue")
    if fee is not None and not isinstance(fee, dict): raise ValueError("Gemini fee_issue must be an object or null.")
    return model
def call_gemini(prompt: str) -> dict:
    """Call Gemini at temperature 0 with quota and bad-JSON retries."""
    load_dotenv(ROOT / ".env")
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")): raise SystemExit("Missing GEMINI_API_KEY in .env")
    client = genai.Client()
    for attempt in range(QUOTA_RETRIES):
        try:
            response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt, config=types.GenerateContentConfig(temperature=GEMINI_TEMPERATURE, max_output_tokens=GEMINI_MAX_OUTPUT_TOKENS, response_mime_type="application/json"))
            text = response.text.strip()
            if text.startswith("```"): text = text.split("```")[1].removeprefix("json").strip()
            try: return validate_model(json.loads(text))
            except (json.JSONDecodeError, ValueError):
                if attempt >= JSON_RETRIES - 1: raise
                time.sleep(2 ** attempt)
        except SystemExit: raise
        except Exception as exc:
            message = str(exc).lower()
            transient = any(token in message for token in RETRY_TOKENS)
            if transient and attempt < QUOTA_RETRIES - 1:
                time.sleep(min(2 ** attempt, 20))
                continue
            raise
    raise RuntimeError("Gemini retries exhausted.")
def merge_models(models: list[dict]) -> dict:
    """Merge chunk labels and IDs into one deterministic model payload."""
    themes, fee_counts, evidence, quotes = {}, {}, [], []
    for model in models:
        for item in model["themes"]:
            label = str(item["label"]).strip()
            key = label.lower()
            entry = themes.setdefault(key, {"label": label, "review_ids": []})
            for rid in item["review_ids"]:
                rid = str(rid)
                if rid not in entry["review_ids"]: entry["review_ids"].append(rid)
        fee = model.get("fee_issue") or {}
        if fee.get("found") and fee.get("fee_code"):
            code = str(fee["fee_code"])
            fee_counts[code] = fee_counts.get(code, 0) + 1
            evidence += [str(rid) for rid in fee.get("evidence_review_ids") or []]
        quotes += [str(rid) for rid in model.get("quote_review_ids") or []]
    ordered = sorted(themes.values(), key=lambda item: (-len(item["review_ids"]), item["label"]))[:MAX_THEMES]
    if len(ordered) < 3: raise ValueError("Gemini produced fewer than 3 themes across chunks.")
    merged_themes = [{"theme_id": f"T{i + 1}", "label": item["label"], "review_ids": item["review_ids"][:MAX_REVIEW_IDS_PER_THEME]} for i, item in enumerate(ordered)]
    code = max(fee_counts, key=fee_counts.get) if fee_counts else None
    return {
        "themes": merged_themes,
        "top_theme_ids": [item["theme_id"] for item in merged_themes[:TOP_THEME_COUNT]],
        "quote_review_ids": list(dict.fromkeys(quotes))[:QUOTE_COUNT],
        "fee_issue": {"found": bool(code), "fee_code": code, "evidence_review_ids": list(dict.fromkeys(evidence))[:MAX_FEE_EVIDENCE_IDS]},
    }
def main(path: Path) -> None:
    """Generate insights.json from chunked Gemini calls and selected CSV."""
    frame, manifest = load_inputs(path)
    safe = safe_reviews(frame)
    if len(safe) < QUOTE_COUNT: raise SystemExit("Fewer than 3 PII-free reviews are available.")
    prompt_frame = prompt_sample(safe)
    chunk_count = (len(prompt_frame) + STAGE1_CHUNK_SIZE - 1) // STAGE1_CHUNK_SIZE
    key = cache_key(path, manifest)
    models = load_saved_models(key)[:chunk_count]
    for number in range(len(models), chunk_count):
        chunk = prompt_frame.iloc[number * STAGE1_CHUNK_SIZE:(number + 1) * STAGE1_CHUNK_SIZE]
        print(f"Stage 1 chunk {number + 1}/{chunk_count}: {len(chunk)} reviews", flush=True)
        models.append(call_gemini(build_prompt(chunk)))
        save_models(key, models)
    model = merge_models(models)
    try:
        insights = build_insights(model, safe, manifest, analyzed_count=len(safe), prompt_count=len(prompt_frame))
    except (ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Stage 1 failed: {exc}") from exc
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    INSIGHTS_JSON.write_text(json.dumps(insights, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {INSIGHTS_JSON} with {len(insights['themes'])} themes")
if __name__ == "__main__":
    if len(sys.argv) != 2: raise SystemExit("Usage: src/themes.py <csv_path>")
    main(Path(sys.argv[1]))
