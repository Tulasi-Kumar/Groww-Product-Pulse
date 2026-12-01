"""Session state and output loading for the Streamlit review pipeline."""
from datetime import date, datetime, timedelta, timezone
import hashlib, json, os
from pathlib import Path
import pandas as pd
import streamlit as st
import config
from config import (
    APPROVAL_JSON, COMMS_JSON, FEE_EXPLAINER_MD, INSIGHTS_JSON, MCP_RESULT_JSON,
    PULSE_MD, REVIEWS_MANIFEST_JSON, SOURCES_JSON, STAGE1_MODELS_JSON, VALIDATION_REPORT_JSON,
)
CHECKS = (
    ("Run IDs match", "run_id"), ("Pulse within word limit", "pulse exceeds"), ("Top themes <= 5", "more than"),
    ("Quotes verbatim from CSV", "quote"), ("Bullets <= 6", "bullets"), ("Exactly 2 official links", "official source links"),
    ("Groww and SEBI links", "link"), ("Links allowlisted", "allowlist"), ("Last checked present", "last checked"),
    ("Numbers grounded", "unsourced number"), ("Sentence IDs known", "source sentence id"),
)
OUTPUT_FILES = (INSIGHTS_JSON, STAGE1_MODELS_JSON, SOURCES_JSON, config.SOURCES_LIST_MD, PULSE_MD, FEE_EXPLAINER_MD, COMMS_JSON, VALIDATION_REPORT_JSON, MCP_RESULT_JSON)
DEFAULTS = {
    "view": "Insights", "busy": False, "task": None, "reviews": None, "review_range": None,
    "review_csv_path": None, "analysis_range": None, "results_stale": False,
    "analysis_results": None, "validation_report": None, "reviewed_checkbox": False,
    "approved": False, "mcp_result": None, "run_id": None, "analysis_message": None,
    "approval_message": None, "rejection_message": None, "action_message": None,
    "window_override": None,
}
def load_json(path) -> dict: return json.loads(path.read_text(encoding="utf-8"))
def window_range() -> tuple[date, date]:
    if REVIEWS_MANIFEST_JSON.exists():
        try:
            data = load_json(REVIEWS_MANIFEST_JSON)
            return date.fromisoformat(data["start_date"]), date.fromisoformat(data["end_date"])
        except Exception:
            pass
    end = datetime.now(timezone.utc).date()
    return end - timedelta(days=config.WINDOW_DAYS), end
def cache_path(start: date, end: date): return config.DATA_DIR / f"reviews_{start.isoformat()}_{end.isoformat()}.csv"
def bundled_csv() -> tuple[date, date, Path] | None:
    """Return the committed review CSV and its window for offline fallback."""
    try:
        manifest = load_json(REVIEWS_MANIFEST_JSON)
        path = config.ROOT / manifest["csv_path"]
        if not path.exists(): return None
        return date.fromisoformat(manifest["start_date"]), date.fromisoformat(manifest["end_date"]), path
    except Exception:
        return None
def validation_errors(comms: dict, insights: dict, sources: dict, frame: pd.DataFrame) -> list[str]:
    from src.validate import validate
    return validate(comms, insights, sources, frame, PULSE_MD.read_text(encoding="utf-8"), FEE_EXPLAINER_MD.read_text(encoding="utf-8"))
def make_report(errors: list[str]) -> dict: return {"errors": errors, "checks": [(label, not any(n in e.lower() for e in errors)) for label, n in CHECKS]}
def frame_dates(frame: pd.DataFrame) -> tuple[str, str]:
    dates = pd.to_datetime(frame["review_date"]).dt.date
    return str(min(dates)), str(max(dates))
