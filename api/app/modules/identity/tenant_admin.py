"""Offline local operator only: create synthetic owner tenant or revoke membership."""

import argparse
from uuid import UUID, uuid4

from sqlalchemy import delete, insert, select, update

from app.core.database import build_engine
from app.core.settings import get_settings
from app.modules.identity.auth_models import credentials, recovery_tokens, sessions
from app.modules.identity.models import branches, memberships, tenants


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    seed = sub.add_parser("seed")
    seed.add_argument("username")
    revoke = sub.add_parser("revoke")
    revoke.add_argument("tenant_id", type=UUID)
    revoke.add_argument("membership_id", type=UUID)
    args = parser.parse_args()
    engine = build_engine(get_settings(), migration=True)
    result = None
    try:
        with engine.begin() as conn:
            if args.action == "seed":
                user = conn.execute(
                    select(credentials.c.user_id).where(credentials.c.username == args.username)
                ).scalar_one_or_none()
                if user is None:
                    raise SystemExit("Create synthetic identity first")
                tenant, branch, member = uuid4(), uuid4(), uuid4()
                conn.execute(insert(tenants).values(id=tenant, slug=str(tenant), name="Synthetic"))
                conn.execute(insert(branches).values(id=branch, tenant_id=tenant, name="Synthetic"))
                conn.execute(
                    insert(memberships).values(
                        id=member,
                        user_id=user,
                        tenant_id=tenant,
                        role="owner",
                    )
                )
                result = (tenant, branch, member)
            else:
                user = conn.execute(
                    update(memberships)
                    .where(
                        memberships.c.tenant_id == args.tenant_id,
                        memberships.c.id == args.membership_id,
                        memberships.c.status == "active",
                    )
                    .values(status="revoked", access_version=memberships.c.access_version + 1)
                    .returning(memberships.c.user_id)
                ).scalar_one_or_none()
                if user is not None:
                    conn.execute(delete(sessions).where(sessions.c.user_id == user))
                    conn.execute(delete(recovery_tokens).where(recovery_tokens.c.user_id == user))
    finally:
        engine.dispose()
    if result is not None:
        print("Synthetic tenant, branch, membership:", *result)
    else:
        print("Revocation processed.")


if __name__ == "__main__":
    main()
