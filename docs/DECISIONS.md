# Decision log

| Decision | Alternative considered | Reason / trade-off |
|---|---|---|
| FastAPI with a small JSON API | Flask or a separate assistant service | Request validation and OpenAPI come with FastAPI. Splitting a local demo into services adds deployment friction. |
| SQLite with WAL, immediate write transactions | PostgreSQL or an in-memory ledger | Persistence survives restarts and transactions serialize competing writers. SQLite limits write concurrency; PostgreSQL would be the next step for production. |
| Advisory LLM, deterministic financial actions | Give the LLM direct purchase tools | A classifier error must not alter a balance or authorize an action. Known routes use local logic. Unknown wording may call Groq (with explicit `User-Agent`, a bounded model-specific completion budget (256 for GPT-OSS, 96 for others), and one bounded retry on transient 429/5xx/network errors) before acquiring the SQLite write lock; only the category/topic/language enum is accepted and a vetted localized response is rendered; latency/reason are logged. |
| Browser Web Speech API with editable preview | Vapi / auto-submitting voice commands | Requires no server secrets, keeps voice on the exact same `/chat` confirmation path, and lets users fix Hinglish transcription errors before sending. Trade-off: depends on browser support (Chrome/Edge) and microphone permission. |
| Integer paise and 0.0001 g units | Float arithmetic | Rounding is explicit and testable. At ₹6,500/g, ₹10.08 rounds to 0.0016 g; truncation would produce 0.0015 g. |
| Expiring confirmation intent | Treat a request containing “buy” as approval | A question or mistaken classification should not create a ledger row. A confirmation locks the quote and identifies the operation. |
| Persist idempotency results with writes | Dedupe on text alone | A retry and an intentional second purchase may have identical text. A scoped key and fingerprint distinguish them; different data with the same key is rejected. |
| Due-date uniqueness, bounded catch-up and monthly anchor | Worker memory or 30-day intervals | Unique plan/date prevents retries from charging twice. Jan 31 → Feb 28/29 → Mar 31 instead of drift; resume skips paused dates. Demo-only simulated horizon. |
| Fail closed when the quote source fails | Use an unmarked stale price | No write if the price cannot be determined. A changed one-time quote needs a new confirmation; the scheduler retries later. |
| Ordered audit and opt-in user capabilities | Unstructured logs or production identity stack | Correlate user requests, intents, plan dates and ledger IDs. Optional HMAC capability guards API reads/writes. Default local synthetic dashboard remains trusted; production needs full identity and stronger redaction. |