def checksum(path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def outputs_are_cached(path) -> bool:
    """Return True when committed outputs match the selected review CSV."""
    try:
        if not path or not path.exists(): return False
        files = (INSIGHTS_JSON, STAGE1_MODELS_JSON, SOURCES_JSON, PULSE_MD, FEE_EXPLAINER_MD, COMMS_JSON, VALIDATION_REPORT_JSON)
        if not all(item.exists() for item in files): return False
        digest = checksum(path)
        manifest = load_json(REVIEWS_MANIFEST_JSON)
        if manifest["csv_sha256"] != digest: return False
        if manifest["csv_path"] != path.resolve().relative_to(config.ROOT).as_posix(): return False
        insights, comms, sources = load_json(INSIGHTS_JSON), load_json(COMMS_JSON), load_json(SOURCES_JSON)
        if insights["source"]["csv_sha256"] != digest: return False
        window = insights["review_window"]
        if (window["start_date"], window["end_date"]) != (manifest["start_date"], manifest["end_date"]): return False
        return insights["run_id"] == comms["run_id"] == sources["run_id"]
    except Exception:
        return False
def load_approval(comms: dict) -> dict | None:
    if not APPROVAL_JSON.exists(): return None
    data = load_json(APPROVAL_JSON)
    return data if data.get("status") == "approved" and data.get("run_id") == comms["run_id"] else None
def read_mcp_result(run_id: str | None) -> dict | None:
    if not run_id or not MCP_RESULT_JSON.exists(): return None
    data = load_json(MCP_RESULT_JSON)
    return data if data.get("run_id") == run_id else None
def clear_results() -> None:
    st.session_state.update({"analysis_results": None, "validation_report": None, "approved": False, "mcp_result": None, "run_id": None, "reviewed_checkbox": False, "results_stale": True})
def clear_stale_outputs() -> None:
    for path in OUTPUT_FILES:
        if path.exists(): path.unlink()
    clear_results()
def load_secrets() -> None:
    for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_DOC_ID", "GMAIL_USER"):
        try:
            if key in st.secrets: os.environ.setdefault(key, str(st.secrets[key]))
        except Exception:
            pass
def init_state() -> None:
    load_secrets()
    for key, value in DEFAULTS.items(): st.session_state.setdefault(key, value)
def sync_window() -> tuple[date, date]:
    state = st.session_state
    start, end = window_range()
    if state.get("window_override"):
        start, end, path = state["window_override"]
        state["reviews"] = pd.read_csv(path, dtype={"review_id": str})
        state["review_range"], state["review_csv_path"] = (start, end), path
        if state["analysis_range"] and state["analysis_range"] != (start, end): state["results_stale"] = True
        return start, end
    selected = (start, end)
    if state["review_range"] != selected:
        path = cache_path(start, end)
        if path.exists():
            state["reviews"] = pd.read_csv(path, dtype={"review_id": str})
            state["review_range"], state["review_csv_path"] = selected, path
        else:
            state["reviews"] = None
            state["review_range"] = state["review_csv_path"] = None
    if state["analysis_range"] and state["analysis_range"] != selected: state["results_stale"] = True
    return start, end
def store_outputs(path) -> None:
    state = st.session_state
    if not path or not path.exists(): clear_results(); return
    frame = pd.read_csv(path, dtype={"review_id": str})
    digest = checksum(path)
    manifest = load_json(REVIEWS_MANIFEST_JSON)
    start, end = manifest["start_date"], manifest["end_date"]
    selected = state["review_range"]
    if selected and (start, end) != (selected[0].isoformat(), selected[1].isoformat()): clear_results(); return
    if manifest["csv_sha256"] != digest or manifest["csv_path"] != path.resolve().relative_to(config.ROOT).as_posix(): clear_results(); return
    files = (INSIGHTS_JSON, SOURCES_JSON, COMMS_JSON, PULSE_MD, FEE_EXPLAINER_MD)
    if not all(item.exists() for item in files): clear_results(); return
    insights = load_json(INSIGHTS_JSON)
    window = insights.get("review_window", {})
    if insights.get("source", {}).get("csv_sha256") != digest or window.get("start_date") != start or window.get("end_date") != end:
        clear_results(); return
    comms, sources = load_json(COMMS_JSON), load_json(SOURCES_JSON)
    if comms["run_id"] != insights["run_id"]: clear_results(); return
    report = make_report(validation_errors(comms, insights, sources, frame))
    state.update({"analysis_results": {"comms": comms, "insights": insights, "sources": sources, "frame": frame}, "validation_report": report, "run_id": comms["run_id"], "approved": bool(load_approval(comms)), "mcp_result": read_mcp_result(comms["run_id"]), "reviewed_checkbox": False})
    VALIDATION_REPORT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
