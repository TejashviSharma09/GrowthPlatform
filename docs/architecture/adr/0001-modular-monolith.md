# ADR 0001 — Modular monolith with typed industry packs

- Status: Accepted as initial roadmap direction; implementation pending
- Date: 2026-12-29
- Task: 0.1
- Decision owner: Founder

## Context

A solo founder needs to validate one measurable workflow and eventually support
six industries. Shared enquiries, quotes and follow-ups are more similar than
their capacity rules or terminology. Delivery and maintenance costs matter.
See [industry packs](../../roadmap/02_Industry_Packs.md) and
[Phase 1 plan](../../roadmap/04_Phase_1_Stack_and_Setup.md).

## Decision

Use a modular FastAPI backend as the business authority, PostgreSQL as durable
operational storage, and Next.js as the customer/staff UI. Keep modules within
one backend deployable initially. Validate industry manifests with typed schemas,
registered field/strategy names and versioned configuration. Capabilities do
not grant permissions. Keep adapter contracts narrow and use fake providers
until an integration is justified. External authoritative systems remain
authoritative for their designated inventory or payment data.

## Alternatives and consequences

- Per-industry applications: faster isolated prototypes, but duplicated fixes,
  fragmented authorization, onboarding and reporting.
- Microservices: independently scalable services but distributed transactions,
  operational overhead and service-to-service security too early.
- Generic executable workflow engine: flexible but unsafe and costly to validate;
  prefer registered, testable policies and explicit domain transitions.

The chosen design reduces deployment overhead, but requires explicit module
boundaries and discipline around shared database access. It is not a guarantee
of scale or tenant isolation. Enforce authorization per request and job, and
prove it using adversarial tests before live usage.

Revisit only with measured independent scaling, deployment or ownership needs
that outweigh the operational cost. No live AI, payment or messaging integration
is required to validate Phase 0.
