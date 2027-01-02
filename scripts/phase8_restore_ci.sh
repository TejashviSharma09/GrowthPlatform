#!/usr/bin/env bash
# CI-only synthetic restore into a fresh DB; source remains unchanged.
set -euo pipefail
[[ "${CI:-}" == true && "${1:-}" == --disposable-ci ]] || { echo 'CI disposable DB only'; exit 1; }
mkdir -p .release-evidence
db() { docker compose exec -T db "$@"; }
start=$(date +%s)
# Use a separate DB name; never restore over the source.
db createdb -U local_admin growth_phase8_restore
trap 'db dropdb -U local_admin --if-exists growth_phase8_restore' EXIT
db pg_dump -U local_admin -Fc growth | db pg_restore -U local_admin --exit-on-error --dbname=growth_phase8_restore
for name in growth growth_phase8_restore; do
  db psql -X -U local_admin -d "$name" -At -v ON_ERROR_STOP=1 -c "SELECT version_num FROM alembic_version; SELECT count(*) FROM tenants WHERE slug='phase8-migration-probe';" > ".release-evidence/$name.txt"
done
diff -u .release-evidence/growth.txt .release-evidence/growth_phase8_restore.txt
grep -qx '1' .release-evidence/growth_phase8_restore.txt
printf 'restore_seconds=%s\n' "$(( $(date +%s) - start ))" > .release-evidence/restore.txt
