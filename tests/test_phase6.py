"""Phase 6 checks for approval-gated MCP actions and no send capability."""

import asyncio
import base64
from email import message_from_string
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastmcp import Client

import config
from src import google_clients as gc
from src import mcp_actions, mcp_client
from src.mcp_guard import verify_payload


def signed_payload() -> dict:
    payload = {
        "status": "approved", "run_id": "run-1", "date": "2026-11-30",
        "top_themes": [{"theme_id": "T1", "label": "Fees", "review_count": 2}],
        "weekly_pulse": "# Pulse\nVerbatim quote here.",
        "identified_fee_issue": {"fee_code": "brokerage", "fee_label": "Brokerage"},
        "explanation_bullets": [{"text": "A grounded bullet.", "sentence_ids": ["U1-S1"]}],
        "source_links": ["https://groww.in/help/a", "https://www.sebi.gov.in/b"],
    }
    body = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    payload["payload_sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return payload


class FakeDocs:
    def __init__(self):
        self.body = None

    def documents(self):
        return self

    def get(self, documentId):
        return self

    def execute(self):
        if self.body is None:
            return {"body": {"content": [{"endIndex": 11}]}}
        return {"replies": [{}]}

    def batchUpdate(self, documentId, body):
        self.body = body
        return self


class FakeGmail:
    def __init__(self):
        self.drafts_service = self
        self.body = None

    def users(self):
        return self

    def drafts(self):
        return self.drafts_service

    def create(self, userId, body):
        self.body = body
        return self

    def execute(self):
        return {"id": "draft-1"}


class PhaseTests(unittest.TestCase):
    def test_server_exposes_only_two_tools(self):
        async def names():
            async with Client(mcp_actions.mcp) as client:
                return {tool.name for tool in await client.list_tools()}

        self.assertEqual(asyncio.run(names()), mcp_client.ALLOWED_ACTIONS)

    def test_no_send_function_or_api_call(self):
        source = Path(mcp_actions.__file__).read_text(encoding="utf-8")
        self.assertNotIn("def send", source)
        self.assertNotIn(".send(", source)

    def test_client_blocks_before_approval(self):
        with TemporaryDirectory() as folder:
            with patch.object(config, "APPROVAL_JSON", Path(folder) / "approval.json"):
                with self.assertRaisesRegex(ValueError, "Approve"):
                    mcp_client.call_action("append_to_doc", {"run_id": "run-1"})

    def test_client_blocks_unknown_action(self):
        with self.assertRaisesRegex(ValueError, "Unknown MCP action"):
            mcp_client.call_action("send_email", {"run_id": "run-1"})

    def test_client_rejects_stale_approval(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "approval.json"
            payload = signed_payload()
            payload["run_id"] = "old-run"
            body = {k: v for k, v in payload.items() if k != "payload_sha256"}
            payload["payload_sha256"] = hashlib.sha256(
                json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest()
            target.write_text(json.dumps(payload), encoding="utf-8")
            with patch.object(config, "APPROVAL_JSON", target):
                with self.assertRaisesRegex(ValueError, "current comms"):
                    mcp_client.call_action("append_to_doc", {"run_id": "run-1"})

    def test_changed_payload_is_rejected(self):
        payload = signed_payload()
        payload["weekly_pulse"] = "changed"
        with self.assertRaisesRegex(ValueError, "changed after approval"):
            verify_payload(payload)

    def test_append_to_doc_uses_approved_text(self):
        fake = FakeDocs()
        with patch.object(gc, "document_id", return_value="doc-1"), patch.object(
            gc, "docs_service", return_value=fake
        ):
            result = asyncio.run(mcp_client.call_tool("append_to_doc", signed_payload()))
        self.assertEqual(result["status"], "appended")
        text = fake.body["requests"][0]["insertText"]["text"]
        self.assertIn("Date: 2026-11-30", text)
        self.assertIn("Verbatim quote here.", text)

    def test_create_email_draft_has_required_subject(self):
        fake = FakeGmail()
        with patch.object(gc, "gmail_service", return_value=fake), patch.object(
            gc, "gmail_user", return_value="me"
        ):
            result = asyncio.run(mcp_client.call_tool("create_email_draft", signed_payload()))
        self.assertEqual(result["draft_id"], "draft-1")
        raw = base64.urlsafe_b64decode(fake.body["message"]["raw"] + "===").decode("utf-8")
        message = message_from_string(raw)
        self.assertEqual(
            message["Subject"],
            "Weekly Product Pulse + Customer Clarification - 2026-11-30",
        )
        self.assertIn("Verbatim quote here.", message.get_payload(decode=True).decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
