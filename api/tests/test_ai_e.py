from dataclasses import replace
from uuid import uuid4

import pytest

from app.modules.ai.foundation import Context, Draft
from app.modules.ai.graph import DraftGraph


def test_graph_interrupt_resume_scope_and_stream():
    ctx = Context(uuid4(), uuid4(), uuid4(), 1)
    graph = DraftGraph(ctx, lambda _: Draft(answer="Synthetic", citations=["s"], handoff=False))
    run = uuid4()
    result = graph.start(ctx, run, "test")
    assert result["__interrupt__"]
    with pytest.raises(PermissionError):
        graph.resume(replace(ctx, branch_id=uuid4()), run, True)
    assert graph.resume(ctx, run, True)["status"] == "approved"
    with pytest.raises(ValueError):
        graph.resume(ctx, run, True)
    assert list(graph.stream(ctx, uuid4(), "test"))
