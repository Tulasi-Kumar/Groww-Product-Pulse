"""Stage 2 comms: deterministic pulse and RAG-grounded fee explainer."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlparse

# Allow direct `python src/generate.py` execution from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from config import (
    COMMS_JSON, FEE_EXPLAINER_MD, INSIGHTS_JSON, MAX_PULSE_WORDS, OUTPUT_DIR,
    PULSE_MD, SOURCES_JSON,
)

NUMBER_RE = re.compile(r"\d+(?:\.\d+)?%?")
ACTION_IDEAS = [
    "Preview brokerage before orders.",
    "Show rate, cap, and minimum.",
    "Embed official-source fee snippet in the app.",
]

# Facts are tied to sentence IDs from outputs/sources.json; code owns all wording.
FEE_BULLETS = [
    ("Groww states that it charges brokerage for executing trades.", ("U1-S3",)),
    ("For equity trading, Groww states a fee of ₹20 or 0.1% of trade value, whichever is lower, with a ₹5 minimum.", ("U1-S4", "U1-S5")),
    ("Groww states that brokerage for equity delivery trades cannot exceed 2.5% of the trade value under SEBI guidelines.", ("U1-S6",)),
    ("Groww lists a flat ₹20 fee per F&O order.", ("U1-S7",)),
    ("SEBI defines brokerage as the commission charged by the broker for a purchase/sale transaction.", ("U5-S169",)),
    ("Groww states that approximate charges can be checked on the order card before placing an order; SEBI states that transaction price and brokerage should be shown separately in the contract note.", ("U4-S9", "U6-S9")),
]


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sentence_index(sources: dict) -> dict:
    index = {}
    for source in sources["sources"]:
        for sentence in source["sentences"]:
            index[sentence["sentence_id"]] = {
                "text": sentence["text"], "url": source["url"], "source_id": source["source_id"]
            }
    return index


def grounded_text(text: str, ids: tuple[str, ...], index: dict) -> str:
    if any(sid not in index for sid in ids):
        return "not stated"
    source_text = " ".join(index[sid]["text"] for sid in ids)
    if any(token not in source_text for token in NUMBER_RE.findall(text)):
        return "not stated"
    return text


def sentence_refs(ids: tuple[str, ...], index: dict) -> str:
    return " (" + ", ".join(sid for sid in ids if sid in index) + ")"


def select_official_links(urls: list[str]) -> list[str]:
    def first(host: str) -> str:
        match = next((url for url in urls if host in urlparse(url).netloc), None)
        if match is None:
            raise ValueError(f"Missing official {host} link.")
        return match
    return [first("groww.in"), first("sebi.gov.in")]


def build_fee_explainer(sources: dict, index: dict) -> dict:
    bullets = [
        {"text": grounded_text(text, ids, index), "sentence_ids": list(ids)}
        for text, ids in FEE_BULLETS
    ]
    cited = dict.fromkeys(sid for bullet in bullets for sid in bullet["sentence_ids"])
    cited_urls = list(dict.fromkeys(index[sid]["url"] for sid in cited if sid in index))
    links = select_official_links(cited_urls)
    lines = ["# Brokerage explainer", "", f"Last checked: {sources['last_checked']}", ""]
    lines += [
        f"- {b['text']} {sentence_refs(tuple(b['sentence_ids']), index)}" for b in bullets
    ]
    lines += ["", f"Official source links: [Groww]({links[0]}) | [SEBI]({links[1]})."]
    return {"markdown": "\n".join(lines), "bullets": bullets, "source_links": links}


def build_pulse(insights: dict, frame: pd.DataFrame, date: str) -> dict:
    by_id = frame.set_index("review_id")
    themes_by_id = {item["theme_id"]: item for item in insights["themes"]}
    themes = [themes_by_id[tid] for tid in insights["top_theme_ids"]]
    review_count = len(frame)
    start_date = str(frame["review_date"].min())
    end_date = str(frame["review_date"].max())
    quotes = [
        {"review_id": item["review_id"], "text": str(by_id.at[item["review_id"], "text"])}
        for item in insights["quotes"]
    ]
    lines = [
        f"# Weekly Product Pulse - {date}", "",
        f"Review window: {start_date} to {end_date}; analyzed {review_count} reviews.",
        "", "**Top themes**",
    ]
    lines += [f"{i}. **{t['label']}** ({t['review_count']} reviews)" for i, t in enumerate(themes, 1)]
    lines += ["", "**Supporting quotes**", ""]
    for quote in quotes:
        lines += [
            f'> "{quote["text"]}" — {by_id.at[quote["review_id"], "review_date"]}', ""
        ]
    lines += [
        f"**Key observation**: {themes[0]['label']} led with "
        f"{themes[0]['review_count']} reviews; brokerage confusion spans "
        f"{len(insights['fee_confusion']['evidence_review_ids'])} reviews.",
        "", "**Action ideas**",
    ]
    lines += [f"{i}. {idea}" for i, idea in enumerate(ACTION_IDEAS, 1)]
    markdown = "\n".join(lines)
    return {
        "markdown": markdown, "word_count": len(markdown.split()),
        "themes": [
            {"theme_id": t["theme_id"], "label": t["label"], "review_count": t["review_count"]}
            for t in themes
        ],
        "quotes": quotes, "action_ideas": ACTION_IDEAS,
    }


def main(path: Path) -> None:
    insights = load_json(INSIGHTS_JSON)
    sources = load_json(SOURCES_JSON)
    frame = pd.read_csv(path, dtype={"review_id": str})
    payload = {
        "schema_version": "1.0", "run_id": insights["run_id"],
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "last_checked": sources["last_checked"],
        "pulse": build_pulse(insights, frame, sources["last_checked"]),
        "fee_explainer": build_fee_explainer(sources, sentence_index(sources)),
    }
    if payload["pulse"]["word_count"] > MAX_PULSE_WORDS:
        raise SystemExit("Weekly pulse exceeds the word limit.")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PULSE_MD.write_text(payload["pulse"]["markdown"] + "\n", encoding="utf-8")
    FEE_EXPLAINER_MD.write_text(payload["fee_explainer"]["markdown"] + "\n", encoding="utf-8")
    COMMS_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote pulse ({payload['pulse']['word_count']} words) and fee explainer")


if __name__ == "__main__":
    if len(sys.argv) != 2: raise SystemExit("Usage: src/generate.py <csv_path>")
    main(Path(sys.argv[1]))
