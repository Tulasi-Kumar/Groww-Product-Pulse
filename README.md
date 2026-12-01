# Groww Weekly Pulse Handoff

Deliverables for the Milestone 5 Groww review prototype. All artifacts are local and contain no secrets.

## Run order

Use the Streamlit UI for the normal flow: click **Run analysis**. It loads the cached CSV for today's fixed 70-day window when available, otherwise fetches it, then runs Stage 1 → Stage 2 → validation.

CLI equivalents from the project root in PowerShell:

```powershell
$start = (Get-Date).AddDays(-70).ToString("yyyy-MM-dd")
$end = (Get-Date).ToString("yyyy-MM-dd")
$csv = "data/reviews_$start`_$end.csv"
& ".\.venv\Scripts\python.exe" src/scrape.py $csv $start $end
& ".\.venv\Scripts\python.exe" src/themes.py $csv
& ".\.venv\Scripts\python.exe" src/sources.py
& ".\.venv\Scripts\python.exe" src/generate.py $csv
& ".\.venv\Scripts\python.exe" src/validate.py $csv
& ".\.venv\Scripts\python.exe" -m unittest discover -s tests -v
& ".\.venv\Scripts\python.exe" -m streamlit run app.py
```

The active CSV path is recorded in `outputs/reviews_manifest.json`, and tests resolve it through `config.active_reviews_csv()`. The standalone MCP smoke test is:

```powershell
& ".\.venv\Scripts\python.exe" test_mcp.py
```

## Handoff artifacts

Fetch clears all sources-derived outputs. Analysis regenerates:

- `outputs/insights.json` — Stage 1 labels, ID-only model output, and quote IDs.
- `outputs/sources.json` — fetched text and sentence IDs from official URLs.
- `outputs/weekly_pulse.md` — final weekly pulse.
- `outputs/fee_explainer.md` — grounded explainer with exactly 2 official links.
- `outputs/comms.json` — combined Stage 2 payload for approval.
- `outputs/validation_report.json` — validation checks for the active run.
- `outputs/sources_list.md` — full official source list, 6 URLs.
- `outputs/doc_snippet.txt` — exact text appended to the Google Doc.
- `outputs/email_draft.txt` — Gmail draft text with subject line, pulse, and fee explainer.
- `outputs/reviews_sample.csv` — 100 evenly sampled reviews across the full window.

## Where approval happens

Approval is in the Streamlit UI (`app.py`). After validation passes, click **Approve**. The app writes `outputs/approval.json` and enables **Append to Doc** and **Create Gmail Draft**.

- MCP actions run only after approval.
- There is no send function.
- Reject clears stale approval and disables the action buttons.
- All widgets are disabled while a fetch or analysis is running.
- The green Streamlit theme is configured in `.streamlit/config.toml`.

## Fee issue identified from reviews

The last completed run identified fee code `brokerage`, label `Brokerage`, with 3 evidence review IDs in `outputs/insights.json`. The related theme was `High Charges and Fees`, counted across all analyzed reviews.

The explainer uses only fetched text from allowlisted Groww and SEBI URLs. The full 6-URL source list is in `outputs/sources_list.md`.

## Guardrails summary

- Gemini runs at temperature `0` and returns labels and IDs only.
- Code pulls all quote text from the selected-range CSV recorded in the manifest.
- Reviews with PII, third-party individuals, or legal-case references are excluded from quotes.
- Pulse: `<=250` words, at most 5 themes, at most 6 bullets, and quotes verbatim from the CSV.
- Explainer: only allowlisted official source text; anything not in source text is `not stated`.
- Scraper: pages back up to 70 days, caps the sample at 4000 reviews, and preserves the full date span.
- `run_id` changes with CSV checksum and selected date range.
- MCP server exposes exactly two tools: `append_to_doc` and `create_email_draft`. No send capability exists.
- The UI hides raw JSON and shows only review content, validation state, and the two approved actions.

## Google credentials setup

No API keys or tokens are stored in this repository.

1. Create or use a Google Cloud project.
2. Enable the Google Docs API and Gmail API.
3. Configure an OAuth consent screen for a desktop app.
4. Download the OAuth client secret and save it locally as `credentials.json` in the project root.
5. Create `.env` with only:

```env
GEMINI_API_KEY=your_gemini_api_key
GOOGLE_DOC_ID=your_google_doc_id
GMAIL_USER=me
```

6. Share the target Google Doc with the OAuth account.
7. On the first approved MCP action, a local browser OAuth flow creates `token.json`.

`credentials.json`, `token.json`, and `.env` are gitignored. Never commit them.

## Streamlit Community Cloud

- Repository: `https://github.com/Tulasi-Kumar/Groww-Product-Pulse`
- Main file path: `app.py`
- Add `GEMINI_API_KEY` in the app's Streamlit secrets before running analysis online.
- For approved Docs/Gmail actions online, paste the contents of the gitignored `.streamlit/secrets.toml` into the app's Secrets field. It includes `GOOGLE_TOKEN_JSON`, so the server can refresh Google access without a browser OAuth flow.
- `GOOGLE_DOC_ID` and `GMAIL_USER` are only needed for the approved Docs/Gmail actions.
- Stage 1 prompts an evenly spaced sample capped at 900 reviews; theme counts and quotes still use every PII-free review in the selected CSV.
- Keep OAuth files and secrets out of the repository.

The deployed app is available at https://groww-appuct-pulse.streamlit.app/. It is public because the repository is public. User-facing errors are shown as plain-language messages; technical details stay in server logs only.
