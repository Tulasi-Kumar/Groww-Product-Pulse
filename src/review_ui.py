"""Streamlit rendering helpers for the Groww review pipeline."""
import streamlit as st
import config
from src.user_errors import analysis_error
from src.review_actions import (
    action_callback, analysis_callback, approve_callback, do_analysis, reject_callback,
)
def show_message(message: tuple[str, str] | str | None) -> None:
    if not message: return
    kind, text = message if isinstance(message, tuple) else ("info", message)
    (st.error if kind == "error" else st.info if kind == "info" else st.success)(text)
def render_header(frame, comms: dict) -> None:
    from src.review_state import frame_dates
    min_date, max_date = frame_dates(frame)
    st.title("Groww Weekly Pulse Review")
    chips = st.columns([1, 1, 2])
    chips[0].badge(f"Reviews analyzed: {len(frame)}")
    chips[1].badge(f"Window: {min_date} to {max_date}")
    chips[2].badge(f"Run ID: {comms['run_id']}")
def render_sidebar() -> None:
    busy = st.session_state["busy"]
    override = st.session_state.get("window_override")
    with st.sidebar:
        st.header("Controls")
        if override:
            st.caption(f"Window: {override[0]} to {override[1]} (bundled data)")
        else:
            st.caption(f"Window: last {config.WINDOW_DAYS} days")
        st.button("Run analysis", key="run_analysis_button", on_click=analysis_callback, disabled=busy, use_container_width=True)
        st.caption(f"Model: {config.GEMINI_MODEL}")
def render_insights(comms: dict, insights: dict) -> None:
    for column, theme in zip(st.columns(3), comms["pulse"]["themes"][:3]): column.metric(theme["label"], f"{theme['review_count']} reviews")
    for quote in comms["pulse"]["quotes"][:3]: st.info(f"“{quote['text']}”")
    fee = insights["fee_confusion"]
    st.warning(f"**Identified fee issue:** {fee['fee_label']} (`{fee['fee_code']}`)")
def render_content(comms: dict) -> None:
    left, right = st.columns(2)
    with left:
        st.markdown("## Weekly pulse"); st.markdown(comms["pulse"]["markdown"])
    with right:
        st.markdown("## Fee explainer"); st.caption(f"Last checked: {comms['last_checked']}")
        for bullet in comms["fee_explainer"]["bullets"]: st.markdown(f"- {bullet['text']}")
        links = comms["fee_explainer"]["source_links"][:2]
        st.markdown(" | ".join(f"[{name}]({url})" for name, url in zip(("Groww", "SEBI"), links)))
def render_validation(report: dict | None) -> None:
    if not report: st.info("Run analysis to build the validation report."); return
    for label, passed in report["checks"]: st.write(f"{'✅' if passed else '❌'} {label}")
def render_approval() -> None:
    results = st.session_state["analysis_results"]
    if not results: st.info("Run analysis before approving."); return
    comms = results["comms"]
    busy = st.session_state["busy"]
    report = st.session_state["validation_report"]
    errors = report["errors"] if report else ["No validation report"]
    approved = st.session_state["approved"]
    blocked = bool(errors or st.session_state["results_stale"] or st.session_state["run_id"] != comms["run_id"])
    reviewed = st.session_state["reviewed_checkbox"]
    st.write("**Doc append:** add the approved pulse and explainer to the Google Doc.")
    st.write("**Gmail draft:** create a draft only; there is no send function.")
    if st.session_state["results_stale"]: st.error("Outputs are stale. Fetch or re-run analysis for the selected range.")
    for key in ("analysis_message", "approval_message", "rejection_message", "action_message"): show_message(st.session_state[key])
    if approved:
        st.success("Approval recorded. The two approved actions are available.")
        st.button("Append to Doc", key="append_to_doc_button", on_click=action_callback, args=("append_to_doc",), disabled=busy, use_container_width=True)
        st.button("Create Gmail Draft", key="create_gmail_draft_button", on_click=action_callback, args=("create_email_draft",), disabled=busy, use_container_width=True)
        if st.session_state["mcp_result"]: st.caption(f"MCP result recorded for run {st.session_state['run_id']}.")
        return
    st.checkbox("I've reviewed this", key="reviewed_checkbox", disabled=busy or blocked)
    st.button("Approve", key="approve_button", on_click=approve_callback, disabled=blocked or busy or not reviewed, use_container_width=True)
    st.button("Reject", key="reject_button", on_click=reject_callback, disabled=busy or blocked, use_container_width=True)
def run_busy_job() -> None:
    state = st.session_state
    with st.status("Running analysis...", expanded=True) as status:
        try:
            do_analysis(status)
            status.update(label="Analysis complete", state="complete")
        except Exception as exc:
            state["analysis_message"] = ("error", analysis_error(exc))
            status.update(label="Analysis failed", state="error")
    state.update({"busy": False, "task": None})
    st.rerun()
