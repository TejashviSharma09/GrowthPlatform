from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import text

from app.modules.crm.routes import staff_scope
from app.modules.identity.auth import Db
from app.modules.operations.reporting import COHORT, PERIOD, owner_report
from app.modules.operations.routes import manager_scope

router = APIRouter(prefix="/v1/operations", tags=["operations views"])


@router.get("/staff")
def staff(tenant: UUID, branch: UUID, request: Request, db: Db):
    with db.begin():
        scope = staff_scope(db, request, tenant, branch)
        rows = db.execute(
            text("""
            SELECT id, status, due_at, version, assigned_membership_id FROM lead
            WHERE tenant_id=:tenant AND branch_id=:branch AND status NOT IN ('won','lost')
            AND (assigned_membership_id=:member OR assigned_membership_id IS NULL)
            ORDER BY due_at,id LIMIT 100
        """),
            {"tenant": tenant, "branch": branch, "member": scope.membership_id},
        )
        return {
            "rows": [dict(r) for r in rows.mappings()],
            "limit": 100,
            "membership_id": scope.membership_id,
        }


@router.get("/manager")
def manager(tenant: UUID, branch: UUID, request: Request, db: Db):
    with db.begin():
        manager_scope(db, request, tenant, branch)
        params = {"tenant": tenant, "branch": branch}
        counts = (
            db.execute(
                text("""
            SELECT
              (SELECT count(*) FROM lead WHERE status NOT IN ('won','lost') AND due_at<now())
                AS overdue,
              (SELECT count(*) FROM lead WHERE status NOT IN ('won','lost')
                  AND assigned_membership_id IS NULL) AS unassigned,
              (SELECT count(*) FROM reservation WHERE status='no_show') AS missed_appointments,
              (SELECT coalesce(sum(capacity-reserved),0) FROM capacity_session
                  WHERE ends_at>now()) AS remaining_shared_seats,
              (SELECT count(*) FROM channel_delivery WHERE state IN ('failed','review'))
                AS failed_or_review_sends,
              (SELECT count(*) FROM customer_feedback WHERE score<=2 AND resolved_at IS NULL)
                AS unresolved_complaints,
              (SELECT count(*) FROM retention_task WHERE status='pending') AS task_approvals
        """)
            )
            .mappings()
            .one()
        )
        tasks = (
            db.execute(
                text("""
            SELECT id,rule,due_at,status FROM retention_task
            WHERE tenant_id=:tenant AND branch_id=:branch AND status='pending'
            ORDER BY due_at,id LIMIT 100
        """),
                params,
            )
            .mappings()
            .all()
        )
        return {"counts": dict(counts), "approvals": [dict(r) for r in tasks], "limit": 100}


Source = Literal["web", "csv"]


def owner_scope(db, request, tenant, branch):
    scope = manager_scope(db, request, tenant, branch)
    if scope.role != "owner":
        raise HTTPException(403, "Owner required")
    return scope


@router.get("/owner")
def owner(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    days: Annotated[int, Query(ge=7, le=365)] = 90,
    source: Source | None = None,
):
    with db.begin():
        scope = owner_scope(db, request, tenant, branch)
        report = owner_report(db, scope, datetime.now(UTC), days, source)
        report["digest"] = (
            f"Qualified cohort: {report['qualified']}; attended: "
            f"{report['conversion']['numerator']}; net receipts (INR minor): "
            f"{report['collections']['net_minor']}. Local reconciled coverage only."
        )
        return report


@router.get("/report-details")
def details(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    start: datetime,
    end: datetime,
    source: Source | None = None,
    basis: Literal["period", "cohort"] = "period",
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    from datetime import timedelta

    if (
        start.tzinfo is None
        or end.tzinfo is None
        or not start < end
        or end - start > timedelta(days=365)
        or end > datetime.now(UTC)
    ):
        raise HTTPException(422, "Invalid report period")
    with db.begin():
        scope = owner_scope(db, request, tenant, branch)
        params = {
            "tenant": scope.tenant_id,
            "branch": scope.branch_id,
            "start": start,
            "end": end,
            "mature": end - timedelta(days=7),
            "source": source,
            "offset": offset,
        }
        sql = (
            PERIOD + "SELECT * FROM e ORDER BY occurred_at,id LIMIT 100 OFFSET :offset"
            if basis == "period"
            else COHORT
            + """
                SELECT l.id AS lead_id, l.status, l.created_at, r.source
                FROM eligible JOIN lead l ON l.id=eligible.id
                JOIN customer_request r ON r.id=l.request_id
                ORDER BY l.created_at,l.id LIMIT 100 OFFSET :offset
               """
        )
        return [dict(r) for r in db.execute(text(sql), params).mappings()]
