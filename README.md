# GoldFlow

An independent assessment prototype for the Kuber.AI digital-gold journey, built as GoldFlow. This is not Simplify Money’s official application. The assistant can explain gold, calculate a quote, request confirmation, and record a simulated transaction. The web dashboard reads the same ledger and audit stream as the API.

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

For the manual walkthrough, see [Demo steps](docs/DEMO.md). The main-branch CI also produces an actual captioned browser screen capture as an downloadable **GoldFlow-Walkthrough** artifact. It uses real API interactions and test output, but does not substitute for your own explanation during an interview. No API credentials are configured in CI.

## Design

- **FastAPI + SQLite**: one service, a durable ledger, and no external infrastructure for the core workflow.
- **Conversation**: explicit classification and deterministic responses cover gold education, amount/price requests, purchases, SIPs, ambiguous requests, and out-of-domain text. Unknown wording falls back to an optional Groq classifier (`openai/gpt-oss-20b`, with low reasoning effort and a 256-token completion budget, explicit `User-Agent` header to avoid Cloudflare Error 1010, bounded retry on transient 429/5xx/network errors). It returns a strict category/topic/language schema; vetted localized educational text is selected outside transaction authorization. Provider calls happen outside the SQLite write lock. It cannot choose amounts, create payment intents, or authorize mutations. Provider, model, status, latency, attempt count, and sanitized fallback reason appear in the assistant and audit trail.
- **Voice input (optional bonus)**: the Assistant page adds browser Web Speech API microphone input (`en-IN` and `hi-IN`) with an editable transcript preview before sending, plus an optional read-aloud toggle (`speechSynthesis`). Transcripts route through the same `/users/{user}/chat` endpoint and explicit confirmation flow; no API key is needed or exposed in frontend code. Text input remains the fallback when voice is unsupported or denied.
- **Precision**: INR stored as integer paise; gold as integer units of 0.0001 g. Decimal ROUND_HALF_UP at conversion, fixed-format strings at API boundaries. ₹10 is the sandbox minimum; ₹100,000 is its maximum. A ₹10 SIP minimum is a sandbox assumption.
- **Confirmation and retries**: chat order proposals expire after 15 minutes. Each mutation has a user-scoped idempotency key and request fingerprint. Confirmation and its ledger effect commit together. A retry returns the saved result; a new operation requires a new key.
- **Scheduling**: dates are evaluated in IST. Daily, weekly and monthly cadences; month-end anchors are preserved. A worker checks due plans every 30 seconds. The demo-only endpoint advances the evaluation horizon. Unique SIP ID + due date prevents duplicate installments. An identical paused plan must be resumed or cancelled instead of creating a parallel schedule.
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

In a second terminal after boot, ask the dashboard assistant **“What are the trade-offs of holding bullion?”**. This wording bypasses the local gold keyword rules and triggers the Groq fallback. A successful response shows `Groq classification · GOLD_INFO` and an `llm_fallback` audit event; provider failure shows vetted local education (when the gold topic is recognized) or a clarification, with safe status. No order is placed either way. `python -m llm` is a separate live diagnostic that exits nonzero if the expected structured classification is not returned. Core deterministic routes work without a key.

Do not show the key, environment variables or .env file in a recording. Use a fresh key locally; do not commit it.

## Verification evidence

- [Final regression suite](evidence/pytest.txt): 130 passing, no failures, skips or warnings.
- [Independent reviewer probes](evidence/reviewer_probes.txt): 10 new messages, 3 new call sequences and 1 invalid-anchor regression; all passed after fixing compact INR parsing and negated SIP controls. These are local probes, not the recruiter’s private tests.
- [HTTP reference flow](evidence/http_verifier.txt): ₹633.33, 0.0975 g, four ledger rows; no duplicate charges; audit IDs match.
- [Live Groq multilingual trace](evidence/groq_authenticated_live.txt): three real authenticated English/Hindi/Hinglish requests, each one attempt; repeat keys return stored results, no financial effects.
- [Dependency audit](evidence/dependency_audit.txt): security-patched compatible pins; no known vulnerabilities in the fresh resolved environment at audit time. Starlette's test client now uses httpx2, removing the previous deprecation warning.
- [Rounding mutation](evidence/rounding_mutation_check.txt): intentional truncation caused six failures; correct rounding restored.
- [Docker execution log](evidence/docker_verification.txt): CI built and started the image, ran 114 container tests (prior run) and the reference verifier, checked restart health and removed its volume/network.
- [Browser evidence](evidence/browser_verification.json) and [CI](https://github.com/susatwik/GoldFlow/actions): previous full Chromium run, current workflow runs Docker Compose build/start, health, tests, verifier, restart, browser and cleanup. See latest CI logs for the actual outcome.
- [Reconciliation sample](evidence/reconciliation_output.json) and [Groq edge/model discovery](evidence/groq_edge_probe.txt).

## Security boundary and limitations

This is a **loopback-only synthetic sandbox**, not a payment platform. No actual gold purchases, payments, KYC or live market prices. User paths and all data queries are scoped to a synthetic ID; the default dashboard trusts the local operator. Do not expose the default server to the network. SQLite serializes writers; provider calls occur outside the write lock. Concurrent duplicate requests may make redundant provider requests but cannot duplicate ledger writes. Redaction is not sufficient for real PII.

For an API-only integration, optionally set `GOLDFLOW_API_SECRET` to a random secret at least 32 characters long. The server then requires an HMAC-SHA256 capability per user on every user route; missing or mismatched capabilities return 401. Generate a token for the intended synthetic user with the secret in your local environment:

```sh
python -c 'import os,hmac,hashlib; print(hmac.new(os.environ["GOLDFLOW_API_SECRET"].encode(),b"demo",hashlib.sha256).hexdigest())'
```

Pass the resulting token as `X-GoldFlow-User-Token` (keep it private). Leave the secret unset for the local dashboard/verification lab. This optional guard is not identity registration, session revocation or production authorization. Direct API purchase, SIP creation, and status changes require explicit `confirmed: true`; chat uses expiring one-time intents.

The limited Groq topic/language schema deliberately renders vetted educational statements, not unrestricted generation or personalized recommendations. Local responses remain available on provider outages. Actual model availability can change. Voice is a browser-dependent optional feature; hardware microphone and speech accuracy are unverified. No production load or all-browser certification.

- [Decision log](docs/DECISIONS.md)
- [AI use and observed corrections](docs/AI_DISCLOSURE.md)
- [Demo commands](docs/DEMO.md)

The real app purchase teardown, referral feedback, personal walkthrough recording and CV are submitted separately. This repository contains the technical sandbox, not evidence of a real purchase.
