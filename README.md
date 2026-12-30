# GrowthPlatform

A proposed multi-tenant business growth platform for enquiries, quotes, appointments,
follow-ups and measurable outcomes. Start with one paid, staff-assisted workflow
in Jaipur; reuse the core across salons, gyms, cafés, restaurants, hotels and travel.

**Current release:** Phase 0 synthetic demonstration; Phase 1 technical setup in progress.
Commercial validation remains pending.
No backend, frontend, database, live integrations or deployment exists yet.
Do not put real customer data into the repository or demo.

## Start here

- [Master playbook](docs/roadmap/00_Start_Here.md)
- [Phase 0 validation](docs/roadmap/03_Phase_0_Validation.md)
- [Phase 1 entry and task sequence](docs/project/phase1/ENTRY.md)
- [Phase 1 runtime boundaries](docs/architecture/adr/0002-phase1-runtime-boundaries.md)
- [Current task tracker](docs/project/PROGRESS.md)
- [Engineering standards and definition of done](docs/engineering/STANDARDS.md)
- [Contribution workflow](CONTRIBUTING.md)
- [Architecture decision](docs/architecture/adr/0001-modular-monolith.md)
- [Risk and assumption register](docs/project/RISKS.md)
- [Business evidence rules](docs/business/README.md)

## Local verification (Phase 0)

Prerequisites: Git and Python 3.12 (the checks use only the standard library).
From the repository root:

```sh
python3 scripts/check_governance.py
python3 -m unittest discover -s tests -v
git diff --check
```

These checks validate documentation and tracker structure, not application security.
Application setup, dependencies and CI will be introduced in Phase 1.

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
