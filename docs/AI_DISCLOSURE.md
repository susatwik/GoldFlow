# AI use

ChatGPT/Codex assisted with architecture, backend and frontend implementation, tests, documentation, debugging and the original gold-coin illustration. Susatwik supplied the assignment and product visual references. Groq is an optional runtime classifier. A live request returned HTTP 403; mocked contract and failure tests verify the integration but not successful live access.

## An observed correction

The first HTTP verification script used the default HTTPX environment configuration:

```python
client = httpx.Client(base_url=base, timeout=10)
```

Although the in-process test suite passed, the live run failed before sending a request because HTTPX inherited a SOCKS proxy with no installed SOCKS transport. For a localhost-only verifier the proxy is unnecessary.

The corrected implementation uses:

```python
client = httpx.Client(base_url=base, timeout=10, trust_env=False)
```

The subsequent live run exercised health, conversation, one purchase, three installments and audit correlation. The current output is in `evidence/live_http_premium.txt`.

This was an AI-assisted debugging correction, not a claim of a personally authored fix. Candidate-led review and any separate personal before/after improvement must be added by the candidate after running and reviewing the code.
