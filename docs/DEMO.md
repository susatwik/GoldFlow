# Walkthrough (4 min 40 sec target)

Configure a valid Groq key off-camera if available (README). Never display the key or .env. Start a new synthetic user in the dashboard and keep the terminal visible. The assignment asks for a walkthrough of the live application. The main-branch CI creates a captioned automated recording; use it for rehearsal or record your own narration over a live demonstration. The recorded CI environment uses the local fallback, not a mocked Groq success.

| Time | Demonstration |
|---|---|
| 0:00–0:25 | Boot the service with `docker compose up --build` (or `start_goldflow.cmd` / `./start_goldflow.sh`) and open the dashboard. State clearly that all transactions are simulated. |
| 0:25–1:05 | Ask “Is gold a good investment right now?” then “What are the trade-offs of holding bullion?” to demonstrate deterministic rules followed by Groq fallback. Show the routing label (model, latency, or fallback reason). The verified model is `openai/gpt-oss-20b`. Neither creates a ledger entry. |
| 1:05–1:45 | Enter ₹333.33 in Buy gold. Review `0.0513 g`, confirm, then click **Retry last request** to show the exact same ledger ID and no double charge. |
| 1:45–2:45 | Create a ₹100 daily SIP starting tomorrow; confirm. Select the next three daily due dates and run installments. Repeat the scheduler request and show zero extra rows. |
| 2:45–3:25 | Open Overview (switch INR/gold chart units) to show ₹633.33, 0.0975 g and 4 rows. Open Audit trail and expand `llm_fallback`, `confirmation_requested`, `ledger_committed`, and `retry_replayed` for the same user. |
| 3:25–4:05 | Run reconciliation on the sample in Verification lab (3 anomalies detected). Optionally click the Assistant microphone icon, speak a command in English/Hinglish, review the editable preview transcript, and send it through the shared `/chat` route. |
| 4:05–4:45 | In the terminal, run `python -m pytest -q` (116 passing) and `python verify.py --compact`. Briefly mention the `ROUND_HALF_UP` → `ROUND_FLOOR` mutation check failing 4 tests. |
| 4:45–5:00 | Summarize key decisions (Decimal paise/units, advisory LLM, idempotency, SQLite write serialization) and honest limitations (no live payments, Docker/browser caveats). |

## Command list

```sh
docker compose up --build
# Optional live provider check (requires valid local key):
docker compose exec api python -m llm
docker compose exec api python verify.py --compact --step
docker compose exec api python -m pytest -q
docker compose exec api python reconcile.py docs/reconciliation_demo.json
```

Optional Chromium checks, using a running server and the Python virtual environment:

```sh
python -m pip install playwright==1.62.0
python -m playwright install chromium
python scripts/browser_smoke.py
python scripts/responsive_smoke.py
```

Use `BASE_URL` to point at another local port and `CHROMIUM_EXECUTABLE` if using an existing Chromium executable. Screenshots and result summaries are produced by the browser scripts.

**Narration:** “Groq handles ambiguous educational wording, not transactions. The model returns a validated educational category, topic and language; vetted text is rendered locally. If the provider times out or refuses access, the backend selects a safe local answer or asks for clarification. The model never selects amounts or confirms purchases.” Show the real result, not a mocked success. No facecam is specified by the assignment; a screen recording with your own narration is sufficient.
