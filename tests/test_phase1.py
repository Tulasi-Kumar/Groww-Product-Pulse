"""Phase 0 and Phase 1 checks; no network calls are made here."""

from datetime import date
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import urlparse

import pandas as pd
import requests

import config
from src import sources

REQUIRED_COLUMNS = {
    "review_id",
    "review_date",
    "rating",
    "text",
    "helpful_count",
    "app_version",
    "scraped_at",
}
ALLOWED_PROBE_STATUSES = {"ok", "local_file", "needs_local_text", "http_error"}


class PhaseTests(unittest.TestCase):
    def test_config_contains_approved_setup(self):
        self.assertEqual(config.APP["package"], "com.nextbillion.groww")
        self.assertGreaterEqual(len(config.OFFICIAL_SOURCE_URLS), 4)
        self.assertLessEqual(len(config.OFFICIAL_SOURCE_URLS), 6)
        self.assertEqual(config.REVIEW_WINDOW_DAYS, 70)
        self.assertEqual(config.MAX_REVIEW_ROWS, 4000)
        self.assertFalse(hasattr(config, "THEME_CATALOG"))
        self.assertTrue(config.FEE_TERM_CATALOG)
        for url, path in config.LOCAL_SOURCE_FILES.items():
            self.assertIn(url, config.OFFICIAL_SOURCE_URLS)
            self.assertTrue(Path(path).exists(), f"Missing saved text: {path}")

    def test_reviews_csv_is_valid(self):
        frame = pd.read_csv(config.active_reviews_csv(), dtype={"review_id": str})
        self.assertTrue(REQUIRED_COLUMNS.issubset(frame.columns))
        self.assertGreater(len(frame), 0)
        self.assertEqual(frame["review_id"].nunique(), len(frame))
        self.assertTrue(frame["text"].astype(str).str.strip().ne("").all())
        dates = pd.to_datetime(frame["review_date"]).dt.date
        span = (max(dates) - min(dates)).days
        self.assertGreaterEqual(span, config.REVIEW_WINDOW_DAYS - 7)
        self.assertLessEqual(span, config.REVIEW_WINDOW_DAYS)
        self.assertLessEqual((date.today() - max(dates)).days, 7)
        self.assertLessEqual(len(frame), config.MAX_REVIEW_ROWS)

    def test_manifest_matches_csv(self):
        manifest = json.loads(config.REVIEWS_MANIFEST_JSON.read_text(encoding="utf-8"))
        digest = hashlib.sha256(config.active_reviews_csv().read_bytes()).hexdigest()
        self.assertEqual(manifest["csv_sha256"], digest)
        frame = pd.read_csv(config.active_reviews_csv())
        self.assertEqual(manifest["row_count"], len(frame))
        self.assertEqual(manifest["window_days"], config.REVIEW_WINDOW_DAYS)

    def test_source_probe_is_valid(self):
        results = json.loads(config.SOURCE_PROBE_JSON.read_text(encoding="utf-8"))
        self.assertTrue(results)
        self.assertTrue(all(item["status"] in ALLOWED_PROBE_STATUSES for item in results))
        for item in results:
            host = urlparse(item["url"]).netloc.removeprefix("www.")
            self.assertIn(host, config.ALLOWED_SOURCE_DOMAINS)

    def test_saved_text_fallback_for_js_pages(self):
        url = config.OFFICIAL_SOURCE_URLS[0]
        with TemporaryDirectory() as folder:
            saved = Path(folder) / "saved_page.txt"
            saved.write_text("Saved official text for JS-rendered page.", encoding="utf-8")
            expected_chars = len(saved.read_text(encoding="utf-8"))
            original_map = sources.LOCAL_SOURCE_FILES
            original_get = sources.requests.get
            sources.LOCAL_SOURCE_FILES = {url: saved}
            sources.requests.get = lambda *args, **kwargs: (_ for _ in ()).throw(
                requests.RequestException("offline")
            )
            try:
                result = sources.fetch_page(url)
            finally:
                sources.LOCAL_SOURCE_FILES = original_map
                sources.requests.get = original_get
        self.assertEqual(result["status"], "local_file")
        self.assertEqual(len(result["text"]), expected_chars)


if __name__ == "__main__":
    unittest.main()
