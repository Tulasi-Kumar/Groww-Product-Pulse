"""Phase 7 checks for MCP result recording and UI gating."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import config
from src import google_clients as gc
from src import mcp_client
from test_phase6 import FakeDocs, FakeGmail, signed_payload


def ui_source() -> str:
    return "".join(
        (config.ROOT / name).read_text(encoding="utf-8")
        for name in ("app.py", "src/review_ui.py")
    )


class PhaseTests(unittest.TestCase):
    def test_oauth_scopes_and_token_gitignore(self):
        self.assertEqual(
            set(config.GOOGLE_SCOPES),
            {
                "https://www.googleapis.com/auth/documents",
                "https://www.googleapis.com/auth/gmail.compose",
            },
        )
        self.assertIn("token.json", (config.ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_call_action_writes_run_result_ids(self):
        with TemporaryDirectory() as folder:
            approval = Path(folder) / "approval.json"
            result_path = Path(folder) / "mcp_result.json"
            approval.write_text(json.dumps(signed_payload()), encoding="utf-8")
            docs, gmail = FakeDocs(), FakeGmail()
            with patch.object(config, "APPROVAL_JSON", approval), patch.object(
                config, "MCP_RESULT_JSON", result_path
            ), patch.object(gc, "document_id", return_value="doc-1"), patch.object(
                gc, "docs_service", return_value=docs
            ), patch.object(gc, "gmail_service", return_value=gmail), patch.object(
                gc, "gmail_user", return_value="me"
            ):
                mcp_client.call_action("append_to_doc", {"run_id": "run-1"})
                mcp_client.call_action("create_email_draft", {"run_id": "run-1"})
            data = json.loads(result_path.read_text(encoding="utf-8"))
        self.assertEqual(data["run_id"], "run-1")
        self.assertEqual(data["results"]["document_id"], "doc-1")
        self.assertEqual(data["results"]["draft_id"], "draft-1")

    def test_approve_disabled_after_first_click(self):
        source = ui_source()
        approved_block = source.split("if approved:", 1)[1].split("return", 1)[0]
        self.assertIn("if approved:", source)
        self.assertIn("disabled=blocked or busy or not reviewed", source)
        self.assertIn("st.button(\"Append to Doc\"", approved_block)
        self.assertIn("st.button(\"Create Gmail Draft\"", approved_block)
        self.assertNotIn("st.button(\"Reject\"", approved_block)

    def test_doc_payload_fields_are_written(self):
        text = gc.doc_text(signed_payload())
        for label in (
            "Date:", "Top themes:", "Weekly pulse:", "Identified fee issue:",
            "Explanation bullets:", "Source links:",
        ):
            self.assertIn(label, text)
        self.assertNotIn("Run ID:", text)

    def test_standalone_mcp_test_uses_test_label(self):
        source = (config.ROOT / "test_mcp.py").read_text(encoding="utf-8")
        self.assertIn('"run_id": "TEST"', source)
        self.assertIn('"date": "TEST"', source)
        self.assertIn('call_tool("append_to_doc", payload)', source)
        self.assertIn('call_tool("create_email_draft", payload)', source)

    def test_ui_is_clean_and_uses_native_theme(self):
        source = ui_source()
        styles = (config.ROOT / "src" / "ui.py").read_text(encoding="utf-8")
        self.assertNotIn("st.json", source)
        self.assertNotIn("apply_styles", source)
        self.assertNotIn("<style>", styles)
        self.assertNotIn("unsafe_allow_html", styles)
        self.assertIn("st.title", styles)

    def test_theme_config_matches_requested_content(self):
        theme = (config.ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
        self.assertEqual(theme, (
            '[theme]\nprimaryColor = "#00B386"\nbackgroundColor = "#FFFFFF"\n'
            'secondaryBackgroundColor = "#F4F7F6"\ntextColor = "#1F2937"\n'
            'font = "sans serif"\n\n[server]\nheadless = true\n'
        ))

    def test_tabbed_ui_uses_requested_controls(self):
        source = ui_source()
        for token in (
            'st.set_page_config(page_title="Groww Pulse Review", layout="wide")',
            ".badge(", "st.sidebar", "st.segmented_control(", "column.metric(", "st.info(",
            "st.warning(", "st.status(", 'st.checkbox("I\'ve reviewed this"',
            "disabled=blocked or busy or not reviewed", "st.success(",
        ):
            self.assertIn(token, source)

    def test_supporting_quotes_have_line_breaks(self):
        path = config.ROOT / "outputs" / "weekly_pulse.md"
        if not path.exists(): self.skipTest("Fetch clears sources-derived outputs")
        pulse = path.read_text(encoding="utf-8")
        self.assertEqual(pulse.count('\n\n> "'), 3)


if __name__ == "__main__":
    unittest.main()
