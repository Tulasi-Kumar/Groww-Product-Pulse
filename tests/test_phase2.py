"""Phase 2 checks for Stage 1 ID mapping, PII exclusion, and fee failure."""

import json
import unittest

import pandas as pd

import config
from src.insight_builder import build_insights, contains_pii, safe_reviews
from src.theme_counts import eligible_quote


def sample_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"review_id": "r1", "text": "Brokerage charge is high", "rating": 2, "review_date": "2026-11-29"},
            {"review_id": "r2", "text": "Why was commission deducted?", "rating": 1, "review_date": "2026-11-28"},
            {"review_id": "r3", "text": "App crashes on login", "rating": 1, "review_date": "2026-11-27"},
            {"review_id": "r4", "text": "Support reply is slow", "rating": 2, "review_date": "2026-11-26"},
        ]
    )


def sample_manifest() -> dict:
    return {
        "app": "Groww",
        "package": "com.nextbillion.groww",
        "csv_path": config.active_reviews_csv().relative_to(config.ROOT).as_posix(),
        "csv_sha256": "abc123def456",
        "start_date": "2026-11-26",
        "end_date": "2026-11-29",
        "row_count": 4,
    }


def sample_model() -> dict:
    return {
        "themes": [
            {"theme_id": "T1", "label": "Fee confusion", "review_ids": ["r1", "r2"]},
            {"theme_id": "T2", "label": "App crashes", "review_ids": ["r3"]},
            {"theme_id": "T3", "label": "Slow support", "review_ids": ["r4"]},
        ],
        "top_theme_ids": ["T1", "T2", "T3"],
        "quote_review_ids": ["r1", "r3", "r4"],
        "fee_issue": {"found": True, "fee_code": "brokerage", "evidence_review_ids": ["r1", "r2"]},
    }


class PhaseTests(unittest.TestCase):
    def test_pii_reviews_are_excluded(self):
        frame = sample_frame()
        frame.loc[len(frame)] = {
            "review_id": "p1",
            "text": "Email me at test.user@example.com",
            "rating": 1,
            "review_date": "2026-11-25",
        }
        self.assertTrue(contains_pii(frame.loc[3, "text"] + " 9876543210"))
        self.assertEqual(set(safe_reviews(frame)["review_id"]), {"r1", "r2", "r3", "r4"})

    def test_build_insights_uses_model_labels_and_csv_text(self):
        frame = sample_frame()
        insights = build_insights(sample_model(), frame, sample_manifest())
        self.assertEqual([theme["label"] for theme in insights["themes"][:1]], ["Fee confusion"])
        self.assertEqual(insights["top_theme_ids"], ["T1", "T2", "T3"])
        self.assertEqual(insights["quotes"][0]["text"], "Brokerage charge is high")
        self.assertEqual(
            insights["fee_confusion"]["evidence_texts"],
            ["Brokerage charge is high", "Why was commission deducted?"],
        )
        self.assertEqual(insights["fee_confusion"]["fee_label"], "Brokerage")
        self.assertFalse(any(contains_pii(quote["text"]) for quote in insights["quotes"]))

    def test_pii_quote_id_is_rejected(self):
        frame = sample_frame()
        frame.loc[len(frame)] = {
            "review_id": "p1",
            "text": "Call 9876543210 about my account",
            "rating": 1,
            "review_date": "2026-11-25",
        }
        model = sample_model()
        model["themes"][0]["review_ids"].append("p1")
        model["quote_review_ids"][0] = "p1"
        insights = build_insights(model, frame, sample_manifest())
        self.assertNotIn("p1", [quote["review_id"] for quote in insights["quotes"]])
        self.assertFalse(any("9876543210" in quote["text"] for quote in insights["quotes"]))

    def test_no_fee_confusion_fails_clearly(self):
        model = sample_model()
        model["fee_issue"] = None
        with self.assertRaisesRegex(ValueError, "No fee confusion found"):
            build_insights(model, sample_frame(), sample_manifest())

    def test_top_themes_use_corpus_counts_not_model_hint(self):
        model = sample_model()
        model["top_theme_ids"] = ["T1", "T1", "T1"]
        insights = build_insights(model, sample_frame(), sample_manifest())
        self.assertEqual(insights["top_theme_ids"], ["T1", "T2", "T3"])
        self.assertEqual([t["review_count"] for t in insights["themes"]], [2, 1, 1])

    def test_quote_excludes_people_and_legal_cases(self):
        self.assertFalse(eligible_quote("Ranjana Priya case took a year."))
        self.assertFalse(eligible_quote("I took legal action against the broker."))
        self.assertTrue(eligible_quote("Brokerage charge is high."))

    def test_unknown_fee_code_fails(self):
        model = sample_model()
        model["fee_issue"]["fee_code"] = "unknown_fee"
        with self.assertRaisesRegex(ValueError, "recognized fee confusion"):
            build_insights(model, sample_frame(), sample_manifest())

    def test_fee_code_without_official_sources_fails(self):
        model = sample_model()
        model["fee_issue"]["fee_code"] = "dp_charges"
        with self.assertRaisesRegex(ValueError, "official sources"):
            build_insights(model, sample_frame(), sample_manifest())

    def test_generated_insights_match_csv(self):
        if not config.INSIGHTS_JSON.exists():
            self.skipTest("Run src/themes.py first")
        data = json.loads(config.INSIGHTS_JSON.read_text(encoding="utf-8"))
        by_id = pd.read_csv(config.active_reviews_csv(), dtype={"review_id": str}).set_index("review_id")
        self.assertLessEqual(len(data["themes"]), 5)
        self.assertEqual(len(data["quotes"]), 3)
        self.assertTrue(data["fee_confusion"]["found"])
        for quote in data["quotes"]:
            words = len(quote["text"].split())
            self.assertEqual(quote["text"], by_id.at[quote["review_id"], "text"])
            self.assertFalse(contains_pii(quote["text"]))
            self.assertTrue(eligible_quote(quote["text"]))
            self.assertGreaterEqual(words, config.QUOTE_MIN_WORDS)
            self.assertLess(words, config.QUOTE_MAX_WORDS)
        fee = data["fee_confusion"]
        for review_id, text in zip(fee["evidence_review_ids"], fee["evidence_texts"]):
            self.assertEqual(text, by_id.at[review_id, "text"])


if __name__ == "__main__":
    unittest.main()
