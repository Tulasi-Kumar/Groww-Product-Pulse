"""Phase 5 checks for the Streamlit approval gate."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src import review_actions as actions
from src import review_state as state


def sample_comms() -> dict:
    return {
        "run_id": "run-1",
        "last_checked": "2026-11-30",
        "pulse": {
            "themes": [{"theme_id": "T1", "label": "Fees", "review_count": 2}],
            "markdown": "# Pulse\nVerbatim quote here.",
        },
        "fee_explainer": {
            "bullets": [{"text": "A grounded bullet.", "sentence_ids": ["U1-S1"]}],
            "source_links": ["https://groww.in/help/a", "https://www.sebi.gov.in/b"],
        },
    }


def sample_insights() -> dict:
    return {"fee_confusion": {"fee_code": "brokerage", "fee_label": "Brokerage"}}


class PhaseTests(unittest.TestCase):
    def test_approval_payload_has_required_fields_only(self):
        payload = actions.approval_payload(sample_comms(), sample_insights())
        for key in (
            "status", "run_id", "date", "top_themes", "weekly_pulse",
            "identified_fee_issue", "explanation_bullets", "source_links", "payload_sha256",
        ):
            self.assertIn(key, payload)
        self.assertEqual(payload["status"], "approved")
        self.assertNotIn("send", payload)

    def test_approval_payload_hash_matches_body(self):
        payload = actions.approval_payload(sample_comms(), sample_insights())
        digest = payload.pop("payload_sha256")
        body = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        self.assertEqual(digest, hashlib.sha256(body.encode("utf-8")).hexdigest())

    def test_valid_approval_writes_record(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "approval.json"
            with patch.object(actions, "APPROVAL_JSON", target), patch.object(
                actions, "validation_errors", return_value=[]
            ):
                payload, errors = actions.approve_if_valid(
                    sample_comms(), sample_insights(), {}, None
                )
            self.assertEqual(errors, [])
            self.assertTrue(target.exists())
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), payload)

    def test_invalid_outputs_do_not_write_approval(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "approval.json"
            with patch.object(actions, "APPROVAL_JSON", target), patch.object(
                actions, "validation_errors", return_value=["Bad quote"]
            ):
                payload, errors = actions.approve_if_valid(
                    sample_comms(), sample_insights(), {}, None
                )
            self.assertIsNone(payload)
            self.assertEqual(errors, ["Bad quote"])
            self.assertFalse(target.exists())

    def test_reject_without_approval_does_nothing(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "approval.json"
            with patch.object(actions, "APPROVAL_JSON", target):
                result = actions.reject()
            self.assertEqual(result["status"], "rejected")
            self.assertFalse(target.exists())

    def test_reject_clears_stale_approval(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "approval.json"
            target.write_text(json.dumps({"status": "approved"}), encoding="utf-8")
            with patch.object(actions, "APPROVAL_JSON", target):
                result = actions.reject()
            self.assertIn("No external action", result["message"])
            self.assertFalse(target.exists())

    def test_stale_approval_is_not_exposed(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "approval.json"
            target.write_text(
                json.dumps({"status": "approved", "run_id": "old-run"}), encoding="utf-8"
            )
            with patch.object(state, "APPROVAL_JSON", target):
                self.assertIsNone(state.load_approval(sample_comms()))
            target.write_text(
                json.dumps({"status": "approved", "run_id": "run-1"}), encoding="utf-8"
            )
            with patch.object(state, "APPROVAL_JSON", target):
                self.assertIsNotNone(state.load_approval(sample_comms()))


if __name__ == "__main__":
    unittest.main()
