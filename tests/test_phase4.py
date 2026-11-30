"""Phase 4 checks for grounded comms and the validation checklist."""

import json
import unittest

import pandas as pd

import config
from src.generate import grounded_text, sentence_index
from src.validate import validate


def sample_data():
    url1, url5 = config.OFFICIAL_SOURCE_URLS[0], config.OFFICIAL_SOURCE_URLS[4]
    comms = {
        "run_id": "r1",
        "pulse": {
            "word_count": 12,
            "themes": [{"theme_id": "T1", "label": "Fees", "review_count": 2}],
            "quotes": [{"review_id": "v1", "text": "Brokerage is high"}],
            "action_ideas": ["a", "b", "c"],
        },
        "fee_explainer": {
            "bullets": [{"text": "Groww states a fee of ₹20.", "sentence_ids": ["U1-S1"]}],
            "source_links": [url1, url5],
        },
    }
    insights = {"run_id": "r1"}
    sources = {
        "last_checked": "2026-11-30",
        "sources": [
            {
                "source_id": "U1", "url": url1,
                "sentences": [
                    {"sentence_id": "U1-S1", "text": "Groww charges ₹20 for trades."},
                    {"sentence_id": "U1-S2", "text": "Groww lists other charges."},
                ],
            },
            {
                "source_id": "U5", "url": url5,
                "sentences": [{"sentence_id": "U5-S1", "text": "SEBI defines brokerage."}],
            },
        ],
    }
    frame = pd.DataFrame([{"review_id": "v1", "text": "Brokerage is high", "rating": 1, "review_date": "2026-11-29"}])
    pulse_md = "# Pulse\nBrokerage is high\n"
    explainer_md = (
        "# Brokerage explainer\nLast checked: 2026-11-30\n\n"
        f"- Groww states a fee of ₹20. [U1-S1]({url1}) [U5-S1]({url5})"
    )
    return comms, insights, sources, frame, pulse_md, explainer_md


class PhaseTests(unittest.TestCase):
    def test_grounded_text_rejects_unsourced_number(self):
        index = sentence_index(sample_data()[2])
        text = grounded_text("Groww charges ₹99.", ("U1-S1",), index)
        self.assertEqual(text, "not stated")

    def test_validation_passes_sample(self):
        self.assertEqual(validate(*sample_data()), [])

    def test_validation_rejects_long_pulse(self):
        comms, insights, sources, frame, _, explainer_md = sample_data()
        long_pulse = " ".join(["word"] * (config.MAX_PULSE_WORDS + 1))
        errors = validate(comms, insights, sources, frame, long_pulse, explainer_md)
        self.assertTrue(any("word" in error for error in errors))

    def test_validation_rejects_non_verbatim_quote(self):
        comms, insights, sources, frame, pulse_md, explainer_md = sample_data()
        comms["pulse"]["quotes"][0]["text"] = "Brokerage feels high"
        errors = validate(comms, insights, sources, frame, pulse_md, explainer_md)
        self.assertTrue(any("verbatim" in error for error in errors))

    def test_validation_rejects_unsourced_number(self):
        comms, insights, sources, frame, pulse_md, explainer_md = sample_data()
        comms["fee_explainer"]["bullets"][0]["text"] = "A fee of ₹99 is charged."
        errors = validate(comms, insights, sources, frame, pulse_md, explainer_md)
        self.assertTrue(any("Unsourced number" in error for error in errors))

    def test_validation_rejects_three_links(self):
        comms, insights, sources, frame, pulse_md, explainer_md = sample_data()
        explainer_md += f" [extra]({config.OFFICIAL_SOURCE_URLS[1]})"
        errors = validate(comms, insights, sources, frame, pulse_md, explainer_md)
        self.assertTrue(any("exactly 2 official source links" in error for error in errors))

    def test_validation_rejects_missing_last_checked(self):
        comms, insights, sources, frame, pulse_md, explainer_md = sample_data()
        explainer_md = explainer_md.replace("Last checked: 2026-11-30\n", "")
        errors = validate(comms, insights, sources, frame, pulse_md, explainer_md)
        self.assertTrue(any("missing Last checked" in error for error in errors))

    def test_generated_outputs_pass_validation(self):
        if not config.COMMS_JSON.exists():
            self.skipTest("Run src/generate.py first")
        comms = json.loads(config.COMMS_JSON.read_text(encoding="utf-8"))
        insights = json.loads(config.INSIGHTS_JSON.read_text(encoding="utf-8"))
        sources = json.loads(config.SOURCES_JSON.read_text(encoding="utf-8"))
        frame = pd.read_csv(config.active_reviews_csv(), dtype={"review_id": str})
        pulse_md = config.PULSE_MD.read_text(encoding="utf-8")
        errors = validate(
            comms, insights, sources, frame,
            pulse_md,
            config.FEE_EXPLAINER_MD.read_text(encoding="utf-8"),
        )
        self.assertEqual(errors, [])
        self.assertIn(
            f"analyzed {insights['analyzed_review_count']} reviews", pulse_md
        )
        self.assertNotIn("Publish official-source snippet after approval.", pulse_md)


if __name__ == "__main__":
    unittest.main()
