"""Request-scoped authorization. IDs from a request are selectors, not authority."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import insert, select, text
from sqlalchemy.orm import Session

from app.modules.identity.auth import Db, current_actor
from app.modules.identity.models import audit_events, branches
from app.modules.identity.rls import bind_scope

router = APIRouter(prefix="/tenants", tags=["tenancy"])


class Action(StrEnum):
    READ_BRANCH = "read_branch"
    ROUTE_LEAD = "route_lead"
    MANAGE_MEMBERS = "manage_members"
    BILLING = "billing"


POLICY = {
    "staff": frozenset({Action.READ_BRANCH}),
    "manager": frozenset({Action.READ_BRANCH, Action.ROUTE_LEAD}),
    "owner": frozenset(Action),
}


@dataclass(frozen=True)
class Scope:
    tenant_id: UUID
    branch_id: UUID
    membership_id: UUID
    user_id: UUID
    role: str
    access_version: int


def authorize(scope: Scope, action: Action, tenant_id: UUID, branch_id: UUID) -> None:
    if (
        tenant_id != scope.tenant_id
        or branch_id != scope.branch_id
        or action not in POLICY.get(scope.role, frozenset())
    ):
        raise HTTPException(403, "Forbidden")


def resolve_scope(db: Session, request: Request, tenant_id: UUID, branch_id: UUID) -> Scope:
    actor = current_actor(db, request)
    row = db.execute(
        text("SELECT * FROM public.resolve_membership_scope(:session, :tenant, :branch)"),
        {"session": actor.token_hash, "tenant": tenant_id, "branch": branch_id},
    ).one_or_none()
    if row is None or row.user_id != actor.user_id or row.role not in POLICY:
        # Same response for unknown or forbidden tenant/branch.
        raise HTTPException(404, "Scope not found")
    return Scope(tenant_id, branch_id, row.membership_id, row.user_id, row.role, row.access_version)


@router.get("/{tenant_id}/branches/{branch_id}/context")
def branch_context(tenant_id: UUID, branch_id: UUID, request: Request, response: Response, db: Db):
    with db.begin():
        scope = resolve_scope(db, request, tenant_id, branch_id)
        authorize(scope, Action.READ_BRANCH, tenant_id, branch_id)
        bind_scope(db, scope)
        name = db.execute(
            select(branches.c.name).where(
                branches.c.tenant_id == scope.tenant_id, branches.c.id == scope.branch_id
            )
        ).scalar_one_or_none()
        if name is None:
            raise HTTPException(404, "Scope not found")
        db.execute(
            insert(audit_events).values(
                id=uuid4(),
                tenant_id=scope.tenant_id,
                membership_id=scope.membership_id,
                action="branch.context.read",
                target_type="branch",
                target_id=scope.branch_id,
                reason_code="authorized_read",
            )
        )
    response.headers["Cache-Control"] = "no-store"
    return {
        "tenant_id": scope.tenant_id,
        "branch_id": scope.branch_id,
        "membership_id": scope.membership_id,
        "role": scope.role,
        "branch_name": name,
        "access_version": scope.access_version,
    }
