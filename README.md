# GrowthPlatform

A proposed multi-tenant business growth platform for enquiries, quotes, appointments,
follow-ups and measurable outcomes. Start with one paid, staff-assisted workflow
in Jaipur; reuse the core across salons, gyms, cafés, restaurants, hotels and travel.

**Current release:** Phase 2 local identity/security foundation, ready for technical review.
Commercial validation and live database/CI acceptance remain pending.
Separate API and web apps, local-only DB configuration, and CI workflow exist;
Local synthetic authentication, verified scopes, forced RLS and scoped audit are prepared; no business workflows, live integrations or deployment yet.
Do not put real customer data into the repository or demo.

## Start here

- [Master playbook](docs/roadmap/00_Start_Here.md)
- [Phase 0 validation](docs/roadmap/03_Phase_0_Validation.md)
- [Phase 1 entry and task sequence](docs/project/phase1/ENTRY.md)
- [Phase 1 runtime boundaries](docs/architecture/adr/0002-phase1-runtime-boundaries.md)
- [Phase 1 bootstrap](docs/project/phase1/BOOTSTRAP.md)
- [Phase 1 local database](docs/project/phase1/DATABASE.md)
- [Phase 1 health checks](docs/project/phase1/HEALTH.md)
- [Phase 1 settings policy](docs/project/phase1/SETTINGS.md)
- [Phase 1 development runbook](docs/project/phase1/RUNBOOK.md)
- [Phase 1 exit and Phase 2 handoff](docs/project/phase1/EXIT.md)
- [Phase 2 entry and task sequence](docs/project/phase2/ENTRY.md)
- [Task 2.1 DB provisioning and trust boundaries](docs/project/phase2/TRUST_BOUNDARIES.md)
- [Phase 2 exit and verification](docs/project/phase2/EXIT.md)
- [Current task tracker](docs/project/PROGRESS.md)
- [Engineering standards and definition of done](docs/engineering/STANDARDS.md)
- [Contribution workflow](CONTRIBUTING.md)
- [Architecture decision](docs/architecture/adr/0001-modular-monolith.md)
- [Risk and assumption register](docs/project/RISKS.md)
- [Business evidence rules](docs/business/README.md)

## Local verification (Phase 0)

Prerequisites: Git, Python 3.12, and isolated Phase 0 demo dependencies from
phase0/requirements.txt (only the governance checker is standard-library-only).
From the repository root:

```sh
python3 scripts/check_governance.py
python3 -m unittest discover -s tests -v
git diff --check
```

These checks validate documentation and the disposable demo, not application security.
For Phase 1 app setup, frozen installs, migrations and tests, use the
[development runbook](docs/project/phase1/RUNBOOK.md).

## Scope and architecture

FastAPI will own business rules and authorization; Next.js will own the public
and staff interfaces; PostgreSQL will own durable operational records. Industry
packs provide typed configuration, not executable extensions or permissions.
Integration adapters, asynchronous jobs, retrieval and production infrastructure
will be introduced when needed. The roadmap is a catalogue, not a delivery promise.

All pilot evidence, agreements, contact details and credentials stay in an
access-controlled store outside Git. See [business evidence rules](docs/business/README.md).

## Phase 0 working kit

- [Fieldwork and commercial templates](docs/business/phase0/README.md)
- [Domain and workflow model](docs/architecture/06-phase0-domain.md)
- [Typed industry packs](docs/architecture/07-phase0-packs.md)
- [Synthetic demo and installation](phase0/README.md)
- [Phase 0 exit gates and handoff](docs/project/phase0/EXIT.md)

After Task 0.7, install the isolated demo dependencies before running the full
test suite. Read the demo README for setup; never deploy it to a public server.
