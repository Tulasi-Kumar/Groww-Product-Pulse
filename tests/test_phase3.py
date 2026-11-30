"""Phase 3 checks for fee-based source selection and grounded source records."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import requests

import config
from src import sources


def sample_insights() -> dict:
    return {
        "run_id": "test-run",
        "fee_confusion": {"fee_code": "brokerage", "fee_label": "Brokerage"},
    }


class PhaseTests(unittest.TestCase):
    def test_fee_code_selects_final_allowlist(self):
        urls = sources.select_source_urls(sample_insights())
        self.assertEqual(urls, config.OFFICIAL_SOURCE_URLS)
        self.assertTrue(4 <= len(urls) <= 6)
        for url in urls:
            host = urlparse_host(url)
            self.assertIn(host, config.ALLOWED_SOURCE_DOMAINS)

    def test_extract_text_strips_html(self):
        html = "<html><head><title>Fees</title></head><body><script>bad()</script><p>Groww charges brokerage.</p></body></html>"
        title, text = sources.extract_text(html)
        self.assertEqual(title, "Fees")
        self.assertIn("Groww charges brokerage.", text)
        self.assertNotIn("bad()", text)

    def test_build_record_adds_hash_and_sentence_ids(self):
        text = "Groww charges a brokerage fee for trades. The charge is shown in the contract note."
        fetch = {
            "title": "Fees",
            "status": "ok",
            "http_status": 200,
            "fetched_at": "2026-11-30T00:00:00+00:00",
            "text": text,
            "error": "",
        }
        record = sources.build_record(1, config.OFFICIAL_SOURCE_URLS[0], fetch)
        self.assertEqual(record["source_id"], "U1")
        self.assertEqual(record["text_sha256"], hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual([s["sentence_id"] for s in record["sentences"]], ["U1-S1", "U1-S2"])

    def test_local_file_fallback_when_fetch_fails(self):
        url = config.OFFICIAL_SOURCE_URLS[0]
        with TemporaryDirectory() as folder:
            saved = Path(folder) / "saved_brokerage.txt"
            saved.write_text("Saved official brokerage text.", encoding="utf-8")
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
        self.assertEqual(result["text"], "Saved official brokerage text.")

    def test_sources_list_has_full_allowlist(self):
        path = config.ROOT / "outputs" / "sources_list.md"
        if not path.exists(): self.skipTest("Fetch clears sources-derived outputs")
        text = path.read_text(encoding="utf-8")
        self.assertIn("# Official source list", text)
        for url in config.OFFICIAL_SOURCE_URLS:
            self.assertIn(url, text)

    def test_sources_output_matches_allowlist(self):
        if not config.SOURCES_JSON.exists():
            self.skipTest("Run src/sources.py first")
        data = json.loads(config.SOURCES_JSON.read_text(encoding="utf-8"))
        self.assertEqual(data["fee_issue"]["fee_code"], "brokerage")
        self.assertEqual([s["url"] for s in data["sources"]], config.OFFICIAL_SOURCE_URLS)
        usable = 0
        sentence_ids = []
        for source in data["sources"]:
            if source["status"] in sources.USABLE_STATUSES:
                usable += 1
            self.assertEqual(
                source["text_sha256"],
                hashlib.sha256(source["text"].encode("utf-8")).hexdigest(),
            )
            for sentence in source["sentences"]:
                self.assertTrue(sentence["sentence_id"].startswith(source["source_id"] + "-S"))
                sentence_ids.append(sentence["sentence_id"])
        self.assertGreaterEqual(usable, 2)
        self.assertEqual(len(sentence_ids), len(set(sentence_ids)))


def urlparse_host(url: str) -> str:
    from urllib.parse import urlparse

    return urlparse(url).netloc.removeprefix("www.")


if __name__ == "__main__":
    unittest.main()
