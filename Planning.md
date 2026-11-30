I'm building Milestone 5: "RAGs & Context Engineering" for Groww.

PROBLEM: Build an AI workflow that turns raw Groww Play Store reviews (last 8-12 weeks, CSV) into:
(1) a structured internal weekly product pulse and (2) a standardized fee explainer for a fee users are confused about.

REQUIREMENTS
Stage 1 - Review Intelligence: cluster into max 5 themes, identify top 3, extract 3 real verbatim quotes, flag 1 recurring fee/charge confusion traced to review text.
Stage 2 - Communication:
 - Weekly pulse: <=250 words with top themes, supporting quotes, key observation, 3 action ideas.
 - Fee explainer: <=6 bullets, neutral facts-only tone, 2 official source links, "Last checked: <date>". Must be grounded in fetched official pages (RAG), not model memory.
Approval-gated MCP: after a user Approve step, (a) append to Google Doc {date, top_themes, weekly_pulse, identified_fee_issue, explanation_bullets, source_links}; (b) create Gmail DRAFT (never send) with subject "Weekly Product Pulse + Customer Clarification - <date>" and body = pulse + fee explainer as a reusable support snippet.

MY PLAN: Insight stage -> insights.json -> Comms stage -> validation checklist -> Approve/Reject in Streamlit -> MCP actions. Suggested structure: app.py, config.py, data/reviews.csv, src/{scrape,themes,sources,generate,validate,mcp_actions}.py, outputs/, README.md.

CONSTRAINTS: free tools only, Streamlit UI, hallucination controls in AGENTS.md (read it).

DELIVERABLES: working prototype link, pulse file, doc snippet, email draft, reviews CSV sample, 4-6 source URLs, README (how to run, where approval happens, fee issue identified).

TASK NOW: Do NOT write code. Produce:
1. Final architecture (data flow, JSON schemas for insights.json and outputs)
2. Phase-wise action plan with a clear "done when" test for each phase
3. Risks and how each is mitigated
4. Anything you'd change in my plan and why
Then wait for my approval.
Implement mcp_actions as a local MCP server (FastMCP) wrapping the Docs and Gmail APIs. The Streamlit app calls it as an MCP client only after Approve. If this proves too complex, fall back to direct API calls.