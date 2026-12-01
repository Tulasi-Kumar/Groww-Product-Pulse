"""Stage 3 official source RAG: fetch allowlisted pages and store grounded text."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlparse

# Allow direct `python src/sources.py` execution from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bs4 import BeautifulSoup
import requests

from config import (
    ALLOWED_SOURCE_DOMAINS,
    INSIGHTS_JSON,
    LOCAL_SOURCE_FILES,
    OFFICIAL_SOURCE_URLS,
    OUTPUT_DIR,
    REQUEST_TIMEOUT,
    ROOT,
    SOURCE_MIN_TEXT_CHARS,
    SOURCES_JSON,
    SOURCES_LIST_MD,
    SOURCE_URLS_BY_FEE_CODE,
    USER_AGENT,
)

SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
USABLE_STATUSES = {"ok", "local_file"}


def select_source_urls(insights: dict) -> list[str]:
    code = insights.get("fee_confusion", {}).get("fee_code")
    urls = SOURCE_URLS_BY_FEE_CODE.get(code)
    if not urls:
        raise SystemExit(f"No source allowlist configured for fee code: {code}")
    if not 4 <= len(urls) <= 6 or len(set(urls)) != len(urls):
        raise SystemExit("Source allowlist must contain 4-6 unique URLs.")
    for url in urls:
        host = urlparse(url).netloc.removeprefix("www.")
        if url not in OFFICIAL_SOURCE_URLS or host not in ALLOWED_SOURCE_DOMAINS:
            raise SystemExit(f"URL outside finalized allowlist: {url}")
    return urls


def extract_text(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "noscript"]):
        tag.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    lines = [line.strip() for line in soup.get_text("\n").splitlines()]
    return title, "\n".join(line for line in lines if line)


def fetch_page(url: str) -> dict:
    checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        response = requests.get(
            url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT
        )
        title, text = extract_text(response.text)
        http_status = response.status_code
        if http_status == 200 and len(text) >= SOURCE_MIN_TEXT_CHARS:
            status, error = "ok", ""
        elif http_status != 200:
            status, error = "http_error", f"HTTP {http_status}"
        else:
            status, error = "needs_local_text", "No readable text"
    except requests.RequestException as exc:
        title, text, http_status = "", "", None
        status, error = "failed", str(exc)
    if status not in USABLE_STATUSES and url in LOCAL_SOURCE_FILES:
        path = Path(LOCAL_SOURCE_FILES[url])
        path = path if path.is_absolute() else ROOT / path
        if path.exists():
            title = path.stem
            text = path.read_text(encoding="utf-8")
            status, error = "local_file", ""
        else:
            error = f"{error}; local file missing: {path}"
    return {
        "url": url,
        "title": title,
        "status": status,
        "http_status": http_status,
        "fetched_at": checked_at,
        "text": text,
        "error": error,
    }


def build_record(position: int, url: str, fetch: dict) -> dict:
    source_id = f"U{position}"
    text = fetch["text"]
    parts = [part.strip() for part in SENTENCE_RE.split(text)]
    sentences = [
        {"sentence_id": f"{source_id}-S{index}", "text": part}
        for index, part in enumerate((p for p in parts if len(p) >= 20), 1)
    ]
    return {
        "source_id": source_id,
        "url": url,
        "title": fetch["title"],
        "status": fetch["status"],
        "http_status": fetch["http_status"],
        "fetched_at": fetch["fetched_at"],
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "text": text,
        "sentences": sentences,
        "error": fetch["error"],
    }


def write_source_list(records: list[dict]) -> None:
    lines = ["# Official source list", ""]
    lines += [f"{i}. [{r['title'] or r['url']}]({r['url']}) — {r['status']}"
              for i, r in enumerate(records, 1)]
    SOURCES_LIST_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    insights = json.loads(INSIGHTS_JSON.read_text(encoding="utf-8"))
    urls = select_source_urls(insights)
    with ThreadPoolExecutor(max_workers=len(urls)) as pool:
        fetches = list(pool.map(fetch_page, urls))
    records = [build_record(i, url, fetch) for i, (url, fetch) in enumerate(zip(urls, fetches), 1)]
    payload = {
        "schema_version": "1.0",
        "run_id": insights["run_id"],
        "fee_issue": {
            "fee_code": insights["fee_confusion"]["fee_code"],
            "fee_label": insights["fee_confusion"]["fee_label"]},
        "last_checked": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "allowlist_sha256": hashlib.sha256("\n".join(urls).encode("utf-8")).hexdigest(),
        "sources": records,
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SOURCES_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    write_source_list(records)
    for record in records:
        print(f"{record['status']}: {record['url']}")
    usable = sum(record["status"] in USABLE_STATUSES for record in records)
    print(f"Usable sources: {usable}/{len(records)}")
    if usable < 2:
        raise SystemExit("Fewer than 2 usable official sources.")

if __name__ == "__main__":
    main()
