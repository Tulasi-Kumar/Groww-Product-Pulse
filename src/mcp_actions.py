"""FastMCP server wrapping only the two approved Docs/Gmail actions."""

import base64
from email.mime.text import MIMEText

from fastmcp import FastMCP

import config
from src import google_clients as gc
from src.mcp_guard import verify_payload

mcp = FastMCP("GrowwCommsActions")


@mcp.tool()
def append_to_doc(payload: dict) -> dict:
    """Append the approved weekly pulse and fee explainer to a Google Doc."""
    data = verify_payload(payload)
    doc_id = gc.document_id()
    service = gc.docs_service()
    document = service.documents().get(documentId=doc_id).execute()
    content = document.get("body", {}).get("content", [])
    index = content[-1].get("endIndex", 1) - 1 if content else 1
    response = service.documents().batchUpdate(
        documentId=doc_id,
        body={
            "requests": [
                {
                    "insertText": {
                        "location": {"index": index},
                        "text": "\n" + gc.doc_text(data),
                    }
                }
            ]
        },
    ).execute()
    return {
        "status": "appended",
        "document_id": doc_id,
        "replies": len(response.get("replies", [])),
    }


@mcp.tool()
def create_email_draft(payload: dict) -> dict:
    """Create a Gmail draft from the approved pulse and fee explainer."""
    data = verify_payload(payload)
    message = MIMEText(gc.email_body(data), "plain", "utf-8")
    message["Subject"] = config.GMAIL_DRAFT_SUBJECT_PREFIX + data["date"]
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
    draft = (
        gc.gmail_service()
        .users()
        .drafts()
        .create(userId=gc.gmail_user(), body={"message": {"raw": raw}})
        .execute()
    )
    return {"status": "drafted", "draft_id": draft.get("id"), "subject": message["Subject"]}


if __name__ == "__main__":
    mcp.run()
