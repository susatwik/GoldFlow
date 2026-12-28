# AI use

ChatGPT/Codex assisted with architecture, backend and frontend implementation, tests, documentation, debugging and the original gold-coin illustration. Susatwik supplied the assignment and product visual references. Groq is an optional runtime classifier. Following the initial HTTP 403, authenticated Groq access and a complete live flow were verified with the replacement model; provider failures are covered by mocked tests.

## An observed correction

The first HTTP verification script used the default HTTPX environment configuration:

```python
client = httpx.Client(base_url=base, timeout=10)
```

Although the in-process test suite passed, the live run failed before sending a request because HTTPX inherited a SOCKS proxy with no installed SOCKS transport. For a localhost-only verifier the proxy is unnecessary.

The corrected implementation uses the same HTTPX-compatible interface (now httpx2):

```python
client = httpx.Client(base_url=base, timeout=10, trust_env=False)
```

The subsequent live run exercised health, conversation, one purchase, three installments and audit correlation. The current output is in `evidence/http_verifier.txt`.

This was an AI-assisted debugging correction, not a claim of a personally authored fix. Candidate-led review and any separate personal before/after improvement must be added by the candidate after running and reviewing the code.

## Additional observed issues fixed during continuation

1. **Groq HTTP 403 misread as a key/account block (`llm.py`)**: the initial `urllib` request omitted a `User-Agent` header, so Cloudflare rejected Python's default `Python-urllib/...` header with `HTTP 403` (`error code: 1010`). Adding `User-Agent: GoldFlow/1.0 (+https://github.com/susatwik/GoldFlow)` bypassed the edge block and reached Groq's API endpoint (confirmed unauthenticated: HTTP 401 `invalid_api_key` JSON in `evidence/groq_edge_probe.txt`). Also switched `max_tokens` to `max_completion_tokens`, added bounded retry for transient failures, and logged `latency_ms`, `attempts`, and sanitized `fallback_reason`.
2. **Audit redaction broke hex intent IDs (`app.py`)**: `(?<!\d)\d{10,16}(?!\d)` matched 10–16 consecutive digits inside a 32-character hex UUID (turning `confirm c8bbe62925394914abff8913ae11bf0f` into `confirm c8bbe[redacted identifier]abff8913ae11bf0f` in logs). Tightened the boundary to `(?<![A-Za-z0-9])\d{10,16}(?![A-Za-z0-9])` and added a regression test.

3. **Groq default model and completion budget (`llm.py`)**: authenticated model discovery showed the old Llama identifier was not listed, and the GPT-OSS model returned an invalid final response under a 12-token cap. Switching to `openai/gpt-oss-20b` with `reasoning_effort=low` and `max_completion_tokens=256` produced a valid label. The live integrated test reported one successful attempt and 3,844 ms provider latency (historical result), followed by the complete financial simulation. A regression test rejects empty final output even if reasoning text contains a valid label. This was AI-assisted and verified against the real API; not a claim of personal authorship.

4. **Structured advisory language mismatch**: the initial schema sometimes selected Devanagari Hindi for Roman Hinglish input. Input-script/phrase normalization corrected this; authenticated verification produced English, Hindi and Hinglish answers with no ledger changes. The model selects only validated topic/language enums; the server renders approved educational content rather than trusting arbitrary generated claims.
