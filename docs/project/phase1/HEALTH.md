# Task 1.4 — Local health and same-origin API

- GET /health/live answers independently of database availability.
- GET /health/ready performs SELECT 1 with a short DB connection, pool and
  statement timeout. It returns 503 and a generic body if configuration or
  connectivity fails. This checks availability, not schema correctness.
- Next.js /api/health/live and /api/health/ready forward only to the fixed
  loopback API; unknown paths return 404. No general proxy or credential
  forwarding is implemented. This is for host-local development only.
- The browser checks readiness on demand, displays pending/success/failure,
  and never sees database credentials.

Start the API and web terminals as in [bootstrap](BOOTSTRAP.md), and optionally
start PostgreSQL as in [database](DATABASE.md). Then from the root:

```bash
python scripts/smoke_phase1.py --db-ready  # healthy PostgreSQL
docker compose stop db
python scripts/smoke_phase1.py             # liveness remains true, readiness 503
docker compose up -d --wait db
```

Run API tests with `cd api && uv run --no-sync pytest`. Unit tests simulate
availability and failure; the smoke checks perform real HTTP requests.
Rollback source only; no migration changes.
