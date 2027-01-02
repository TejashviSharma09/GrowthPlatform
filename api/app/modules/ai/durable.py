"""Transactional draft review harness; completion means local review, never sending."""

import hashlib
import json
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.modules.ai.foundation import Draft
from app.modules.ai.run_models import run


def digest(value: dict) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def scope_where(scope):
    return (run.c.tenant_id == scope.tenant_id, run.c.branch_id == scope.branch_id)


def start(db, scope, operation_key: UUID, request_hash: str, draft: Draft) -> dict:
    value = draft.model_dump(mode="json")
    db.execute(
        insert(run)
        .values(
            id=uuid4(),
            tenant_id=scope.tenant_id,
            branch_id=scope.branch_id,
            membership_id=scope.membership_id,
            access_version=scope.access_version,
            operation_key=operation_key,
            request_hash=request_hash,
            draft=value,
            digest=digest(value),
            state="pending",
            version=1,
        )
        .on_conflict_do_nothing(constraint="uq_ai_run_operation")
    )
    row = (
        db.execute(
            select(run).where(
                *scope_where(scope),
                run.c.membership_id == scope.membership_id,
                run.c.operation_key == operation_key,
            )
        )
        .mappings()
        .one()
    )
    if row["request_hash"] != request_hash or row["access_version"] != scope.access_version:
        raise HTTPException(409, "Operation conflict")
    return public(row)


def public(row):
    return {k: row[k] for k in ("id", "draft", "digest", "state", "version")}


def transition(state: str, action: str) -> str:
    allowed = {
        ("pending", "approve"): "approved",
        ("pending", "reject"): "rejected",
        ("approved", "complete"): "completed",
    }
    if (state, action) not in allowed:
        raise HTTPException(409, "Invalid state transition")
    return allowed[state, action]


def advance(db, scope, id_: UUID, action: str, version: int, expected_digest: str) -> dict:
    if scope.role not in {"owner", "manager"}:
        raise HTTPException(403, "Review permission required")
    row = (
        db.execute(select(run).where(*scope_where(scope), run.c.id == id_).with_for_update())
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Run not found")
    if row["digest"] != expected_digest or digest(row["draft"]) != expected_digest:
        raise HTTPException(409, "Draft changed")
    # Exact replay of last action: read current result without repeated mutation.
    replay = {"approve": "approved", "reject": "rejected", "complete": "completed"}
    if row["state"] == replay.get(action) and row["version"] == version + 1:
        return public(row)
    if row["version"] != version:
        raise HTTPException(409, "Version conflict")
    state = transition(row["state"], action)
    reviewer = row["reviewer"] if action == "complete" else scope.membership_id
    updated = (
        db.execute(
            update(run)
            .where(*scope_where(scope), run.c.id == id_)
            .values(state=state, version=version + 1, reviewer=reviewer)
            .returning(run)
        )
        .mappings()
        .one()
    )
    return public(updated)
