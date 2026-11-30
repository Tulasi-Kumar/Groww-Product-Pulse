"""MCP client used by Streamlit only after the Approve button."""

import asyncio
from datetime import datetime, timezone
import json

from fastmcp import Client

import config
from src.mcp_actions import mcp
from src.mcp_guard import approved_for_comms

ALLOWED_ACTIONS = {"append_to_doc", "create_email_draft"}


async def call_tool(name: str, payload: dict):
    """Call one allowlisted tool on the local FastMCP server."""
    if name not in ALLOWED_ACTIONS:
        raise ValueError(f"Unknown MCP action: {name}")
    async with Client(mcp) as client:
        result = await client.call_tool(name, {"payload": payload})
    return result.data


def record_result(name: str, payload: dict, result: dict) -> None:
    """Store run-scoped Doc/Draft IDs after an approved action completes."""
    key = "document_id" if name == "append_to_doc" else "draft_id"
    if key not in result:
        raise ValueError(f"{name} did not return {key}")
    run_id = payload["run_id"]
    if config.MCP_RESULT_JSON.exists():
        data = json.loads(config.MCP_RESULT_JSON.read_text(encoding="utf-8"))
        if data.get("run_id") != run_id:
            data = {"schema_version": "1.0", "run_id": run_id, "results": {}}
    else:
        data = {"schema_version": "1.0", "run_id": run_id, "results": {}}
    data.setdefault("results", {})[key] = result[key]
    data["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    config.MCP_RESULT_JSON.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def call_action(name: str, comms: dict):
    """Verify approval, call one MCP action, then record its ID."""
    if name not in ALLOWED_ACTIONS:
        raise ValueError(f"Unknown MCP action: {name}")
    payload = approved_for_comms(comms)
    result = asyncio.run(call_tool(name, payload))
    record_result(name, payload, result)
    return result
