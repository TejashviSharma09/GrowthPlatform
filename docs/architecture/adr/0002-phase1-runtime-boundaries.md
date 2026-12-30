# ADR 0002 — Phase 1 runtime and module boundaries

- Status: Implementation direction; founder acceptance pending
- Date: 2026-12-29
- Task: 1.1
- Extends [ADR 0001](0001-modular-monolith.md)
- Release: local synthetic learning, not a pilot deployment

## Decision

Keep the existing repository and its Phase 0 demo intact. Build a separate
production-design application with two deployables in this monorepo. The
following is the target layout; future module and integration directories
will be created only when needed:

```text
api/                      Python 3.12, uv project + uv.lock
  app/
    main.py               composition root; health endpoints
    core/                 settings, errors, DB/session infrastructure
    modules/              business contexts, added when required
    adapters/             provider implementations, added when required
  migrations/             one Alembic history
  tests/
web/                      Node 24 LTS, npm + package-lock.json
  src/app/                Next.js App Router pages and layouts
  src/lib/                typed API client and UI-only helpers
packs/                    versioned, validated industry manifests (later)
infra/                    deployment configuration (later)
compose.yaml              local PostgreSQL only initially
phase0/                   disposable demonstration, retained separately
```

Use the actual resolved toolchain and checked-in locks in Task 1.2; do not
guess package versions or copy the demo dependencies into the new app.
Python 3.12 and Node 24 are the selected major/minor baselines, not exact
patch pins. Record exact supported versions at bootstrap.

| Layer | Technology | Responsibility / boundary |
|---|---|---|
| Web | Next.js App Router, TypeScript, React, Tailwind | UI and rendering; no authoritative permissions or pricing |
| API | FastAPI, Pydantic, SQLAlchemy 2, Psycopg 3 | Validate and authorize; own use cases and DB transactions |
| Storage | PostgreSQL 17, Alembic | Relational integrity, one migration history; private objects later |
| Local infrastructure | Compose v2, loopback host ports | Reproducible PostgreSQL; no cloud or public exposure |
| QA | pytest, Ruff, TypeScript, ESLint; Vitest and Playwright as UI grows | Repeatable checks and negative tests |
| Deferred | Redis/Celery, OpenAI/DeepSeek, Qdrant, Motion, Three.js, social/payment SDKs | Introduce only when an accepted task requires each capability |

## Data and dependency flow

```mermaid
flowchart LR
  Browser --> Web[Next.js UI]
  Web --> API[FastAPI transport]
  API --> UseCase[Application use case]
  UseCase --> Policy[Domain and authorization policy]
  UseCase --> DBPort[Persistence boundary]
  DBPort --> DB[(PostgreSQL)]
  UseCase -. later .-> Outbox[(Durable outbox)]
  Outbox -. later .-> Worker[Scoped worker]
  Worker -. later .-> Provider[External adapter]
```

Browser traffic will use same-origin /api/* forwarding to FastAPI where
possible; Next.js server rendering may use the configured internal API
origin. Strip /api only at the proxy, never let untrusted clients choose the
upstream. Keep secrets server-side. Do not expose business endpoints yet.
For Phase 1 the only API routes needed are liveness and readiness; the
database readiness query has a bounded timeout and returns a generic failure.
Liveness remains independent of DB state.

Transport schemas are distinct from ORM objects. Use cases coordinate policy
and transactions; persistence handles parameterized queries; adapters translate
external contracts. Route handlers and UI must not duplicate business rules.
Do not create empty modules or generic repositories until a use case warrants
them. Avoid circular imports: shared infrastructure must not import features.

## Context ownership

| Context | Owns | Future boundary |
|---|---|---|
| Identity / tenants | Users, memberships, branches, grants | Phase 2; trusted actor and tenant context |
| Catalogue | Pack-aware published products/services | Phase 3; public vs staff projection |
| Leads | Intake, assignment, follow-up, outcome | Phase 3; scoped transitions and audit |
| Bookings | Resource availability and reservation | Phase 4; atomic capacity, expiry, conflicts |
| Payments | Attempts, provider references, event ledger | Phase 4; webhook verification and reconciliation |
| Messaging / automation | Consent, deliveries, jobs, approvals | Phase 5; idempotent external effects |
| AI | Drafts, retrieval, evaluation, budget | Phase 6; advisory only, scoped filters |
| Analytics | Verified outcome and cost measures | Phase 7; source attribution and private reporting |

Each future tenant-owned entity must be linked to tenant and, when meaningful,
branch via database constraints; tenant identity is derived from authorized
membership or verified public context, not a submitted tenant ID. Phase 2
establishes restricted runtime credentials, RLS, transaction-local scope and
negative isolation tests before any real data. Migrations use a separate
identity. Local bootstrap credentials are disposable only.

## Phase 0 reuse

Retain terminology and transition/pack-contract tests as design inputs.
Do not import phase0.demo, its in-memory repository, public unauthenticated
actions, or synthetic outcome semantics into the production application.
Real industry pack and first workflow remain undecided until discovery supports
them. Pack configuration must be strictly validated, versioned and never grant
permissions.

## Alternatives and risks

- One Next.js full-stack application: simpler deployment but would duplicate or
  replace the selected Python backend and future AI workflow.
- Microservices: unnecessary coordination and operations for a solo founder.
- Starting with every integration: imposes recurring cost, lockfile churn and
  failure modes before any validated need.

Two deployables require a clear API contract and coordinated CI. The single
backend reduces operational burden but needs intentional context boundaries.
Revisit if independent scaling or ownership is measured. No deployment, live
credentials, tenant model, ORM tables or integrations are authorized by this ADR.
