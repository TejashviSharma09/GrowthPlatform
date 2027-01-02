# 8.1 — Test pyramid

Scope: synthetic salon and gym; no paid providers or customer data.
Baseline main a0185f1: 176 API tests passed, 26 PostgreSQL tests skipped in
the patch preparation environment. Existing suites cover rounding, state
transitions, locks, payments, channels, AI grounding and reporting. Phase 8
adds public response allowlists, sanitized validation, loopback-only Python
test networking, two branches per tenant, RTL/Vitest and Playwright preview
flows on mobile and desktop. Existing role and clock injection fixtures are
reused. Browser previews do not establish real persistence or staff workflow.
Actual API/database lead-to-report coverage is supplemented in 8.3.

Run from api: `uv sync --frozen; uv run --no-sync pytest`.
From web: `npm ci; npm test; npm run build; npx playwright install chromium; npm run test:e2e`.
No external provider or Redis required. Browser traces/screenshots disabled.
The Python socket guard is not a network sandbox for native code or subprocesses;
CI must enforce the broader execution boundary independently.
