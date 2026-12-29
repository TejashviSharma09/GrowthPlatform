# Task 0.12 — Phase 0 exit review

## Decision as prepared

Technical deliverables: ready to review after sequential patch application.
Commercial decision: **NOT VALIDATED**. No real prospect, customer interview,
signed pilot, actual payment or operational data is claimed by this package.
Phase 1 learning may proceed conditionally; no live customer launch.

## Evidence gates (founder completes)

| Gate | Threshold | Evidence | Status |
|---|---|---|---|
| Prospect pool | 50 distinct real prospects | Private register | Pending |
| Interviews | 20 decision-maker/operator interviews | Anonymised counts | Pending |
| Alternatives | Top two segments compared | Verified tool/access/cost records | Pending |
| Repeated pain | 3 owners independently report same issue | Opaque evidence IDs | Pending |
| Demo | Both synthetic scenarios tested | Automated checks and owner feedback | Pending integration/owner feedback |
| Pricing | Buyer and provider economics reasonable | Verified cost worksheet | Pending |
| Paid pilot | One signed scope with payment | Private evidence | Pending |
| Ownership/access/baseline | Named operator, permissions, outcomes, cap/end date | Private scope | Pending |

Proceed commercially only when the evidence is complete. If no repeated pain,
revise segment/offer; if no owner/payment, do not upgrade infrastructure merely
to persuade buyers. After 50 qualified conversations without willingness to pay,
change buyer or problem. Maintain the discovery cash cap of INR 2,000 and at
most two concurrent pilots while employed.

## Technical Phase 1 handoff

1. Bootstrap the production-design FastAPI and Next.js apps separately from
   disposable demo; pin toolchain and lock dependencies, Docker Compose locally.
2. PostgreSQL/SQLAlchemy/Alembic, settings, health, migration and test baseline.
3. Set up CI and appropriate branch protection. Keep live integrations disabled.
4. Phase 2: trusted tenant identity, membership policy, scoped data access and
   negative isolation tests; do not promote in-memory demo to production.
5. Reuse validated domain terminology and pack contracts, not its in-memory
   storage or unauthenticated API. Select actual pack after discovery.
6. Add only required assisted pilot features, release checks and operations.
   Redis/Celery, DeepSeek/OpenAI/Qdrant and payments remain opt-in later.

Read the roadmap's Phase 1 setup chapter. Record founder decision, date,
private evidence IDs and outstanding gates in the tracker. Do not change
commercial status on the basis of passing unit tests alone.

Verification: from root, install the isolated demo requirements, run
`python scripts/check_governance.py` and `python -m unittest discover -s tests -v`.
Manually inspect demo at localhost, record test results and approve the task
patches. No cloud credentials, database or production service is needed.
Learn: exit gates, risk review, release readiness, go/no-go and staged rollout.
