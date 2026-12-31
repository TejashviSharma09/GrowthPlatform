"""Authenticated local preview. Never infer public tenant from unverified headers."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request

from app.modules.catalogue.service import OfferView, list_offers
from app.modules.identity.auth import Db
from app.modules.identity.rls import bind_scope
from app.modules.identity.scope import Action, authorize, resolve_scope

router = APIRouter(prefix="/tenants/{tenant_id}/branches/{branch_id}/catalogue", tags=["catalogue"])


@router.get("", response_model=list[OfferView])
def catalogue(
    tenant_id: UUID,
    branch_id: UUID,
    request: Request,
    db: Db,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    with db.begin():
        scope = resolve_scope(db, request, tenant_id, branch_id)
        authorize(scope, Action.READ_BRANCH, tenant_id, branch_id)
        bind_scope(db, scope)
        return list_offers(db, scope, datetime.now(UTC), offset=offset, limit=limit)


@router.get("/{slug}", response_model=OfferView)
def catalogue_detail(tenant_id: UUID, branch_id: UUID, slug: str, request: Request, db: Db):
    with db.begin():
        scope = resolve_scope(db, request, tenant_id, branch_id)
        authorize(scope, Action.READ_BRANCH, tenant_id, branch_id)
        bind_scope(db, scope)
        found = list_offers(db, scope, datetime.now(UTC), slug=slug)
        if not found:
            raise HTTPException(404, "Offer not found")
        if found[0].status == "unavailable":
            raise HTTPException(410, "Offer no longer available; contact the branch")
        return found[0]
