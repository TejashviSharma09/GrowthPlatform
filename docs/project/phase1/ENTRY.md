# Phase 1 entry review and execution plan

- Date: 2026-12-29
- Reviewed main: `7bb4ef19ae9c05b243b2abb6732c541067ebee7f`
- Release: synthetic local development only
- Owner: founder; industry pack selection pending field evidence

## Phase 0 review

The main branch contains the 12 prepared task deliverables (governance,
segmentation, prospect and discovery templates, competitor method, domain and
pack contracts, synthetic demo, economics, sales and pilot worksheets, exit
review). All 19 roadmap chapters remain present.

Baseline checks on that commit:

| Check | Result |
|---|---|
| Clean working tree before changes | Yes |
| Python | 3.12.16 |
| Installed demo dependencies matching requirements | Pydantic 2.13.4, FastAPI 0.141.1, Uvicorn 0.52.1, HTTPX 0.28.1 |
| Governance checker | Passed |
| Unit/API demo suite | 23 passed |
| git diff --check | Passed |

The demo suite emitted a Starlette TestClient/HTTPX deprecation warning;
track it during the separately locked application setup. The tests were run
using existing installed dependencies, not a fresh isolated installation.
Manual browser/owner acceptance, CI and production checks were not performed.
At the reviewed Phase 0 commit, no production app, PostgreSQL setup, locked
app dependencies or CI existed.

## Go/no-go

**GO for technical learning only. Commercial Phase 0 remains NOT VALIDATED.**
See [Phase 0 exit](../phase0/EXIT.md). The tracker does not contain evidence
of 50 real prospects, 20 interviews, two compared segments, three repeated
pain confirmations or paid scoped pilot. Keep all real evidence outside Git,
update counts privately and record opaque references only. Do not change
commercial statuses on the basis of repository tests.

## Phase 1 task sequence

| Task | Deliverable | Acceptance evidence |
|---|---|---|
| 1.1 Architecture and entry | ADR and scope, module map, baseline review, tracker | Consistency with Phase 0 and 2, governance tests, founder review |
| 1.2 Application bootstrap | Separate FastAPI and Next.js skeletons; exact runtime pins; uv/npm locks | Frozen installs on second checkout; lint/type checks; no live dependencies |
| 1.3 Local PostgreSQL | Compose loopback database, settings, SQLAlchemy/Psycopg, Alembic baseline | Compose health, SELECT 1, upgrade/downgrade disposable DB, no committed secrets |
| 1.4 App skeleton verification | Liveness/readiness, local UI/API connection, smoke tests | Healthy and DB-down behavior; UI request test; generic errors |
| 1.5 Optional settings policy | Explicit disabled/fake defaults, documented environment groups | No paid provider/network calls; invalid settings fail closed; no SDKs without a use case |
| 1.6 CI and developer runbook | GitHub Actions frozen installs, lint/tests/build, startup/stop/recovery | Recorded successful CI run and second checkout; branch rules manual |
| 1.7 Phase 1 exit | Evidence matrix and Phase 2 handoff | Exit checks met, founder acceptance, unresolved commercial gate explicit |

Tasks 1.1–1.5 elaborate the existing [Phase 1 roadmap](../../roadmap/04_Phase_1_Stack_and_Setup.md).
Tasks 1.6–1.7 make the roadmap's delivery and exit checks explicit.

## Task 1.1 scope and review criteria

Read the [runtime boundaries ADR](../../architecture/adr/0002-phase1-runtime-boundaries.md).
Confirm the selected stack, source-of-truth boundaries, same-origin routing
direction, local-only scope and future tenancy obligations. No dependency
installation, scaffolding, migration, live integration or business data is
included in this documentation task.

Verify with the existing Phase 0 commands in the root README. The tracker
and link checks cover the new architecture and phase entry document.
Rollback: revert the documentation/checker patch; no data or runtime changes.
Founder reviews the patch and records acceptance before Task 1.2.
