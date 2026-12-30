# Task 2.3 — verified branch context

The API resolves the opaque authenticated session, then a narrow PostgreSQL
SECURITY DEFINER function checks the active user/session, active membership,
tenant/branch relationship and explicit branch grants. The definer uses a
fixed search_path, fully qualified tables, revoked PUBLIC execution and a
single requested scope, not a global membership listing. Only the local
runtime role can execute it. No runtime direct tenant reads yet.

Owners may select any branch in their own tenant; managers and staff require
a matching grant. Scope is immutable and each request rechecks membership.
The action matrix denies unknown roles, tenant mismatch and branch mismatch.
Business endpoints (lead routing, billing, member mutation) are not implemented.
Customer/public/support/worker actors are denied until their respective
identity contracts are implemented. Access changes must bump the version and
revoke sessions; use the offline operator commands, never direct runtime SQL.

Synthetic setup from api:
`uv run python -m app.modules.identity.tenant_admin seed demo-owner`
creates a tenant, branch and owner membership for the existing local identity.
Store returned identifiers privately; request GET
/tenants/{tenant_id}/branches/{branch_id}/context with the session cookie.
Offline `tenant_admin revoke TENANT_UUID MEMBERSHIP_UUID` revokes active
membership, increments access_version and revokes all user's sessions and
recovery tokens. Repeated revocation is a no-op. No online role mutation.

Apply migration 0004_membership_context; run tests with restricted role.
No authorization on an arbitrary browser-supplied tenant header. The next
task adds transaction-local RLS scope and read grants. DB runtime is trusted
to supply validated session hashes: SQL injection prevention remains necessary.
