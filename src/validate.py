"""Stage 2 validation checklist for pulse, quotes, links, and source numbers."""

import json
from pathlib import Path
import re
import sys

# Allow direct `python src/validate.py` execution from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from config import (
    COMMS_JSON, FEE_EXPLAINER_MD, INSIGHTS_JSON, MAX_EXPLAINER_BULLETS,
    MAX_PULSE_WORDS, MAX_THEMES, OFFICIAL_SOURCE_URLS, PULSE_MD,
    SOURCES_JSON,
)

LINK_RE = re.compile(r"\[[^\]]+\]\((https?://[^)]+)\)")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?%?")


def load_json(path: Path) -> dict:
    """Read a JSON handoff file."""
    return json.loads(path.read_text(encoding="utf-8"))


def markdown_links(text: str) -> set[str]:
    """Extract HTTP links from Markdown."""
    return set(LINK_RE.findall(text))


def bullet_lines(text: str) -> list[str]:
    """Extract top-level Markdown bullet text."""
    return [line[2:].strip() for line in text.splitlines() if line.startswith("- ")]


def sentence_index(sources: dict) -> dict:
    """Index source sentences by ID for claim checks."""
    return {
        sentence["sentence_id"]: sentence["text"]
        for source in sources["sources"]
        for sentence in source["sentences"]
    }


def validate(comms: dict, insights: dict, sources: dict, frame: pd.DataFrame,
             pulse_md: str, explainer_md: str) -> list[str]:
    """Return all checklist failures; an empty list means the outputs pass."""
    errors = []
    pulse = comms["pulse"]
    explainer = comms["fee_explainer"]
    if comms["run_id"] != insights["run_id"]:
        errors.append("Comms run_id does not match insights.json")
    if len(pulse_md.split()) > MAX_PULSE_WORDS:
        errors.append(f"Pulse exceeds {MAX_PULSE_WORDS} words")
    if len(pulse["themes"]) > MAX_THEMES:
        errors.append(f"Pulse has more than {MAX_THEMES} themes")

    by_id = frame.set_index("review_id")
    for quote in pulse["quotes"]:
        rid = quote["review_id"]
        if rid not in by_id.index:
            errors.append(f"Quote review ID missing from CSV: {rid}")
            continue
        if quote["text"] != str(by_id.at[rid, "text"]):
            errors.append(f"Quote text is not verbatim: {rid}")
        if quote["text"] not in pulse_md:
            errors.append(f"Quote text is absent from pulse: {rid}")

    bullets = bullet_lines(explainer_md)
    if len(bullets) != len(explainer["bullets"]) or len(bullets) > MAX_EXPLAINER_BULLETS:
        errors.append(f"Explainer must have at most {MAX_EXPLAINER_BULLETS} bullets")
    links = markdown_links(explainer_md)
    if len(links) != 2:
        errors.append("Explainer must have exactly 2 official source links")
    if sum("groww.in" in link for link in links) != 1:
        errors.append("Explainer must have exactly 1 Groww link")
    if sum("sebi.gov.in" in link for link in links) != 1:
        errors.append("Explainer must have exactly 1 SEBI link")
    if any(link not in OFFICIAL_SOURCE_URLS for link in links):
        errors.append("Explainer contains a link outside the allowlist")
    if "Last checked" not in explainer_md:
        errors.append("Explainer is missing Last checked")
    if f"Last checked: {sources['last_checked']}" not in explainer_md:
        errors.append("Explainer is missing the correct Last checked date")

    index = sentence_index(sources)
    for bullet in explainer["bullets"]:
        ids = bullet["sentence_ids"]
        if not ids or any(sid not in index for sid in ids):
            errors.append(f"Unknown source sentence ID: {ids}")
            continue
        if bullet["text"] not in explainer_md:
            errors.append(f"Bullet text is absent from explainer: {bullet['text']}")
        if bullet["text"] == "not stated":
            continue
        cited_text = " ".join(index[sid] for sid in ids)
        for token in NUMBER_RE.findall(bullet["text"]):
            if token not in cited_text:
                errors.append(f"Unsourced number in bullet: {token}")
    return errors


def main(path: Path) -> None:
    """Validate generated outputs and fail with a readable checklist."""
    comms = load_json(COMMS_JSON)
    insights = load_json(INSIGHTS_JSON)
    sources = load_json(SOURCES_JSON)
    frame = pd.read_csv(path, dtype={"review_id": str})
    errors = validate(
        comms, insights, sources, frame,
        PULSE_MD.read_text(encoding="utf-8"),
        FEE_EXPLAINER_MD.read_text(encoding="utf-8"),
    )
    if errors:
        raise SystemExit("Validation failed:\n- " + "\n- ".join(errors))
    print(f"Validation passed: {comms['pulse']['word_count']} words, "
          f"{len(comms['fee_explainer']['bullets'])} bullets")


if __name__ == "__main__":
    if len(sys.argv) != 2: raise SystemExit("Usage: src/validate.py <csv_path>")
    main(Path(sys.argv[1]))
