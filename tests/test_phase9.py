"""Checks that public errors stay understandable and hide internals."""
import unittest

import config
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

    def test_ui_files_do_not_render_raw_exceptions(self):
        sources = "".join(
            (config.ROOT / name).read_text(encoding="utf-8")
            for name in ("src/review_ui.py", "src/review_actions.py")
        )
        self.assertNotIn("traceback", sources)
        self.assertNotIn("str(exc)", sources)


if __name__ == "__main__":
    unittest.main()
