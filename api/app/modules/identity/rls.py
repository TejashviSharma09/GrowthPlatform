"""Set verified scope only inside a transaction, never on a pooled session globally."""

from typing import TYPE_CHECKING

from sqlalchemy import text
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from app.modules.identity.scope import Scope


def bind_scope(db: Session, scope: "Scope") -> None:
    if not db.in_transaction():
        raise RuntimeError("Scope requires an explicit transaction")
    for key, value in (
        ("app.tenant_id", scope.tenant_id),
        ("app.branch_id", scope.branch_id),
        ("app.membership_id", scope.membership_id),
        ("app.user_id", scope.user_id),
        ("app.access_version", scope.access_version),
    ):
        db.execute(
            text("SELECT set_config(:key, :value, true)"),
            {
                "key": key,
                "value": str(value),
            },
        )
