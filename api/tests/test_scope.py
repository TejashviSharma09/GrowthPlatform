from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.modules.identity.scope import Action, Scope, authorize


@pytest.mark.parametrize(
    "role,allowed",
    [
        ("staff", False),
        ("manager", False),
        ("owner", True),
        ("support", False),
    ],
)
def test_owner_only_billing(role, allowed):
    ids = [uuid4() for _ in range(4)]
    scope = Scope(*ids, role, 1)
    if allowed:
        authorize(scope, Action.BILLING, ids[0], ids[1])
    else:
        with pytest.raises(HTTPException):
            authorize(scope, Action.BILLING, ids[0], ids[1])


def test_owner_cannot_cross_tenant_or_branch():
    scope = Scope(*(uuid4() for _ in range(4)), "owner", 1)
    authorize(scope, Action.READ_BRANCH, scope.tenant_id, scope.branch_id)
    for t, b in [(uuid4(), scope.branch_id), (scope.tenant_id, uuid4())]:
        with pytest.raises(HTTPException):
            authorize(scope, Action.READ_BRANCH, t, b)
