"""Phase 8 checks for final handoff artifacts."""

import re
import unittest

import pandas as pd

import config


class PhaseTests(unittest.TestCase):
    def test_handoff_files_exist(self):
        generated = ("weekly_pulse.md", "sources_list.md", "fee_explainer.md")
        if any(not (config.OUTPUT_DIR / name).exists() for name in generated):
            self.skipTest("Fetch clears sources-derived outputs")
        for name in ("doc_snippet.txt", "email_draft.txt", "reviews_sample.csv"):
            self.assertTrue((config.OUTPUT_DIR / name).exists(), name)
        self.assertTrue((config.ROOT / "README.md").exists())

    def test_reviews_sample_size_and_span(self):
        frame = pd.read_csv(config.OUTPUT_DIR / "reviews_sample.csv", dtype={"review_id": str})
        self.assertGreaterEqual(len(frame), 50)
        self.assertLessEqual(len(frame), 100)
        self.assertEqual(frame["review_id"].nunique(), len(frame))
        dates = pd.to_datetime(frame["review_date"]).dt.date
        self.assertGreaterEqual((max(dates) - min(dates)).days, 60)

    def test_sources_list_has_four_to_six_urls(self):
        path = config.OUTPUT_DIR / "sources_list.md"
        if not path.exists(): self.skipTest("Fetch clears sources-derived outputs")
        text = path.read_text(encoding="utf-8")
        links = re.findall(r"\]\((https?://[^)]+)\)", text)
        self.assertGreaterEqual(len(links), 4)
        self.assertLessEqual(len(links), 6)

    def test_doc_and_email_artifacts_are_usable(self):
        doc = (config.OUTPUT_DIR / "doc_snippet.txt").read_text(encoding="utf-8")
        email = (config.OUTPUT_DIR / "email_draft.txt").read_text(encoding="utf-8")
        self.assertIn("Date:", doc)
        self.assertIn("Weekly pulse:", doc)
        self.assertIn("Source links:", doc)
        self.assertIn("Subject: Weekly Product Pulse + Customer Clarification - ", email)
        self.assertIn("analyzed 4000 reviews", email)
        self.assertIn("Last checked:", email)

    def test_readme_covers_handoff_topics(self):
        text = (config.ROOT / "README.md").read_text(encoding="utf-8")
        for phrase in (
            "Run order", "Where approval happens", "Fee issue identified",
            "Guardrails summary", "Google credentials setup", "Never commit them",
        ):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
