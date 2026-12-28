# Walkthrough (4 min 40 sec target)

Start a new synthetic user in the dashboard and keep the terminal visible. The assignment asks for a personal screen recording of the live application, not an edited preview.

| Time | Demonstration |
|---|---|
| 0:00–0:35 | Boot the service with Docker Compose or the platform launcher and open the dashboard. Explain the one-service architecture and simulated scope. |
| 0:35–1:10 | Ask “Is gold a good investment right now?” and request an illustrative ₹500 quote. Show that neither creates a ledger entry. |
| 1:10–1:50 | Enter ₹333.33 in Buy gold. Review 0.0513 g, confirm, then retry the same action. Show the same ledger ID. |
| 1:50–2:35 | Create a ₹100 daily SIP starting tomorrow; confirm. Select the next three daily due dates and run installments. Repeat the scheduler request. |
| 2:35–3:15 | Open Overview and switch INR/gold chart units. Show ₹633.33, 0.0975 g and four records. Open Audit trail and expand ledger events for the same user. |
| 3:15–3:55 | Run the current pytest suite in the terminal. Explain the rounding-up regression test and atomic idempotency. |
| 3:55–4:40 | Run reconciliation on the sample and report limitations. Close before five minutes. |

## Command list

```sh
docker compose up --build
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
