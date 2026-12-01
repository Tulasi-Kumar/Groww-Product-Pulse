"""Streamlit approval gate with busy lock and selected-range review pipeline."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import streamlit as st
from src.review_state import init_state, store_outputs, sync_window
from src.review_ui import (
    render_approval, render_content, render_header, render_insights, render_sidebar,
    run_busy_job,
)
def main() -> None:
    st.set_page_config(page_title="Groww Pulse Review", layout="wide")
    init_state()
    sync_window()
    state = st.session_state
    if state["review_csv_path"] and state["analysis_results"] is None and not state["results_stale"]: store_outputs(state["review_csv_path"])
    render_sidebar()
    results = state["analysis_results"]
    if results and not state["results_stale"]: render_header(results["frame"], results["comms"])
    else: st.title("Groww Weekly Pulse Review"); st.info("Run analysis to load today's 70-day window and build outputs.")
    view = st.segmented_control("View", ("Insights", "Pulse & Explainer", "Approve"), key="view", disabled=state["busy"])
    if state["busy"]:
        st.info("Analysis is running. This can take a few minutes while themes and sources are checked.")
    if view == "Insights" and results and not state["results_stale"]: render_insights(results["comms"], results["insights"])
    elif view == "Pulse & Explainer" and results and not state["results_stale"]: render_content(results["comms"])
    elif view == "Approve": render_approval()
    if state["busy"]: run_busy_job()
if __name__ == "__main__": main()
