# Phase 8 • Testing, continuous integration and release evidence

Run the relevant checks from the first pull request. This phase consolidates them into a repeatable release decision. Every deployed capability needs an owner, a passing test, monitoring and a recovery action.

## 8.1 Implement the test pyramid

| Layer | Tool | Representative check |
|---|---|---|
| Domain | pytest, parameterised fixtures | Rounding, cut-offs, quote revision, allowed transitions |
| Database | Ephemeral PostgreSQL and two independent sessions | RLS, concurrent capacity, idempotency and migrations |
| HTTP contract | FastAPI test client, OpenAPI diff | Staff-only fields absent from customer endpoints |
| Worker | Real queue in integration environment plus fake clock | Delayed opt-out, lease expiry, retry and stale approval |
| Integrations | Sanitised fixtures and provider sandbox | Webhook verification, reordering and reconciliation |
| UI | Vitest, React Testing Library | Validation, reduced motion, loading and retry |
| Browser | Playwright mobile and desktop | Lead → staff assignment → completion → report |
| AI | Offline fixtures plus budgeted evaluation job | Grounding, wrong-tenant denial, timeout and handover |
| Operations | Isolated restore and synthetic load | Recovery time, queue catch-up and duplicate prevention |

Create fixtures for two tenants, two branches each, different roles and identical offer names. Use an injected clock. Keep live notifications off, disable real payment keys and block unapproved outgoing traffic in CI.

## 8.2 Build the pipeline

1. **Pull request** — Run secret checks, dependency review, lints, types, tests and schema compatibility. Use read-only permissions and no live credentials for untrusted changes.
2. **Integration** — Start clean services, apply migrations, load fixtures, then upgrade a sanitised previous schema. Run concurrency and browser tests. Save reports stripped of contact data.
3. **Build** — Produce immutable web and API images. Run the worker from the same API image with a different entrypoint. Scan images and store image digests, dependency inventory and commit SHA.
4. **Staging** — Deploy those digests. Rehearse migration and rollback, smoke-test all enabled packs and confirm alarms reach the operator.
5. **Production** — Require explicit release approval, scoped deployment identity and one deployment at a time. Promote the tested digests. Use reviewed actions pinned to full commit SHAs.

Suggested commands after configuring TypeScript, Vitest, Playwright, application settings and test services. Playwright needs browser dependencies and configured test servers.

```bash
(cd api && uv sync --frozen && uv run ruff check . && uv run pytest -q)
(
  cd web && npm ci &&
  npx eslint . && npx tsc --noEmit &&
  npx vitest run && npm run build &&
  npx playwright test
)
```

## 8.3 Exercise realistic failures

| Injected condition | Release requirement |
|---|---|
| Two users claim a final seat | At most one allocation and correct waitlist |
| Payment webhook repeats or arrives late | One capture effect and review if expired |
| Worker exits after provider accepted a send | Unknown status reconciled before any resend |
| AI or Qdrant unavailable | Catalogue, lead submission and staff contact continue |
| Consent withdrawn during campaign | Unsent matching work suppressed |
| Account disabled during queued export | No file disclosed |
| Redis restarts | Pending durable work is reconstructed without duplicate effects |
| Old image runs against expanded schema | Existing journey remains usable |

Use a test-only environment for capacity tests. Start at a measured expected peak, then try twice that load for 15 minutes. Initial goals for ordinary reads are p95 below 500 ms and unexpected errors below 1%, excluding deliberate conflicts. Track queue age, connection pool use and per-tenant fairness. Tune from actual observed traffic.

## 8.4 Release ticket

- [ ] Commit, image digests, enabled capabilities, current and target schema, migration time and rollback owner recorded.
- [ ] Zero unresolved critical isolation, payment, secret or unauthorised action failures. Document lesser issues with owner and deadline.
- [ ] One passing journey per enabled pack. Confirm consent, manual handover and pause controls.
- [ ] Fresh restore evidence and previous compatible image available. Do not proceed on a failed migration rehearsal.
- [ ] Attach measured latency, test results, change summary and post-release observation window.

**Reference** — [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use).

---

[Start here](00_Start_Here.md) · [Previous guide](10_Phase_7_Retention_BI_and_Operations.md) · [Next guide](12_Phase_9_Production_Deployment.md)
