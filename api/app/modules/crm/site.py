"""Explicit operator mapping for loopback-only public demo sites."""

import re
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.settings import DemoSite, get_settings
from app.modules.identity.models import branches


@dataclass(frozen=True)
class PublicScope:
    tenant_id: UUID
    branch_id: UUID


def resolve_site(db: Session, site: str) -> tuple[PublicScope, DemoSite]:
    if not re.fullmatch(r"[a-z0-9-]{1,50}", site):
        raise HTTPException(404, "Site not found")
    config = get_settings().demo_sites.get(site)
    if config is None:
        raise HTTPException(404, "Site not found")
    scope = PublicScope(config.tenant_id, config.branch_id)
    for key, val in (
        ("app.tenant_id", str(scope.tenant_id)),
        ("app.branch_id", str(scope.branch_id)),
        ("app.membership_id", ""),
        ("app.public_demo", "yes"),
        ("app.retry_hash", ""),
    ):
        db.execute(text("SELECT set_config(:key, :value, true)"), {"key": key, "value": val})
    if (
        db.execute(
            select(branches.c.id).where(
                branches.c.tenant_id == scope.tenant_id, branches.c.id == scope.branch_id
            )
        ).scalar_one_or_none()
        is None
    ):
        raise HTTPException(404, "Site not found")
    return scope, config
