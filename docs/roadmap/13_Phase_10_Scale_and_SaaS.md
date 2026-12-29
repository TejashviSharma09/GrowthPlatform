# Phase 10 • Turn repeated delivery into SaaS

**Entry condition** — Several independent customers use the same workflow and at least two have renewed. Use that as an initial decision rule, then assess support effort, reliability and actual contribution. A new industry can start earlier using the existing request-only core.

## 10.1 Productise onboarding

1. Turn the signed pilot scope into a plan with entitlements for branches, users, connectors, usage limits and support.
2. Make provisioning idempotent. Create tenant, owner invitation, pack version, branch settings, default roles, billing record and test fixtures. Retry a partial run without duplicate resources.
3. Add an onboarding checklist with catalogue import, consent review, domain verification, test request and owner approval. Require an explicit transition from preview to live.
4. Add audited support access, self-service export, connector revocation, suspension and cancellation. Keep billing exceptions separate from operational data access.

## 10.2 Meter usage and preserve margin

Record tenant, capability, provider, operation key, quantity, unit, rate snapshot, actual cost and billing period. Deduplicate retries for client billing and retain actual provider costs separately. Compare the internal ledger with provider statements. Warn at agreed thresholds. Stop optional consumption at the cap until an owner approves an increase.

Model SaaS subscription billing separately from customer deposits processed by a merchant. Trial, active, past-due, grace, restricted and closed states need explicit transitions. Verify invoices and payment events through the same reliable inbox pattern. Keep a documented data retrieval path on closure.

## 10.3 Scale only where measurements justify it

| Signal | First intervention | Later option |
|---|---|---|
| Slow report queries | Inspect query plans, scope indexes and precompute summaries | Reporting replica or warehouse |
| Campaigns delay reminders | Separate queues, per-tenant quotas and fair scheduling | Dedicated worker pools |
| One large vector tenant dominates | Measure payload indexes, filter selectivity and memory | Separate shard or deployment |
| VPS recovery fails agreed targets | Move state to managed database and off-host storage | Multiple stateless instances behind a load balancer |
| Release coordination becomes difficult | Add module boundaries and contract tests | Extract an independently scaling service |
| Several environments drift | Record repeatable configuration and deployment manifests | Terraform and managed orchestration |

An optional AWS path is S3 for objects, RDS for PostgreSQL, ECS for containers, managed Redis and CloudWatch for alarms. Test network, egress, backup and operational costs before migration. Keep the old application read-only during cutover if needed. Define one active writer and one scheduler. Reconcile record counts and financial totals before retiring the previous environment.

## 10.4 Expansion gate

- [ ] A second client can onboard from the same pack without a fork. Measure setup time and support hours.
- [ ] Each plan has positive monthly contribution after support labour and usage. Record renewals separately from one-time setup fees.
- [ ] Restore, deletion and connector removal work across all enabled packs. A noisy tenant cannot starve another tenant's urgent tasks.
- [ ] A new industry has one real buyer, one checkable outcome, an authoritative operational source and a tested request-only fallback.
- [ ] Review every proposed agent against the existing workflow first. Add autonomy only after evaluation, approvals, cost controls and a rollback drill.

**Quarterly decision** — Keep, reprice or retire each pack based on collected recurring revenue, cancellations, implementation effort, customer results and support load. Move custom features into the core only when the behaviour generalises.

---

[Start here](00_Start_Here.md) · [Previous guide](12_Phase_9_Production_Deployment.md) · [Next guide](14_Business_Model_and_Pricing.md)
