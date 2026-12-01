"""Google Docs/Gmail API helpers for the two approved MCP actions."""

import base64
from email.mime.text import MIMEText
import json

from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
import os

import config


def secret_value(name: str) -> str | None:
    """Read a Streamlit secret without requiring Streamlit in CLI tests."""
    try:
        import streamlit as st
        value = st.secrets.get(name)
        return str(value) if value is not None else None
    except Exception:
        return None


def secret_json(name: str) -> dict | None:
    """Parse a JSON object supplied through Streamlit secrets."""
    raw = secret_value(name)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def credentials():
    """Load or refresh OAuth credentials stored outside source control."""
    remote = secret_json("GOOGLE_TOKEN_JSON")
    if remote:
        creds = Credentials.from_authorized_user_info(remote, config.GOOGLE_SCOPES)
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
        if not creds.valid:
            raise RuntimeError("Google authorization has expired")
        return creds
    load_dotenv(config.ROOT / ".env")
    token_path = config.ROOT / os.getenv("GOOGLE_TOKEN_FILE", config.GOOGLE_TOKEN_FILE)
    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), config.GOOGLE_SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        secrets_path = config.ROOT / os.getenv(
            "GOOGLE_CREDENTIALS_FILE", config.GOOGLE_CREDENTIALS_FILE
        )
        flow = InstalledAppFlow.from_client_secrets_file(
            str(secrets_path), list(config.GOOGLE_SCOPES)
        )
        creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds


def docs_service():
    """Build an authorized Docs API client."""
    return build("docs", "v1", credentials=credentials())


def gmail_service():
    """Build an authorized Gmail API client."""
    return build("gmail", "v1", credentials=credentials())


def document_id() -> str:
    """Read the target Google Doc ID from .env."""
    load_dotenv(config.ROOT / ".env")
    doc_id = os.getenv("GOOGLE_DOC_ID") or secret_value("GOOGLE_DOC_ID")
    if not doc_id:
        raise ValueError("GOOGLE_DOC_ID is missing from configuration")
    return doc_id


def gmail_user() -> str:
    """Read the Gmail draft owner from .env."""
    load_dotenv(config.ROOT / ".env")
    return os.getenv("GMAIL_USER") or secret_value("GMAIL_USER") or "me"


def doc_text(payload: dict) -> str:
    """Format the approved payload as plain text for the Doc."""
    fee = payload["identified_fee_issue"]
    lines = [f"Date: {payload['date']}", "Top themes:"]
    lines += [f"- {t['label']} ({t['review_count']} reviews)" for t in payload["top_themes"]]
    lines += ["", "Weekly pulse:", payload["weekly_pulse"]]
    lines += ["", "Identified fee issue:", f"- {fee['fee_label']} ({fee['fee_code']})"]
    lines += ["", "Explanation bullets:"]
    lines += [f"- {b['text']}" for b in payload["explanation_bullets"]]
    lines += ["", "Source links:"]
    lines += [f"- {url}" for url in payload["source_links"]]
    return "\n".join(lines)


def email_body(payload: dict) -> str:
    """Format the approved pulse and explainer as a support snippet."""
    bullets = "\n".join(f"- {b['text']}" for b in payload["explanation_bullets"])
    sources = "\n".join(payload["source_links"])
    return (
        f"{payload['weekly_pulse']}\n\nFee explainer\n\n"
        f"Last checked: {payload['date']}\n\n{bullets}\n\nSources:\n{sources}"
    )
