"""Approval checks shared by the UI, MCP client, and MCP tools."""

import hashlib
import json

import config

REQUIRED_FIELDS = (
    "status", "run_id", "date", "top_themes", "weekly_pulse",
    "identified_fee_issue", "explanation_bullets", "source_links", "payload_sha256",
)


def verify_payload(payload: dict) -> dict:
    """Verify that a payload came from the Approve button unchanged."""
    if not isinstance(payload, dict) or payload.get("status") != "approved":
        raise ValueError("Approve must be clicked before MCP actions.")
    missing = [key for key in REQUIRED_FIELDS if key not in payload]
    if missing:
        raise ValueError(f"Approval payload is missing: {', '.join(missing)}")
    if "send" in payload:
        raise ValueError("Send capability is not allowed.")
    body = {key: value for key, value in payload.items() if key != "payload_sha256"}
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    if digest != payload["payload_sha256"]:
        raise ValueError("Approval payload was changed after approval.")
    return payload


def approved_for_comms(comms: dict) -> dict:
    """Load the approval record only if it matches current comms."""
    if not config.APPROVAL_JSON.exists():
        raise ValueError("Approve must be clicked before MCP actions.")
    payload = json.loads(config.APPROVAL_JSON.read_text(encoding="utf-8"))
    verify_payload(payload)
    if payload["run_id"] != comms["run_id"]:
        raise ValueError("Approval does not match the current comms run.")
    return payload
