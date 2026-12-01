"""Checks cached output fast path on cloud."""
from datetime import date
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pandas as pd

import config
from src import review_actions as ra


class PhaseTests(unittest.TestCase):
    def test_committed_outputs_are_cached(self):
        from src.review_state import outputs_are_cached
        self.assertTrue(outputs_are_cached(config.active_reviews_csv()))

    def test_window_uses_committed_manifest(self):
        from src.review_state import window_range
        manifest = json.loads(config.REVIEWS_MANIFEST_JSON.read_text(encoding="utf-8"))
        actual = tuple(value.isoformat() for value in window_range())
        self.assertEqual(actual, (manifest["start_date"], manifest["end_date"]))

    def test_cached_outputs_skip_external_work(self):
        frame = pd.DataFrame({"review_date": ["2026-01-01"]})
        path = config.DATA_DIR / "reviews.csv"
        state = {"analysis_range": None, "results_stale": True, "analysis_message": None}

        class Status:
            def write(self, message):
                pass

        with patch.object(ra, "st", SimpleNamespace(session_state=state)), patch.object(
            ra, "ensure_reviews", return_value=(frame, path, date(2026, 1, 1), date(2026, 1, 1))
        ), patch.object(ra, "outputs_are_cached", return_value=True), patch.object(
            ra, "store_outputs"
        ) as store, patch.object(ra.subprocess, "run") as run:
            ra.do_analysis(Status())
        run.assert_not_called()
        store.assert_called_once_with(path)
        self.assertFalse(state["results_stale"])

    def test_reject_message_is_displayed_safely(self):
        from src import review_ui as rui
        calls = []
        fake_st = SimpleNamespace(
            info=lambda text: calls.append(("info", text)),
            error=lambda text: calls.append(("error", text)),
            success=lambda text: calls.append(("success", text)),
        )
        with patch.object(rui, "st", fake_st):
            rui.show_message("Rejected. No external action was run.")
        self.assertEqual(calls, [("info", "Rejected. No external action was run.")])

    def test_reject_callback_stores_message_tuple(self):
        state = {
            "approved": False, "reviewed_checkbox": True, "approval_message": None,
            "action_message": None, "rejection_message": None, "mcp_result": {"run_id": "r"},
        }
        with patch.object(ra, "reject", return_value={"message": "Rejected. No external action was run."}), patch.object(
            ra, "st", SimpleNamespace(session_state=state)
        ):
            ra.reject_callback()
        self.assertEqual(state["rejection_message"], ("info", "Rejected. No external action was run."))
        self.assertIsNone(state["mcp_result"])


if __name__ == "__main__":
    unittest.main()
