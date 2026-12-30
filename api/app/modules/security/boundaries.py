"""Pure scoped contracts for future adapters; no network access or live effects."""

import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from uuid import UUID

from app.modules.identity.scope import Action, Scope, authorize


@dataclass(frozen=True)
class Resource:
    tenant_id: UUID
    branch_id: UUID
    resource_id: UUID
    version: int

    def __post_init__(self):
        if self.version < 1:
            raise ValueError("Invalid resource version")


def _check(scope: Scope, resource: Resource) -> None:
    authorize(scope, Action.READ_BRANCH, resource.tenant_id, resource.branch_id)


def cache_key(environment: str, scope: Scope, resource: Resource) -> str:
    _check(scope, resource)
    if environment not in {"local", "test"}:
        raise ValueError("Unsupported environment")
    # Per-member and access-version isolation (not simply role).
    return ":".join(
        map(
            str,
            (
                "growth",
                environment,
                scope.tenant_id,
                scope.branch_id,
                scope.membership_id,
                scope.role,
                scope.access_version,
                resource.resource_id,
                resource.version,
            ),
        )
    )


def vector_filter(scope: Scope, resource: Resource) -> dict:
    _check(scope, resource)
    # Exact server-generated Qdrant-shaped filter; never merge user filters into it.
    return {
        "must": [
            {"key": "tenant_id", "match": {"value": str(scope.tenant_id)}},
            {"key": "branch_id", "match": {"value": str(scope.branch_id)}},
            {"key": "resource_id", "match": {"value": str(resource.resource_id)}},
            {"key": "version", "match": {"value": resource.version}},
            {"key": "visibility", "match": {"value": "authorized_branch"}},
        ]
    }


@dataclass(frozen=True)
class JobEnvelope:
    job_id: UUID
    tenant_id: UUID
    branch_id: UUID
    membership_id: UUID
    access_version: int
    action: Action

    def authorize_execution(self, current: Scope, *, consent: bool) -> None:
        # Caller MUST reload current authority from persistence at execution time.
        if (
            not consent
            or current.membership_id != self.membership_id
            or current.access_version != self.access_version
        ):
            raise PermissionError("Job authority or consent changed")
        authorize(current, self.action, self.tenant_id, self.branch_id)


def _file_message(scope: Scope, resource: Resource, expiry: int) -> bytes:
    _check(scope, resource)
    return json.dumps(
        [
            "growth-file-read-v1",
            str(scope.tenant_id),
            str(scope.branch_id),
            str(scope.membership_id),
            scope.access_version,
            str(resource.resource_id),
            resource.version,
            expiry,
        ],
        separators=(",", ":"),
    ).encode()


def sign_file_reference(key: bytes, scope: Scope, resource: Resource, expiry: int, now: int) -> str:
    if len(key) < 32 or not now < expiry <= now + 300:
        raise ValueError("Invalid signing key or lifetime")
    return hmac.new(key, _file_message(scope, resource, expiry), hashlib.sha256).hexdigest()


def verify_file_reference(
    key: bytes, scope: Scope, resource: Resource, expiry: int, now: int, signature: str
) -> bool:
    if (
        scope.tenant_id != resource.tenant_id
        or scope.branch_id != resource.branch_id
        or not re.fullmatch(r"[0-9a-f]{64}", signature)
    ):
        return False
    try:
        expected = sign_file_reference(key, scope, resource, expiry, now)
    except ValueError:
        return False
    return hmac.compare_digest(signature, expected)


class SyntheticDeletionStore:
    """In-memory deletion rehearsal only, not a production storage adapter."""

    SURFACES = ("original", "vector", "queue", "export", "cache")

    def __init__(self):
        self.records: dict[str, set[Resource]] = {name: set() for name in self.SURFACES}
        self.tombstones: set[tuple[UUID, UUID, UUID]] = set()

    @staticmethod
    def identity(resource: Resource):
        return resource.tenant_id, resource.branch_id, resource.resource_id

    def delete(self, scope: Scope, resource: Resource) -> None:
        _check(scope, resource)
        authorize(scope, Action.MANAGE_MEMBERS, resource.tenant_id, resource.branch_id)
        self.tombstones.add(self.identity(resource))
        self.reapply()

    def reapply(self) -> None:
        for name in self.SURFACES:
            self.records[name] = {
                item for item in self.records[name] if self.identity(item) not in self.tombstones
            }
