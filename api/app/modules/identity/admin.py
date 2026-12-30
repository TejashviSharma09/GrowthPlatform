"""Offline operator CLI, local synthetic data only. Never expose as HTTP."""

import argparse
import getpass
import re
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import delete, insert, select, update

from app.core.database import build_engine
from app.core.settings import get_settings
from app.modules.identity.auth import utcnow
from app.modules.identity.auth_models import credentials, recovery_tokens, sessions
from app.modules.identity.crypto import digest, hash_password, new_token, new_totp_secret
from app.modules.identity.models import users


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["create", "recovery", "revoke", "disable", "purge"])
    parser.add_argument("username", nargs="?")
    args = parser.parse_args()
    if args.action != "purge" and not re.fullmatch(r"[a-z0-9_.-]{3,80}", args.username or ""):
        parser.error("Supply a synthetic username of 3–80 lowercase characters")
    engine = build_engine(get_settings(), migration=True)
    secret = None
    try:
        with engine.begin() as conn:
            if args.action == "purge":
                conn.execute(delete(sessions).where(sessions.c.expires_at <= utcnow()))
                conn.execute(
                    delete(recovery_tokens).where(recovery_tokens.c.expires_at <= utcnow())
                )
                return
            if args.action == "create":
                password = getpass.getpass("Synthetic account password: ")
                if password != getpass.getpass("Confirm: "):
                    raise SystemExit("Passwords differ")
                password_hash = hash_password(password)
                user_id, secret = uuid4(), new_totp_secret()
                conn.execute(insert(users).values(id=user_id))
                conn.execute(
                    insert(credentials).values(
                        user_id=user_id,
                        username=args.username,
                        password_hash=password_hash,
                        totp_secret=secret,
                    )
                )
            else:
                user_id = conn.execute(
                    select(credentials.c.user_id)
                    .where(credentials.c.username == args.username)
                    .with_for_update()
                ).scalar_one_or_none()
                if user_id is None:
                    raise SystemExit("Unknown synthetic account")
                conn.execute(delete(sessions).where(sessions.c.user_id == user_id))
                conn.execute(delete(recovery_tokens).where(recovery_tokens.c.user_id == user_id))
                if args.action == "disable":
                    conn.execute(
                        update(users).where(users.c.id == user_id).values(status="disabled")
                    )
                if args.action == "recovery":
                    secret = new_token()
                    conn.execute(
                        insert(recovery_tokens).values(
                            token_hash=digest(secret),
                            user_id=user_id,
                            expires_at=utcnow() + timedelta(minutes=15),
                        )
                    )
    finally:
        engine.dispose()
    if secret is not None:
        print("Private one-time display; do not log or commit:")
        print(secret)
    print("Operation completed.")


if __name__ == "__main__":
    main()
