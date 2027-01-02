from dataclasses import replace
from uuid import uuid4

import pytest

from app.modules.ai.foundation import Context
from app.modules.ai.tools import ToolCall, catalogue_registry, decode_call


def test_tool_schema_and_authorization():
    ctx = Context(uuid4(), uuid4(), uuid4(), 1)
    registry = catalogue_registry(ctx, {"haircut": {"price_minor": 50000}})
    call = decode_call(
        {"type": "function", "function": {"name": "get_offer", "arguments": '{"slug":"haircut"}'}}
    )
    assert registry.schemas("staff")[0]["function"]["name"] == "get_offer"
    assert registry.execute(ctx, "staff", call)["price_minor"] == 50000
    with pytest.raises(PermissionError):
        registry.execute(replace(ctx, tenant_id=uuid4()), "staff", call)
    with pytest.raises(PermissionError):
        registry.execute(ctx, "unknown", call)
    with pytest.raises(ValueError):
        registry.execute(
            ctx, "staff", ToolCall(name="get_offer", arguments={"slug": "haircut", "price": 1})
        )
