from uuid import uuid4

from app.modules.ai.foundation import Context
from app.modules.ai.retrieval import Index, Source
from app.modules.ai.tools import catalogue_registry
from app.modules.ai.workflows import run_workflow


def test_adaptive_workflow_and_authoritative_tool():
    ctx = Context(uuid4(), uuid4(), uuid4(), 1)
    index = Index()
    try:
        index.replace(ctx, Source("source", 1, "Haircut", "Haircut takes 30 minutes"))
        tools = catalogue_registry(
            ctx, {"haircut": {"status": "available", "price_label": "INR 500.00"}}
        )
        result = run_workflow(ctx, "haircut price", index, tools, "staff", offer_slug="haircut")
        assert result.draft.answer == "INR 500.00"
        assert result.steps[-1].action == "tool"
        assert run_workflow(ctx, "unknown", index, tools, "staff").draft.handoff
    finally:
        index.close()
