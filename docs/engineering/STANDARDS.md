# Engineering standards

These are future implementation gates, not assertions of current capability.

| Area | Required for applicable tasks |
|---|---|
| Design | Cohesive modules, explicit service boundaries, typed contracts; abstractions justified by actual variation |
| Tenancy | Trusted tenant/branch context, least privilege, server-side checks, negative cross-tenant tests |
| Persistence | Alembic migrations, constraints, indexes driven by queries, explicit transaction boundaries |
| Integrity | Concurrent mutation tests, unique constraints, idempotency key scope and replay/conflict behavior |
| External calls | Timeouts, bounded retries with backoff, authenticated webhooks, deduplication, outbox/manual recovery as appropriate |
| Privacy | Minimal collected data, purpose and retention, scoped access, redaction, export/deletion; no real records in fixtures |
| API | Typed request/response contracts, safe errors, pagination, compatibility decisions |
| Frontend | Accessible labels and keyboard flow, responsive layout, pending/error/empty states, no client-only authorization |
| AI | Fake provider first, structured outputs, evaluation sets, cost caps, prompt-injection tests, approval for consequential actions |
| Observability | Correlation IDs, sanitized structured logs, health/readiness checks, metrics and actionable alerts when applicable |
| Performance | Measure realistic workloads, prevent N+1 and unbounded queries, set budgets before optimization |
| Release | Locked dependencies, repeatable setup, automated tests, secret-free builds, rollback and restore exercise before live release |

Security controls and tests must arrive with the feature they protect, even when
the roadmap schedules a later comprehensive hardening phase.

## Definition of done

- Acceptance criteria traced to a user or business need, implementation or evidence.
- Code or docs reviewed; dependencies and alternatives documented when significant.
- Appropriate positive, negative and failure-path tests pass, or an explicit
  blocker is recorded; no claim of completion without evidence.
- Setup and verification instructions reproducible; rollback/data impact understood.
- Scope, known limitations and remaining risks recorded; no unauthorized live actions.
- Progress updated, evidence referenced, next task identified.

For documentation-only changes the governance checks suffice. For application
changes, add unit, integration and relevant browser/contract checks. For live
release, separately confirm the signed scope, access, security, deployment and
staff fallback gates; a passing unit suite is not a release authorization.
