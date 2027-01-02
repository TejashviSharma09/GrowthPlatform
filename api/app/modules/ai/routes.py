"""Authenticated route: fake only, no customer data egress or transaction writes."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from sqlalchemy import select

from app.core.settings import get_settings
from app.modules.ai.durable import advance, digest, public, scope_where, start
from app.modules.ai.foundation import Context, Draft, StrictModel
from app.modules.ai.guardrails import guard, handoff, unsafe
from app.modules.ai.retrieval import Index, Source
from app.modules.ai.run_models import run
from app.modules.ai.tools import catalogue_registry
from app.modules.ai.workflows import run_workflow
from app.modules.catalogue.service import list_offers
from app.modules.identity.auth import Db, current_actor, require_csrf
from app.modules.identity.rls import bind_scope
from app.modules.identity.scope import Action, authorize, resolve_scope

router = APIRouter(prefix="/tenants/{tenant_id}/branches/{branch_id}/ai", tags=["ai-preview"])


class Question(StrictModel):
    question: str = Field(min_length=1, max_length=1000)
    offer_slug: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,100}$")


@router.post("/draft", response_model=Draft)
def draft(tenant_id: UUID, branch_id: UUID, data: Question, request: Request, db: Db):
    if get_settings().ai_provider != "fake":
        raise HTTPException(503, "AI preview disabled")
    with db.begin():
        scope = resolve_scope(db, request, tenant_id, branch_id)
        authorize(scope, Action.READ_BRANCH, tenant_id, branch_id)
        bind_scope(db, scope)
        offers = list_offers(db, scope, datetime.now(UTC), limit=50)
    if unsafe(data.question):
        return handoff()
    ctx = Context(scope.tenant_id, scope.branch_id, scope.membership_id, scope.access_version)
    snapshot = {o.slug: o.model_dump(mode="json") for o in offers}
    index = Index()
    try:
        for offer in offers:
            index.replace(
                ctx,
                Source(
                    str(offer.revision_id),
                    offer.version,
                    offer.name,
                    f"{offer.name}: {offer.duration_minutes} minutes",
                ),
            )
        return guard(
            run_workflow(
                ctx,
                data.question,
                index,
                catalogue_registry(ctx, snapshot),
                scope.role,
                offer_slug=data.offer_slug,
            ).draft
        )
    finally:
        index.close()


class StartRun(Question):
    operation_key: UUID = Field(strict=False)


class Review(StrictModel):
    action: Literal["approve", "reject", "complete"]
    version: int = Field(ge=1)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


@router.post("/runs")
def start_run(tenant_id: UUID, branch_id: UUID, data: StartRun, request: Request, db: Db):
    with db.begin():
        require_csrf(request, current_actor(db, request))
    # Request content is not persisted, only an idempotency fingerprint.
    result = draft(tenant_id, branch_id, data, request, db)
    with db.begin():
        scope = resolve_scope(db, request, tenant_id, branch_id)
        authorize(scope, Action.READ_BRANCH, tenant_id, branch_id)
        bind_scope(db, scope)
        return start(db, scope, data.operation_key, digest(data.model_dump(mode="json")), result)


@router.get("/runs/{run_id}")
def read_run(tenant_id: UUID, branch_id: UUID, run_id: UUID, request: Request, db: Db):
    if get_settings().ai_provider != "fake":
        raise HTTPException(503, "AI preview disabled")
    with db.begin():
        scope = resolve_scope(db, request, tenant_id, branch_id)
        authorize(scope, Action.READ_BRANCH, tenant_id, branch_id)
        bind_scope(db, scope)
        row = (
            db.execute(select(run).where(*scope_where(scope), run.c.id == run_id))
            .mappings()
            .one_or_none()
        )
        if row is None or (
            row["membership_id"] != scope.membership_id and scope.role not in {"manager", "owner"}
        ):
            raise HTTPException(404, "Run not found")
        return public(row)


@router.post("/runs/{run_id}/review")
def review_run(
    tenant_id: UUID, branch_id: UUID, run_id: UUID, data: Review, request: Request, db: Db
):
    if get_settings().ai_provider != "fake":
        raise HTTPException(503, "AI preview disabled")
    with db.begin():
        scope = resolve_scope(db, request, tenant_id, branch_id)
        require_csrf(request, current_actor(db, request))
        authorize(scope, Action.ROUTE_LEAD, tenant_id, branch_id)
        bind_scope(db, scope)
        return advance(db, scope, run_id, data.action, data.version, data.digest)
