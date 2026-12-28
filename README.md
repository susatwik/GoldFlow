# GoldFlow

A Python sandbox for conversational digital gold purchases and recurring gold SIPs. The assistant can explain gold, calculate a quote, request confirmation, and record a simulated transaction. The web dashboard reads the same ledger and audit stream as the API.

**No real funds, payment gateway, KYC, or live market quotes.** Use synthetic user IDs only.

## Run locally

With Docker and Compose v2 installed:

```sh
git clone https://github.com/susatwik/GoldFlow.git
cd GoldFlow
docker compose up --build
```

Open <http://127.0.0.1:8000> (dashboard) or <http://127.0.0.1:8000/docs> (OpenAPI).

Without Docker, install Python 3.12+ (3.12 preferred; 3.13 also verified) and run `start_goldflow.cmd` (Windows) or `./start_goldflow.sh` (Linux/macOS). Each creates a virtual environment, installs the dependencies, enables demo mode, and starts the local server. The first installation needs network access.

## Verify

From a second terminal:

```sh
docker compose exec api python -m pytest -q
docker compose exec api python verify.py --compact
```

For the virtual-environment setup, use `.venv/Scripts/python.exe` on Windows or `.venv/bin/python` on Linux/macOS in place of `docker compose exec api python`.

The verifier opens a fresh synthetic account, asks a question, requests a quote, confirms one ₹333.33 purchase, retries it, creates a ₹100 daily SIP, runs three installments, retries the scheduler, and correlates the ledger with audit events. Expected total: **₹633.33 and 0.0975 g in four ledger rows** at the fixed demonstration price of ₹6,500/g. It fails if the expected records or replay behavior differ. Add `--step` to pause between steps.

The dashboard's **Verification lab → Run full demo** performs the same scenario without the CLI. **Analyze sample** detects duplicate records, two actual charges for one operation, and a charge missing confirmation.

For the manual walkthrough, see [Demo steps](docs/DEMO.md).

## Design

- **FastAPI + SQLite**: one service, a durable ledger, and no external infrastructure for the core workflow.
- **Conversation**: explicit classification and deterministic responses cover gold education, amount/price requests, purchases, SIPs, ambiguous requests, and out-of-domain text. Unknown wording falls back to an optional Groq classifier (`openai/gpt-oss-20b`, with low reasoning effort and a 256-token completion budget, explicit `User-Agent` header to avoid Cloudflare Error 1010, bounded retry on transient 429/5xx/network errors). It returns only `GOLD_INFO` or `OTHER`, outside the SQLite write lock. It cannot choose amounts, create payment intents, or authorize mutations. Provider, model, status, latency, attempt count, and sanitized fallback reason appear in the assistant and audit trail.
- **Voice input (optional bonus)**: the Assistant page adds browser Web Speech API microphone input (`en-IN` and `hi-IN`) with an editable transcript preview before sending, plus an optional read-aloud toggle (`speechSynthesis`). Transcripts route through the same `/users/{user}/chat` endpoint and explicit confirmation flow; no API key is needed or exposed in frontend code. Text input remains the fallback when voice is unsupported or denied.
- **Precision**: INR stored as integer paise; gold as integer units of 0.0001 g. Decimal ROUND_HALF_UP at conversion, fixed-format strings at API boundaries. ₹10 is the sandbox minimum; ₹100,000 is its maximum. A ₹10 SIP minimum is a sandbox assumption.
- **Confirmation and retries**: chat order proposals expire after 15 minutes. Each mutation has a user-scoped idempotency key and request fingerprint. Confirmation and its ledger effect commit together. A retry returns the saved result; a new operation requires a new key.
- **Scheduling**: dates are evaluated in IST. Daily, weekly and monthly cadences; month-end anchors are preserved. A worker checks due plans every 30 seconds. The demo-only endpoint advances the evaluation horizon. Unique SIP ID + due date prevents duplicate installments.
- **Dependency failure**: unavailable prices fail closed and roll back the mutation. A changed quote requires fresh confirmation. SIPs use the price at execution.
- **Traceability**: every successful mutation records input classification, confirmation, correlated IDs and result in a per-user ordered audit log. Rejected requests and retries are logged. The chart shows cumulative recorded contributions, not a forecast.

```mermaid
flowchart LR
    A[Chat or API] --> B[Validate and classify]
    B --> C[Quote and confirmation]
    C --> D[Atomic SQLite transaction]
    S[Due-date scheduler] --> D
    D --> E[Ledger]
    D --> F[Audit and idempotency]
    E --> G[Dashboard]
```

