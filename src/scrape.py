"""Stage 1 data collection for a selected Groww review date range."""
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from google_play_scraper import Sort, reviews
from config import APP, DATA_DIR, MAX_FETCH_ROWS, MAX_REVIEW_ROWS, OUTPUT_DIR, REVIEW_PAGE_SIZE, REVIEWS_MANIFEST_JSON, ROOT
CSV_COLUMNS = ["review_id", "review_date", "rating", "text", "helpful_count", "app_version", "scraped_at"]
def fetch_range(start: date, end: date) -> pd.DataFrame:
    """Page newest-first until a batch contains reviews older than start."""
    rows, seen, token = [], set(), None
    scraped_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    while len(rows) < MAX_FETCH_ROWS:
        batch, token = reviews(APP["package"], lang=APP["language"], country=APP["country"], sort=Sort.NEWEST, count=REVIEW_PAGE_SIZE, continuation_token=token)
        if not batch: break
        batch_dates = []
        for item in batch:
            at = item.get("at")
            if at is None: continue
            at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
            day = at.date()
            batch_dates.append(day)
            if day > end: continue
            if day < start: continue
            review_id = str(item["reviewId"])
            text = item.get("content") or ""
            if review_id in seen or not text.strip(): continue
            seen.add(review_id)
            rows.append({"review_id": review_id, "review_date": day.isoformat(), "rating": int(item["score"]), "text": text, "helpful_count": int(item.get("helpfulCount") or 0), "app_version": item.get("appVersion") or "", "scraped_at": scraped_at})
            if len(rows) >= MAX_FETCH_ROWS: break
        if batch_dates and min(batch_dates) < start: break
        if not token: break
    return pd.DataFrame(rows, columns=CSV_COLUMNS)
def cap_reviews(frame: pd.DataFrame) -> pd.DataFrame:
    """Sample evenly across calendar weeks down to the row cap."""
    frame = frame.sort_values("review_date", ascending=False).reset_index(drop=True)
    if len(frame) <= MAX_REVIEW_ROWS: return frame
    dates = pd.to_datetime(frame["review_date"])
    week = ((dates - dates.min()).dt.days // 7)
    picked = []
    for _, group in frame.groupby(week, sort=True):
        quota = max(1, int(round(len(group) * MAX_REVIEW_ROWS / len(frame))))
        indices = [int(i * (len(group) - 1) / max(1, quota - 1)) for i in range(quota)]
        picked.extend(group.iloc[indices].to_dict("records"))
    out = pd.DataFrame(picked, columns=CSV_COLUMNS)
    if len(out) <= MAX_REVIEW_ROWS: return out
    last = len(out) - 1
    indices = sorted({(i * last) // (MAX_REVIEW_ROWS - 1) for i in range(MAX_REVIEW_ROWS)})
    return out.iloc[indices].copy()
def span_days(frame: pd.DataFrame) -> int:
    dates = pd.to_datetime(frame["review_date"]).dt.date
    return int((max(dates) - min(dates)).days)
def write_outputs(frame: pd.DataFrame, path: Path, start: date, end: date) -> dict:
    """Write the selected-range CSV and its checksum manifest."""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    frame.sort_values("review_date", ascending=False).to_csv(path, index=False, encoding="utf-8")
    manifest = {
        "app": APP["name"], "package": APP["package"], "row_count": int(len(frame)),
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "window_days": (end - start).days, "window_weeks": (end - start).days // 7,
        "row_cap": MAX_REVIEW_ROWS, "span_days": span_days(frame),
        "csv_path": path.relative_to(ROOT).as_posix(), "csv_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    REVIEWS_MANIFEST_JSON.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
def main(path: Path, start: date, end: date) -> None:
    """Run the range scrape and print a short summary."""
    frame = cap_reviews(fetch_range(start, end))
    if frame.empty: raise SystemExit(f"No reviews found from {start} to {end}.")
    manifest = write_outputs(frame, path, start, end)
    dates = pd.to_datetime(frame["review_date"]).dt.date
    print(f"Wrote {manifest['row_count']} reviews to {path}; min {min(dates)}; max {max(dates)}")
if __name__ == "__main__":
    if len(sys.argv) != 4: raise SystemExit("Usage: src/scrape.py <csv_path> <start> <end>")
    main(Path(sys.argv[1]), date.fromisoformat(sys.argv[2]), date.fromisoformat(sys.argv[3]))
