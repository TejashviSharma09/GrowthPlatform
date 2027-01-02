from uuid import uuid4

from app.modules.ai.foundation import Context
from app.modules.ai.retrieval import Index, Source, grounded, rewrite


def context():
    return Context(uuid4(), uuid4(), uuid4(), 1)


def test_retrieval_scope_and_delete():
    a, b = context(), context()
    index = Index()
    try:
        index.replace(a, Source("hours", 1, "Hours", "Salon hours are nine to five"))
        index.replace(b, Source("hours", 1, "Hours", "Salon hours are ten to six"))
        assert "nine" in grounded(index, a, "salon hours").answer
        assert "ten" in grounded(index, b, "salon hours").answer
        assert grounded(index, a, "xyzzy").handoff
        index.delete(a, "hours")
        assert grounded(index, a, "salon hours").handoff
        assert not grounded(index, b, "salon hours").handoff
        assert len(rewrite("hours and price?")) == 3
    finally:
        index.close()
