# Implementation Plan

Scope: Groww Play Store review prototype for Milestone 5. Build one phase at a time and wait for approval before the next phase.

## Phase 0 - Setup and guardrails (complete)
- Files: `AGENTS.md`, `config.py`, `.env`, `.gitignore`, `requirements.txt`.
- Actions: define paths, app identity, model settings, allowlists, fee-term catalog, PII rules, and free-tier dependencies.
- Done when: imports work, `.env` is ignored, no secrets are committed, and `python -m compileall -q config.py src tests` passes.

## Phase 1 - Review data and early source probe (complete)
- Files: `src/scrape.py`, `src/sources.py` probe, `data/reviews.csv`, `outputs/reviews_manifest.json`, `outputs/source_probe.json`.
- Actions: scrape Groww reviews, hash the CSV, and probe provisional official URLs.
- Done when: CSV has stable review IDs and text; manifest hash matches; 4-6 source URLs respond successfully.
- Command: `python src/scrape.py`.

## Phase 2 - Stage 1 Review Intelligence (complete)
- Files: `src/themes.py`, `src/insight_builder.py`, `outputs/insights.json`, `tests/test_phase2.py`.
- Actions: Gemini proposes `<=5` theme labels, assigns review IDs, selects top 3 themes, returns 3 quote IDs, and flags 1 fee confusion. Code maps IDs back to CSV text; Gemini never writes quotes.
- Done when: `outputs/insights.json` matches CSV text, has `<=5` themes, exactly 3 verbatim quotes, and one fee issue with 2-3 evidence IDs.
- Command: `python src/insight_builder.py`.

## Phase 3 - Official source RAG (complete)
- Files: `config.py`, `src/sources.py`, `outputs/sources.json`, `tests/test_phase3.py`.
- Actions: finalize the brokerage allowlist from Stage 1, fetch only allowlisted Groww/SEBI pages, strip HTML, and store text, hash, date, and stable sentence IDs. Failed/JS pages use `LOCAL_SOURCE_FILES` saved UTF-8 text.
- Done when: 4-6 official sources are fetched, only allowlisted URLs are used, `outputs/sources.json` has source/sentence IDs and hashes, and fetch success is reported.
- Command: `python src/sources.py`.

## Phase 4 - Stage 2 Comms and validation (complete)
- Files: `src/generate.py`, `src/validate.py`, `outputs/weekly_pulse.md`, `outputs/fee_explainer.md`, `tests/test_phase4.py`.
- Actions: generate a `<=250` word weekly pulse and a `<=6` bullet fee explainer from `insights.json` and `sources.json`. The explainer may use only sentences from `sources.json`; missing facts become `"not stated"`. Each bullet cites a source sentence ID and official link.
- Done when: `validate.py` passes: pulse `<=250` words, `<=5` themes, `<=6` bullets, quotes verbatim in CSV, links in allowlist, numbers in explainer present in cited source text, and `"Last checked: <date>"` present.
- Command: `python src/generate.py` then `python src/validate.py`.

## Phase 5 - Streamlit approval gate (complete)
- Files: `app.py`, `tests/test_phase5.py`.
- Actions: show the pulse, fee explainer, source links, validation result, and Approve/Reject controls. No MCP action may run before Approve.
- Done when: Reject clears stale approval and runs no external action; Approve sets a local approval record and exposes only the approved payload to Phase 6.
- Command: `streamlit run app.py`.

## Phase 6 - MCP actions (complete)
- Files: `src/mcp_actions.py`, local FastMCP server/client config, `tests/test_phase6.py`.
- Actions: implement `append_to_doc` and `create_email_draft` only. Wrap Docs and Gmail APIs as a local MCP server called by Streamlit after Approve. If FastMCP proves too complex, fall back to direct API calls behind the same two functions. Never implement send.
- Done when: dry-run tests prove no action before Approve, append writes the required fields, draft subject is `"Weekly Product Pulse + Customer Clarification - <date>"`, and no send capability exists.
- Command: run local MCP tests with mocked Docs/Gmail clients.

## Phase 7 - MCP result recording and clean UI (complete)
- Files: `src/generate.py`, `src/mcp_client.py`, `src/google_clients.py`, `src/ui.py`, `app.py`, `.streamlit/config.toml`, `test_mcp.py`, `tests/test_phase7.py`.
- Actions: record run-scoped Doc/Draft IDs, disable Approve after the first click, remove raw JSON from the UI, highlight quotes, and keep exactly two MCP tools with no send function.
- Done when: standalone MCP test passes with a TEST payload, approval gating still holds, supporting quotes are separated, and the full suite plus compile check pass.
- Command: `python test_mcp.py`, `python -m unittest discover -s tests -v`, and `python -m compileall -q app.py config.py src test_mcp.py tests`.

## Phase 8 - Final packaging (complete)
- Files: `README.md`, `outputs/weekly_pulse.md`, `outputs/doc_snippet.txt`, `outputs/email_draft.txt`, `outputs/reviews_sample.csv`, `outputs/sources_list.md`, `tests/test_phase8.py`.
- Actions: document setup, run order, approval location, fee issue identified, guardrails, and Google credential setup without secrets.
- Done when: all required deliverables exist and the full test suite plus compile check pass.
- Command: `python -m unittest discover -s tests -v` and `python -m compileall -q app.py config.py src test_mcp.py tests`.

## Phase rule
- Complete only the active phase, run its "done when" checks, report files changed, then stop for approval before starting the next phase.
