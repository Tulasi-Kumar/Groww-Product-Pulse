"""Checks friendly errors, cloud Google auth, speed, and data fallback."""
from datetime import date
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pandas as pd

import config
from src import google_clients as gc
from src import review_actions as ra
from src.review_state import bundled_csv
from src.themes import prompt_sample
from src.user_errors import action_error, analysis_error


class PhaseTests(unittest.TestCase):
    def test_analysis_error_hides_code_and_config(self):
        exc = RuntimeError("src/themes.py failed:\nTraceback ... GEMINI_API_KEY=secret")
        message = analysis_error(exc)
        for token in ("src/themes.py", "Traceback", "GEMINI_API_KEY", "secret"):
            self.assertNotIn(token, message)
        self.assertIn("try again", message.lower())

    def test_missing_key_is_explained_without_technical_name(self):
        message = analysis_error(SystemExit("Missing GEMINI_API_KEY in .env"))
        self.assertNotIn("GEMINI_API_KEY", message)
        self.assertNotIn(".env", message)
        self.assertIn("contact the app owner", message.lower())

    def test_action_error_hides_paths(self):
        message = action_error(FileNotFoundError("credentials.json not found"))
        self.assertNotIn("credentials.json", message)
        self.assertIn("Google authorization", message)

    def test_expired_authorization_is_explained(self):
        message = action_error(RuntimeError("Google authorization has expired"))
        self.assertIn("Google authorization", message)
        self.assertNotIn("expired", message)

    def test_ui_files_do_not_render_raw_exceptions(self):
        sources = "".join(
            (config.ROOT / name).read_text(encoding="utf-8")
            for name in ("src/review_ui.py", "src/review_actions.py")
        )
        self.assertNotIn("traceback", sources)
        self.assertNotIn("str(exc)", sources)

    def test_busy_analysis_keeps_tab_visible(self):
        source = (config.ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn("if state[\"busy\"]:", source)
        self.assertIn("st.info(\"Analysis is running.", source)
        self.assertIn("render_approval()", source)
        self.assertLess(source.index("if state[\"busy\"]:"), source.index("run_busy_job()"))

    def test_approved_state_hides_reject_and_ignores_reject_callback(self):
        from src import review_actions as ra
        source = (config.ROOT / "src/review_ui.py").read_text(encoding="utf-8")
        self.assertIn("if approved:", source)
        self.assertIn("return", source.split("if approved:", 1)[1].split("st.checkbox", 1)[0])
        state = {
            "approved": True, "reviewed_checkbox": True, "approval_message": ("success", "ok"),
            "action_message": ("success", "done"), "rejection_message": "old", "mcp_result": {"run_id": "r"},
        }
        with patch.object(ra, "st", SimpleNamespace(session_state=state)):
            ra.reject_callback()
        self.assertTrue(state["approved"])
        self.assertEqual(state["action_message"], ("success", "done"))

    def test_prompt_sample_is_capped_and_spans_the_window(self):
        frame = pd.DataFrame({"review_id": [f"r{i}" for i in range(1000)], "text": ["x"] * 1000})
        sample = prompt_sample(frame)
        self.assertEqual(len(sample), config.STAGE1_REVIEW_LIMIT)
        self.assertEqual(sample.iloc[0]["review_id"], "r0")
        self.assertEqual(sample.iloc[-1]["review_id"], "r999")

    def test_cloud_credentials_use_secret_token(self):
        token = {
            "client_id": "id", "client_secret": "secret", "refresh_token": "refresh",
            "token_uri": "https://oauth2.googleapis.com/token",
            "scopes": list(config.GOOGLE_SCOPES), "expiry": "2999-01-01T00:00:00Z",
        }

        class FakeCredentials:
            expired = False
            refresh_token = "refresh"
            valid = True

        with patch.object(gc, "secret_json", return_value=token), patch.object(
            gc.Credentials, "from_authorized_user_info", return_value=FakeCredentials()
        ) as parse:
            creds = gc.credentials()
        self.assertIsInstance(creds, FakeCredentials)
        parse.assert_called_once_with(token, config.GOOGLE_SCOPES)

    def test_live_fetch_failure_uses_bundled_csv(self):
        bundle = bundled_csv()
        self.assertIsNotNone(bundle)

        class Status:
            def __init__(self):
                self.messages = []

            def write(self, message):
                self.messages.append(message)

            def warning(self, message):
                self.messages.append(message)

        status = Status()
        state = {
            "busy": False, "reviews": None, "review_range": None,
            "review_csv_path": None, "results_stale": False,
            "analysis_results": None, "window_override": None,
        }
        with patch.object(ra, "st", SimpleNamespace(session_state=state)), patch.object(
            ra, "sync_window", return_value=(date(2026, 12, 1), date(2026, 12, 1))
        ), patch.object(ra, "cached_frame", return_value=None), patch.object(
            ra, "clear_stale_outputs"
        ), patch.object(ra.scrape, "fetch_range", side_effect=RuntimeError("offline")), patch.object(
            ra, "bundled_csv", return_value=bundle
        ):
            frame, path, start, end = ra.ensure_reviews(status)
        self.assertGreater(len(frame), 0)
        self.assertEqual(path, bundle[2])
        self.assertEqual((start, end), bundle[:2])
        self.assertEqual(state["window_override"], bundle)
        self.assertTrue(any("bundled data" in message for message in status.messages))


if __name__ == "__main__":
    unittest.main()
