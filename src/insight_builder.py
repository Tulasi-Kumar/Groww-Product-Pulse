"""Validation and ID-to-text mapping for Stage 1 insights."""

from datetime import datetime, timezone
import re

import pandas as pd

from config import (
    FEE_CODES_WITH_SOURCES,
    FEE_SIGNAL_PATTERN,
    FEE_TERM_CATALOG,
    MAX_FEE_EVIDENCE_IDS,
    MAX_REVIEW_IDS_PER_THEME,
    MAX_THEMES,
    MIN_FEE_EVIDENCE_IDS,
    PII_PATTERNS,
    QUOTE_COUNT,
    TOP_THEME_COUNT,
)
from src.theme_counts import assign_themes, choose_quotes

PII_RE = re.compile("|".join(f"(?:{p})" for p in PII_PATTERNS), re.I)
FEE_RE = re.compile(FEE_SIGNAL_PATTERN, re.I)


def contains_pii(text: str) -> bool:
    """Detect emails, phone-like numbers, long IDs, and URLs."""
    return bool(PII_RE.search(str(text)))


def safe_reviews(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep only reviews eligible to become labels, quotes, or evidence."""
    return frame[~frame["text"].map(contains_pii)].copy()


def build_insights(
    model: dict, frame: pd.DataFrame, manifest: dict, analyzed_count: int | None = None,
    prompt_count: int | None = None,
) -> dict:
    """Validate model IDs and map them back to CSV-owned review text."""
    by_id = frame.set_index("review_id")
    valid = set(frame["review_id"])
    items = model.get("themes") or []
    if not 3 <= len(items) <= MAX_THEMES:
        raise ValueError("Gemini must propose 3 to 5 themes.")
    allowed_ids = {f"T{i + 1}" for i in range(len(items))}
    themes, assigned = [], set()
    for item in items:
        label = str(item.get("label") or "").strip()
        ids = list(dict.fromkeys(item.get("review_ids") or []))
        theme_id = str(item.get("theme_id") or "")
        if not label or not ids or len(ids) > MAX_REVIEW_IDS_PER_THEME or theme_id not in allowed_ids:
            raise ValueError("Invalid theme label, ID, or review IDs.")
        if any(rid not in valid for rid in ids) or assigned.intersection(ids):
            raise ValueError("Theme review IDs are unknown or assigned twice.")
        assigned.update(ids)
        themes.append({"theme_id": theme_id, "label": label, "review_ids": ids})
    if len({item["theme_id"] for item in themes}) != len(themes):
        raise ValueError("Theme IDs must be unique.")

    assignments = assign_themes(frame, themes)
    for item in themes:
        if not assignments[item["theme_id"]]:
            assignments[item["theme_id"]] = list(item["review_ids"])
    counts = {theme_id: len(ids) for theme_id, ids in assignments.items()}
    ordered = sorted(themes, key=lambda item: (-counts[item["theme_id"]], item["theme_id"]))
    top_ids = [item["theme_id"] for item in ordered[:TOP_THEME_COUNT]]
    for rank, item in enumerate(ordered, 1):
        item["rank"] = rank
        item["review_count"] = counts[item["theme_id"]]

    quotes = choose_quotes(frame, assignments, top_ids)
    if len(quotes) != QUOTE_COUNT:
        raise ValueError("Exactly 3 quotes are required.")
    quote_ids = [quote["review_id"] for quote in quotes]
    model_quote_ids = list(dict.fromkeys(model.get("quote_review_ids") or []))

    fee = model.get("fee_issue")
    if not fee or not fee.get("found"):
        raise ValueError("No fee confusion found in reviews.")
    code = fee.get("fee_code")
    if code not in FEE_TERM_CATALOG or code not in FEE_CODES_WITH_SOURCES:
        raise ValueError("No recognized fee confusion found with official sources.")
    evidence = list(dict.fromkeys(fee.get("evidence_review_ids") or []))
    if not MIN_FEE_EVIDENCE_IDS <= len(evidence) <= MAX_FEE_EVIDENCE_IDS:
        raise ValueError("Fee confusion needs 2 to 3 evidence review IDs.")
    if any(rid not in valid or contains_pii(by_id.at[rid, "text"]) for rid in evidence):
        raise ValueError("Fee evidence IDs must exist and be free of PII.")
    if not any(FEE_RE.search(str(by_id.at[rid, "text"])) for rid in evidence):
        raise ValueError("Fee evidence does not mention a charge or fee.")

    now = datetime.now(timezone.utc)
    checksum = manifest["csv_sha256"][:8]
    start = manifest["start_date"]
    end = manifest["end_date"]
    return {
        "schema_version": "1.0",
        "run_id": f"{checksum}-{start}_to_{end}-{now.strftime('%Y%m%d-%H%M%S')}",
        "generated_at": now.isoformat(timespec="seconds"),
        "source": {
            "app": manifest["app"],
            "package": manifest["package"],
            "csv_path": manifest["csv_path"],
            "csv_sha256": manifest["csv_sha256"],
        },
        "review_window": {
            "start_date": manifest["start_date"],
            "end_date": manifest["end_date"],
        },
        "review_count": int(manifest["row_count"]),
        "prompt_review_count": int(prompt_count or len(frame)),
        "analyzed_review_count": int(analyzed_count or len(frame)),
        "pii_excluded_count": int(manifest["row_count"] - (analyzed_count or len(frame))),
        "theme_model_output": {
            "themes": [
                {"theme_id": t["theme_id"], "label": t["label"], "review_ids": t["review_ids"]}
                for t in ordered
            ],
            "top_theme_ids": top_ids,
            "quote_review_ids": quote_ids,
            "quote_hint_ids": model_quote_ids,
            "fee_issue": {
                "found": True,
                "fee_code": code,
                "evidence_review_ids": evidence,
            },
        },
        "themes": ordered,
        "top_theme_ids": top_ids,
        "quotes": quotes,
        "fee_confusion": {
            "found": True,
            "fee_code": code,
            "fee_label": FEE_TERM_CATALOG[code],
            "evidence_review_ids": evidence,
            "evidence_texts": [str(by_id.at[rid, "text"]) for rid in evidence],
        },
    }
