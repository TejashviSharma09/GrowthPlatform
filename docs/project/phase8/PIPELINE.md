# 8.2 — CI and candidate images

The existing Phase 1 CI is consolidated in place. It runs secret and PR
dependency review, locked installs, lint, formatting, types, unit, OpenAPI
snapshot, mobile/desktop checks, restricted PostgreSQL and schema round-trip.
Only on passing checks does the build job construct API and web images, inventory
installed dependencies, scan them and upload short-lived candidate evidence.
All workflow action refs are full SHAs. No deployment identity or live secrets.
Review dependency scan availability in repository settings; findings must be
resolved, not waived silently.

Build locally: `docker build -t growth-api:phase8 api` and
`docker build -t growth-web:phase8 web`. The API container listens on loopback
because the existing web proxy targets loopback. For an isolated rehearsal use a
shared network namespace; separate-container service discovery and external
TLS/ingress belong to Phase 9. Do not expose API publicly. The existing dispatch
is a synthetic authenticated endpoint, not a standalone production worker.
The API image can later supply a dedicated worker command without rebuilding.

Image config digests are local identities, **not** registry manifest digests.
No registry push or staging/production promotion is attempted here. Phase 9
must pin base image manifest digests, publish immutable images, capture registry
manifest digests, provision restricted environment approval/identity and deploy
exactly the tested digests with rollback. Dependency inventories and scans do
not establish production readiness. Images were not built in the patch workspace.
OpenAPI changes require review: regenerate with the same locked API environment,
diff api/contracts/openapi.json and commit only intentional compatible changes.
