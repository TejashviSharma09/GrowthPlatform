from dataclasses import replace
from uuid import uuid4

from app.modules.ai.foundation import Context
from app.modules.ai.memory import MemoryStore, compress


def test_scope_expiry_forgetting_and_context_budget():
    ctx = Context(uuid4(), uuid4(), uuid4(), 1)
    memory = MemoryStore()
    key = memory.remember(ctx, "semantic", "salon hours", now=0, ttl=10)
    assert memory.retrieve(ctx, "hours", now=1) == "salon hours"
    assert not memory.retrieve(replace(ctx, access_version=2), "hours", now=1)
    assert not memory.retrieve(ctx, "hours", now=1, max_chars=3)
    memory.forget(ctx, key)
    assert not memory.retrieve(ctx, "hours", now=1)
    memory.remember(ctx, "episodic", "salon", now=1, ttl=2)
    assert not memory.retrieve(ctx, "salon", now=3)
    assert compress("one\none\ntwo", 8) == "one\ntwo"
