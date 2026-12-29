# Phase 0 disposable synthetic demo

From repo root, Python 3.12:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r phase0/requirements.txt
python -m unittest discover -s tests -v
python -m uvicorn phase0.demo:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in your browser. One process only, loopback only.
Choose salon, submit sample bridal request, assign, preview an estimate,
mark contacted, mark attended consultation. Then choose gym, simulate
an attended trial, assign, preview a reminder, mark contacted and simulate
paid membership. Watch pending count decrease. No actual external actions.
For direct API inspection see http://127.0.0.1:8000/docs.
Restart server to clear in-memory fixtures; no customer data allowed.

The demo uses FastAPI/Pydantic and lightweight static HTML/JS, not Next.js.
It deliberately has no authentication, tenant isolation, persistence,
webhook, production exposure, AI, payment processing or delivery service.
It is not safe to deploy publicly. Phase 1–2 will create the real stack.
A process-local lock serializes transitions/creation; same creation UUID and
payload replays the original response, conflicting payload returns 409.
No durable idempotency or concurrency claim across processes.
Learn: API contracts, input validation, state changes, idempotency, fake
provider previews and UI error handling.
