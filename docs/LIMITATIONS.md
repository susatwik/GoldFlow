# Known limitations

- All purchases are simulated. No live gold platform, authentication, KYC, payment-provider callbacks, regulated personalized recommendations or real funds. A production version needs authorized accounts, payment idempotency, verified webhooks, a durable outbox and reconciliation.
- The fixed ₹6,500/g price is illustrative; dependency failure is injectable, not a live price-provider outage. A live Groq request returned HTTP 403; a successful authenticated response remains unverified. The provider contract and failure handling are tested using mocked responses. The core works without credentials.
- SQLite serializes writers. Groq calls run before the write transaction; concurrent retries may make redundant classifier calls but commit only one response. At higher load, use PostgreSQL, a durable scheduler and provider request coordination.
- Audit is for synthetic identifiers. Basic redaction is not sufficient for real PII. Read APIs are not authenticated.
- Browser checks used Chromium; other browsers, accessibility certification, and production load remain unverified. Docker configuration is supplied but no local Docker engine was available.
- Voice and a second specialist capability were not implemented. The reconciliation bonus is implemented and tested.
- The real product teardown and referral one-pager are separate candidate evidence; this build was started from the written specification and supplied visual references, before a verified real purchase journey. The ₹10 minimum matches the supplied public-site reference; the SIP minimum is an assumption.