### API

| Method | Path | Purpose |
|---|---|---|
| GET | `/`, `/health`, `/dashboard/status` | UI, health and quote-source status |
| POST | `/users/{user}/chat` | Question, quote, confirmation, SIP intent |
| POST | `/users/{user}/purchases` | Confirmed one-time simulated purchase |
| POST | `/users/{user}/sips` | Confirmed recurring plan |
| POST | `/users/{user}/sips/{sid}/status` | Pause, resume or cancel |
| GET | `/users/{user}/sips` | Plans |
| GET | `/users/{user}/ledger` | Transactions |
| GET | `/users/{user}/audit` | Ordered trace |
| GET | `/users/{user}/overview` | Consistent totals, records and plans |
| POST | `/users/{user}/demo/run-due` | Simulate due installments |
| POST | `/demo/reconcile` | Reconcile synthetic event records |

Mutating requests require an `Idempotency-Key` header; reuse it only for the same request. Amounts are decimal **strings**. Example (while the server is running):

```sh
curl -X POST http://127.0.0.1:8000/users/demo/chat \
  -H 'Content-Type: application/json' -H 'Idempotency-Key: quote-example-1' \
  -d '{"message":"How much gold can I buy for 500 rupees?"}'
```

Set `PRICE_UNAVAILABLE=1` before startup to test the quote failure; restore it and retry. Do not enter real personal or financial data.

### Optional: Groq language fallback

For Docker Compose, copy `.env.example` to `.env` and set a valid Groq API key locally, before starting or recreating the container. The file is ignored by Git and excluded from Docker build context. Alternatively, export `GROQ_API_KEY` in the terminal before launching. `GROQ_MODEL` defaults to `openai/gpt-oss-20b`.

```sh
docker compose up --build
docker compose exec api python -m llm
```

For a non-Docker launch on PowerShell, configure the key without displaying it:

```powershell
$env:GROQ_API_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "Groq key" -AsSecureString)).Password
.\start_goldflow.cmd
```

In a second terminal after boot, ask the dashboard assistant **“What are the trade-offs of holding bullion?”**. This wording bypasses the local gold keyword rules and triggers the Groq fallback. A successful response shows `Groq classification · GOLD_INFO` and an `llm_fallback` audit event; provider failure shows a local clarification and its safe status. No order is placed either way. `python -m llm` is a separate live diagnostic that exits nonzero if the expected classification is not returned. Core deterministic routes work without a key.

Do not show the key, environment variables or .env file in a recording. Use a fresh key locally; do not commit it.

## Verification evidence

The updated backend passed **110 pytest tests** (including Groq contract, retry, Cloudflare 1010 sanitization, confirmation expiry, SIP resume/concurrency, generalization, reconciliation, and voice-UI checks) and the localhost HTTP verifier (**₹633.33 and 0.0975 g across 4 ledger rows**, matching audit IDs). Introducing an intentional `ROUND_HALF_UP` → `ROUND_FLOOR` defect caused 4 rounding tests to fail (`evidence/rounding_mutation_check.txt`). An unauthenticated probe against `api.groq.com` proved the prior HTTP 403 was Cloudflare Error 1010 rejecting Python `urllib`'s default `User-Agent`; adding `GoldFlow/1.0` reached Groq's endpoint and returned JSON HTTP 401 `invalid_api_key` (`evidence/groq_edge_probe.txt`). Authenticated model discovery returned HTTP 200 and showed that the old Llama default was no longer listed. The replacement GPT-OSS model initially returned no valid final label with a 12-token budget; setting low reasoning effort and 256 completion tokens produced `GOLD_INFO`. The live app then recorded a Groq result in 3,844 ms with one attempt, zero ledger rows before purchase approval, a same-key replay, a simulated purchase and three SIP installments; see [authenticated integration evidence](evidence/groq_authenticated_live.txt). Keys are not stored in the repository. Docker has not been run locally. Prior Chromium checks covered the purchase/SIP lifecycle, seven lab stages, reconciliation, and 30 responsive screen checks across five widths. The exact outputs are under [evidence](evidence/). GitHub Actions runs the unit suite and live verifier.

- [Decision log](docs/DECISIONS.md)
- [AI use and an observed correction](docs/AI_DISCLOSURE.md)
- [Known limitations](docs/LIMITATIONS.md)
- [Demo commands](docs/DEMO.md)

The real app purchase teardown, referral feedback, personal walkthrough recording and CV are submitted separately. This repository contains the technical sandbox, not evidence of a real purchase.
