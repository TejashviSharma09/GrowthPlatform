# Phase 2 • Establish tenant isolation, identity and security

**Goal** — A customer, staff member, worker, search query or integration for business A cannot act on business B. Complete this phase before live data. Repeat these controls for every new module.

## 2.1 Model trust boundaries

Create tenants, branches, users, memberships, branch_grants, service_accounts, channel_connections and audit_events. Membership has tenant, user, role, status and access version. Require tenant-scoped composite references, for example `(tenant_id, branch_id)` to `branches(tenant_id, id)`. Index every scoped lookup. Reject a record whose child and parent belong to different tenants.

| Actor | Allowed scope | Explicitly restrict |
|---|---|---|
| Anonymous visitor | Published content and a rate-limited request on a verified public host | Customer search, private prices, staff data |
| Customer | Own confirmed identity and authorised request token | Arbitrary booking ID lookup |
| Staff | Assigned leads and permitted branch schedule | Bulk exports, billing, campaign approval |
| Manager | Granted branches, lead routing and approved limits | Owner credentials, unrestricted cross-branch access |
| Owner | Own tenant, role management, billing and authorised exports | Other tenants or platform administration |
| Support | Expiring, approved, logged assistance | Standing access to client records |
| Worker | Specific tenant, task and operation | General administrator privileges |

## 2.2 Authenticate and scope every request

1. Prefer a maintained identity provider or session library. Require MFA for privileged users. Use opaque server-side sessions, Secure, HttpOnly and appropriate SameSite cookies, CSRF protection for mutations, session rotation on login and revocation after access changes.
2. Derive the active tenant from an authenticated membership and verify branch grants. For public forms use a verified hostname or signed tenant-bound route. For callbacks verify provider signatures and resolve the registered business account. Treat request tenant IDs as untrusted selectors.
3. Load the tenant context before calling repositories. Authorise the operation and object. Use separate output schemas for public and staff data. Recheck access on export download and job execution.
4. Rate-limit authentication and public submissions. Use one-use expiring recovery links, generic login failures and audit privileged changes. Provide immediate staff access revocation.

## 2.3 Add database protection

Use a distinct schema owner, a migration identity and a runtime role without superuser, table ownership or BYPASSRLS. Give runtime only required table permissions. Resolve authenticated membership using a narrowly scoped identity lookup before entering tenant transactions. Example for an existing tenant-owned table with a UUID key and runtime role `growth_app`.

```sql
ALTER TABLE leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE leads FORCE ROW LEVEL SECURITY;

CREATE POLICY lead_scope ON leads FOR ALL TO growth_app
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
```

Set the validated value inside the same transaction as the queries. Use transaction-local settings to avoid leakage through pooled connections. Missing context must fail closed. Example with SQLAlchemy.

```python
with session.begin():
    session.execute(
        text("select set_config('app.tenant_id', :tenant, true)"),
        {"tenant": str(verified_membership.tenant_id)},
    )
    # Enforce the branch and action in the service before reading or writing.
    result = lead_service.list_for_branch(session, actor, branch_id)
```

These snippets show one layer. The runtime can set its own context, so continue parameterising queries and enforcing application policies. Test with the real restricted role. Audit other permissive policies. Never run ordinary requests as the migration role.

## 2.4 Extend isolation outside SQL

| Surface | Implementation | Negative test |
|---|---|---|
| Cache | Prefix environment, tenant, branch, role/visibility and resource version | Warm A then read B with identical slug |
| Workers | Store job ID and tenant, reload authority and consent | Revoke membership before execution |
| Files | Private bucket, random keys, scoped metadata and short-lived links | Try an expired link and a different tenant's asset |
| Vectors | Server-enforced tenant, visibility and active-version filters | Same question for two firms with different policies |
| Logs | Redacted IDs and outcomes, restricted access | Inspect an exception for tokens and message content |
| Webhooks | Provider identity mapping and event ledger | Valid event tied to a different merchant |
| Uploads | Enforce content type, size, signature, inspection and quarantine before use | Invalid media never becomes public |

## 2.5 Operational and privacy checklist

- [ ] Document data categories, purpose, retention, deletion owner, processors, locations, consent evidence and customer contact route. Review obligations applicable to the client before launch. Keep health, government ID and card data outside the pilot.
- [ ] Store secrets in a secret manager or scoped mounted files. Separate environments. Rotate after exposure or access changes. Test with a replacement key and revoke the old one.
- [ ] Enforce TLS, exact allowed hosts, safe redirects, restricted CORS, output encoding and a tested Content Security Policy. Use hosted checkout. Exclude private pages from shared caches.
- [ ] Record actor, action, tenant, target, time and approved reason in protected audit storage. Apply deletion to originals, derived vectors, queued tasks, exports and caches. Reapply deletions after restoring backups.
- [ ] Prepare an incident contact tree. Contain exposure, disable affected capability, preserve restricted evidence, rotate credentials, assess scope and applicable notification duties with qualified advice, then validate recovery.

**Exit evidence** — Permission matrix, migration tests, denied cross-tenant and cross-branch requests, pooled connection reuse test, deletion rehearsal and a dated incident exercise. A failed isolation check blocks release.

**References** — [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html), [OWASP tenant isolation](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html), [OWASP ASVS](https://asvs.owasp.org/).

---

[Start here](00_Start_Here.md) · [Previous guide](04_Phase_1_Stack_and_Setup.md) · [Next guide](06_Phase_3_Catalogue_CRM_and_UX.md)
