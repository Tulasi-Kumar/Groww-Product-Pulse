"""Standalone MCP smoke test using a dummy payload labeled TEST."""

import asyncio
import base64
from email import message_from_string
import hashlib
import json
from unittest.mock import patch

from src import google_clients as gc
from src import mcp_client


class FakeDocs:
    def __init__(self):
        self.body = None

    def documents(self):
        return self

    def get(self, documentId):
        return self

    def execute(self):
        if self.body is None:
            return {"body": {"content": [{"endIndex": 5}]}}
        return {"replies": [{}]}

    def batchUpdate(self, documentId, body):
        self.body = body
        return self


class FakeGmail:
    def __init__(self):
        self.body = None

    def users(self):
        return self

    def drafts(self):
        return self

    def create(self, userId, body):
        self.body = body
        return self

    def execute(self):
        return {"id": "TEST-DRAFT-ID"}


def test_payload() -> dict:
    """Build a signed dummy payload for both MCP tools."""
    payload = {
        "status": "approved",
        "run_id": "TEST",
        "date": "TEST",
        "top_themes": [{"theme_id": "T1", "label": "TEST theme", "review_count": 1}],
        "weekly_pulse": "TEST weekly pulse.",
        "identified_fee_issue": {"fee_code": "brokerage", "fee_label": "TEST Brokerage"},
        "explanation_bullets": [{"text": "TEST grounded bullet.", "sentence_ids": ["U1-S1"]}],
        "source_links": ["https://groww.in/TEST", "https://www.sebi.gov.in/TEST"],
    }
    body = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    payload["payload_sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return payload


async def run_tools() -> None:
    """Call both allowlisted tools with mocked Google APIs."""
    docs, gmail = FakeDocs(), FakeGmail()
    with patch.object(gc, "document_id", return_value="TEST-DOC-ID"), patch.object(
        gc, "docs_service", return_value=docs
    ), patch.object(gc, "gmail_service", return_value=gmail), patch.object(
        gc, "gmail_user", return_value="TEST"
    ):
        payload = test_payload()
        doc_result = await mcp_client.call_tool("append_to_doc", payload)
        draft_result = await mcp_client.call_tool("create_email_draft", payload)

    doc_text = docs.body["requests"][0]["insertText"]["text"]
    raw = base64.urlsafe_b64decode(gmail.body["message"]["raw"] + "===").decode("utf-8")
    message = message_from_string(raw)
    email_body = message.get_payload(decode=True).decode("utf-8")
    assert doc_result["document_id"] == "TEST-DOC-ID"
    assert "TEST weekly pulse." in doc_text
    assert draft_result["subject"] == "Weekly Product Pulse + Customer Clarification - TEST"
    assert "TEST grounded bullet." in email_body
    print("TEST append_to_doc: OK")
    print("TEST create_email_draft: OK")


if __name__ == "__main__":
    asyncio.run(run_tools())
