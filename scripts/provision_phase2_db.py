"""One-time setup for the disposable Compose DB; never run against a live database."""
import os
from pathlib import Path
import secrets
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    env_path = ROOT / ".env"
    if not env_path.is_file() or env_path.is_symlink():
        raise SystemExit("Create a private local .env using the Phase 1 database guide first.")
    if env_path.stat().st_mode & 0o077:
        raise SystemExit("Restrict .env permissions first: chmod 600 .env")
    original = env_path.read_text()
    if any(
        line.strip().split("=", 1)[0] in {"DATABASE_URL", "MIGRATION_DATABASE_URL"}
        for line in original.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    ):
        raise SystemExit("Explicit database URLs already present; do not overwrite credentials.")
    if any(os.getenv(name) for name in ("DATABASE_URL", "MIGRATION_DATABASE_URL", "COMPOSE_FILE")):
        raise SystemExit("Unset explicit DB URLs and COMPOSE_FILE before local provisioning.")
    migrator_password, app_password = secrets.token_hex(32), secrets.token_hex(32)
    # Only generated hexadecimal tokens are interpolated. No secrets in argv or output.
    sql = f"""
BEGIN;
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;
CREATE ROLE growth_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE growth_migrator LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
    PASSWORD '{migrator_password}';
CREATE ROLE growth_app LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
    PASSWORD '{app_password}';
GRANT growth_owner TO growth_migrator;
ALTER SCHEMA public OWNER TO growth_owner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO growth_app;
REVOKE ALL ON DATABASE growth FROM PUBLIC;
GRANT CONNECT ON DATABASE growth TO growth_migrator, growth_app;
ALTER TABLE IF EXISTS public.alembic_version OWNER TO growth_owner;
COMMIT;
"""
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "db", "psql", "-X", "-v", "ON_ERROR_STOP=1",
         "-U", "local_admin", "-d", "growth"],
        cwd=ROOT, input=sql, text=True, capture_output=True, check=False,
    )
    if result.returncode:
        error = (
            result.stderr
            .replace(migrator_password, "[REDACTED]")
            .replace(app_password, "[REDACTED]")
        )

        print(error)
        raise SystemExit("Role provisioning failed.")
    addition = (
        "\n# Phase 2 local database identities\n"
        f"DATABASE_URL=postgresql+psycopg://growth_app:{app_password}@127.0.0.1:55432/growth\n"
        f"MIGRATION_DATABASE_URL=postgresql+psycopg://growth_migrator:{migrator_password}"
        "@127.0.0.1:55432/growth\n"
    )
    try:
        with env_path.open("a", encoding="utf-8") as handle:
            handle.write(addition)
    except OSError:
        raise SystemExit("Roles created but .env update failed; recover with local admin password rotation.") from None
    print("Local roles provisioned; private database URLs appended to .env.")


if __name__ == "__main__":
    main()
