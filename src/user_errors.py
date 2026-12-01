"""User-facing error messages for the public Streamlit app."""
import logging

LOGGER = logging.getLogger(__name__)
BUSY_TOKENS = ("429", "503", "quota", "unavailable", "overloaded", "high demand")
SETUP_TOKENS = ("missing gemini", "missing google", "credentials", "token", "client secrets", "authorization")


def log_internal(context: str, exc: Exception) -> None:
    """Keep diagnostic details in server logs, never in the UI."""
    LOGGER.error("%s failed (%s)", context, type(exc).__name__)


def analysis_error(exc: Exception) -> str:
    """Explain analysis failures without exposing code or config details."""
    log_internal("analysis", exc)
    text = str(exc).lower()
    if any(token in text for token in BUSY_TOKENS):
        return "The analysis service is busy right now. Please try again in a few minutes."
    if any(token in text for token in SETUP_TOKENS):
        return "Analysis isn't configured for this app yet. Please contact the app owner."
    if "no reviews found" in text or "fewer than 3" in text:
        return "No review data is available for this window yet. Please try again later."
    if "usable official sources" in text or "allowlist" in text:
        return "Official fee information is temporarily unavailable. Please try again later."
    return "Analysis couldn't be completed right now. Please try again."


def action_error(exc: Exception) -> str:
    """Explain approved-action failures without exposing code or paths."""
    log_internal("approved action", exc)
    text = str(exc).lower()
    if any(token in text for token in ("approval", "payload", "stale", "unknown mcp")):
        return "This action is no longer available for this run. Please run analysis and approve again."
    if any(token in text for token in SETUP_TOKENS) or "doc" in text:
        return "Google authorization isn't set up for this app yet. Please contact the app owner."
    return "The approved action couldn't be completed. Please try again."
