# Decision log

| Decision | Alternative considered | Reason / trade-off |
|---|---|---|
| FastAPI with a small JSON API | Flask or a separate assistant service | Request validation and OpenAPI come with FastAPI. Splitting a local demo into services adds deployment friction. |
| SQLite with WAL, immediate write transactions | PostgreSQL or an in-memory ledger | Persistence survives restarts and transactions serialize competing writers. SQLite limits write concurrency; PostgreSQL would be the next step for production. |
| Advisory LLM, deterministic financial actions | Give the LLM direct purchase tools | A classifier error must not alter a balance or authorize an action. Known routes use local logic. Unknown wording may call Groq (with explicit `User-Agent`, a model-specific completion budget (256 for GPT-OSS, 12 for other configured models), and one bounded retry on transient 429/5xx/network errors) before acquiring the SQLite write lock; only two advisory labels are accepted, and latency/reason are logged. |
| Browser Web Speech API with editable preview | Vapi / auto-submitting voice commands | Requires no server secrets, keeps voice on the exact same `/chat` confirmation path, and lets users fix Hinglish transcription errors before sending. Trade-off: depends on browser support (Chrome/Edge) and microphone permission. |
| Integer paise and 0.0001 g units | Float arithmetic | Rounding is explicit and testable. At ₹6,500/g, ₹10.08 rounds to 0.0016 g; truncation would produce 0.0015 g. |
| Expiring confirmation intent | Treat a request containing “buy” as approval | A question or mistaken classification should not create a ledger row. A confirmation locks the quote and identifies the operation. |
| Persist idempotency results with writes | Dedupe on text alone | A retry and an intentional second purchase may have identical text. A scoped key and fingerprint distinguish them; different data with the same key is rejected. |
| Due-date uniqueness and bounded catch-up | Charge based on worker memory | The scheduler can restart or be called twice. A unique plan/date pair prevents repeats. Missed dates remain due; time-travel is demo-only. |
| Preserve monthly anchor, clamp shorter months | Advance by 30 days | Jan 31 → Feb 28/29 → Mar 31 rather than drifting. Resume skips installments that fell in the pause period. |
| Fail closed when the quote source fails | Use an unmarked stale price | No write if the price cannot be determined. A changed one-time quote needs a new confirmation; the scheduler retries later. |
| Ordered audit with IDs and limited input retention | Unstructured print statements or full personal logs | Correlate user requests, results, intents, plan/due dates and ledger rows. Synthetic data only; production would need access controls and stronger redaction. |
