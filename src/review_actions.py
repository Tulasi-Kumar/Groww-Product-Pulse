"""Long-running pipeline actions and approval callbacks."""
from datetime import datetime, timezone
import hashlib, json, subprocess, sys
import pandas as pd
import streamlit as st
import config
from config import APPROVAL_JSON, OUTPUT_DIR, REVIEWS_MANIFEST_JSON
from src import mcp_client, scrape
from src.user_errors import action_error
SAFE_PROGRESS_PREFIXES = ("Stage 1 chunk ", "Wrote ", "Usable sources: ", "Validation passed: ")
from src.review_state import (
    bundled_csv, cache_path, checksum, clear_stale_outputs, frame_dates, load_json,
    outputs_are_cached, read_mcp_result, store_outputs, sync_window, validation_errors,
)
def approval_payload(comms: dict, insights: dict) -> dict:
    fee = insights["fee_confusion"]
    payload = {
        "schema_version": "1.0", "status": "approved", "run_id": comms["run_id"],
        "approved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "date": comms["last_checked"], "top_themes": comms["pulse"]["themes"],
        "weekly_pulse": comms["pulse"]["markdown"],
        "identified_fee_issue": {"fee_code": fee["fee_code"], "fee_label": fee["fee_label"]},
        "explanation_bullets": comms["fee_explainer"]["bullets"],
        "source_links": comms["fee_explainer"]["source_links"],
    }
    body = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    payload["payload_sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return payload
def approve(comms: dict, insights: dict) -> dict:
    payload = approval_payload(comms, insights)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    APPROVAL_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload
def approve_if_valid(comms: dict, insights: dict, sources: dict, frame: pd.DataFrame) -> tuple[dict | None, list[str]]:
    errors = validation_errors(comms, insights, sources, frame)
    return (None, errors) if errors else (approve(comms, insights), [])
def reject() -> dict:
    if APPROVAL_JSON.exists(): APPROVAL_JSON.unlink()
    return {"status": "rejected", "message": "Rejected. No external action was run."}
def cached_frame(path, start, end):
    if not path.exists(): return None
    try:
        manifest = load_json(REVIEWS_MANIFEST_JSON)
        if manifest["csv_sha256"] != checksum(path): return None
        if manifest["start_date"] != start.isoformat() or manifest["end_date"] != end.isoformat(): return None
        return pd.read_csv(path, dtype={"review_id": str})
    except Exception:
        return None
def ensure_reviews(status) -> tuple[pd.DataFrame, object, object, object]:
    state = st.session_state
    start, end = sync_window()
    path = cache_path(start, end)
    frame = cached_frame(path, start, end)
    if frame is not None:
        status.write(f"Loaded cached CSV for {start} to {end}.")
    else:
        clear_stale_outputs()
        status.write(f"Fetching Groww reviews from {start} to {end}.")
        try:
            frame = scrape.cap_reviews(scrape.fetch_range(start, end))
        except Exception:
            frame = pd.DataFrame()
        if frame.empty:
            bundled = bundled_csv()
            if bundled is None: raise ValueError(f"No reviews found from {start} to {end}.")
            start, end, path = bundled
            frame = pd.read_csv(path, dtype={"review_id": str})
            state["window_override"] = bundled
            status.warning(f"Live reviews are unavailable. Using bundled data from {start} to {end}.")
        else:
            scrape.write_outputs(frame, path, start, end)
    min_date, max_date = frame_dates(frame)
    status.write(f"CSV min date: {min_date}; max date: {max_date}; rows: {len(frame)}.")
    state.update({"reviews": frame, "review_range": (start, end), "review_csv_path": path, "results_stale": True})
    return frame, path, start, end
def do_analysis(status) -> None:
    state = st.session_state
    frame, path, start, end = ensure_reviews(status)
    min_date, max_date = frame_dates(frame)
    if outputs_are_cached(path):
        status.write("Loaded validated cached outputs.")
        store_outputs(path)
        state.update({"analysis_range": (start, end), "results_stale": False, "analysis_message": ("success", f"Analysis ready for {len(frame)} reviews; min {min_date}; max {max_date}.")})
        return
    scripts = (
        ("Finding themes", ("src/themes.py", (path,))),
        ("Checking official sources", ("src/sources.py", ())),
        ("Preparing communication", ("src/generate.py", (path,))),
        ("Validating output", ("src/validate.py", (path,))),
    )
    for label, (script, args) in scripts:
        status.write(label)
        result = subprocess.run([sys.executable, script, *map(str, args)], cwd=config.ROOT, capture_output=True, text=True, check=False)
        safe = [line.strip() for line in (result.stdout or "").splitlines() if line.startswith(SAFE_PROGRESS_PREFIXES)]
        for line in safe: status.write(line)
        if result.returncode:
            detail = "\n".join(part for part in (result.stderr, result.stdout) if part.strip())
            raise RuntimeError(f"{script} failed:\n{detail}")
    store_outputs(path)
    state.update({"analysis_range": (start, end), "results_stale": False, "analysis_message": ("success", f"Analysis complete for {len(frame)} reviews; min {min_date}; max {max_date}.")})
def analysis_callback() -> None: st.session_state.update({"busy": True, "task": "analysis"})
def approve_callback() -> None:
    results = st.session_state["analysis_results"]
    if not results: return
    _, errors = approve_if_valid(results["comms"], results["insights"], results["sources"], results["frame"])
    if errors:
        st.session_state.update({"approved": False, "approval_message": ("error", "Approval blocked by validation.")})
        return
    st.session_state.update({
        "approved": True, "mcp_result": read_mcp_result(results["comms"]["run_id"]),
        "approval_message": ("success", "Approval recorded. Downstream actions are available."),
        "rejection_message": None, "action_message": None,
    })
def reject_callback() -> None:
    if st.session_state["approved"]: return
    st.session_state.update({
        "approved": False, "reviewed_checkbox": False, "approval_message": None,
        "action_message": None, "rejection_message": ("info", reject()["message"]), "mcp_result": None,
    })
def action_callback(name: str) -> None:
    try:
        run_id = st.session_state["run_id"]
        result = mcp_client.call_action(name, st.session_state["analysis_results"]["comms"])
        st.session_state["mcp_result"] = read_mcp_result(run_id)
        text = f"Appended to Google Doc {result['document_id']}." if name == "append_to_doc" else f"Gmail draft created: {result['subject']}."
        st.session_state["action_message"] = ("success", text)
    except Exception as exc: st.session_state["action_message"] = ("error", action_error(exc))
