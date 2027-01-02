from uuid import uuid4

import pytest

from app.modules.ai.agents import Supervisor
from app.modules.ai.foundation import Context, Draft


def test_supervisor_agreement_conflict_and_unknown_worker():
    ctx = Context(uuid4(), uuid4(), uuid4(), 1)

    def first(assignment):
        return Draft(answer=str(assignment.context.branch_id), citations=["one"], handoff=False)

    supervisor = Supervisor(
        {
            "faq": first,
            "catalogue": first,
            "conflict": lambda _: Draft(answer="different", citations=["two"], handoff=False),
        }
    )
    assert not supervisor.run(ctx, "test", ["faq", "catalogue"]).handoff
    assert supervisor.run(ctx, "test", ["faq", "conflict"]).handoff
    with pytest.raises(PermissionError):
        supervisor.run(ctx, "test", ["unknown"])
