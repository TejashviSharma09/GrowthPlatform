from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.modules.ai.evals import grounded_exact, retrieval_metrics
from app.modules.ai.foundation import Context, Draft, FakeProvider, ProviderError
from app.modules.ai.ops import ResilientProvider, SemanticCache, Tariff, Telemetry


def test_metrics_and_cache_boundaries():
    m = retrieval_metrics(["bad", "good"], {"good"}, 2)
    assert m.precision == 0.5 and m.recall == 1 and m.mrr == 0.5
    assert 0 < m.ndcg < 1
    ctx = Context(uuid4(), uuid4(), uuid4(), 1)
    cache = SemanticCache()
    draft = Draft(answer="approved fact", citations=["a"], handoff=False)
    assert grounded_exact(draft, {"a": "approved fact"})
    assert not grounded_exact(draft, {"a": "different"})
    cache.put(ctx, "model:prompt:source-rev", "test", draft, 0, safe_faq=True)
    assert cache.get(ctx, "model:prompt:source-rev", "test", 1, safe_faq=True) == draft
    assert not cache.get(
        replace(ctx, tenant_id=uuid4()), "model:prompt:source-rev", "test", 1, safe_faq=True
    )
    assert not cache.get(ctx, "model:prompt:new", "test", 1, safe_faq=True)
    assert not cache.get(ctx, "model:prompt:source-rev", "test", 60, safe_faq=True)


def test_rate_cost_trace_and_breaker():
    wrapped = ResilientProvider(FakeProvider(), per_minute=1)
    result = wrapped.generate("system", "secret question", 20)
    with pytest.raises(ProviderError):
        wrapped.generate("system", "test", 20)
    assert Tariff(Decimal(1), Decimal(2)).cost(result.usage) > 0
    exporter = InMemorySpanExporter()
    telemetry = Telemetry(exporter)
    try:
        telemetry.record(result.usage, "v1", accepted=True)
        spans = exporter.get_finished_spans()
        assert spans[0].attributes["ai.provider"] == "fake"
        assert "secret question" not in str(spans[0].attributes)
    finally:
        telemetry.close()


def test_circuit_opens():
    class Down(FakeProvider):
        def generate(self, *_):
            raise ProviderError("unavailable")

    wrapped = ResilientProvider(Down(), threshold=1)
    with pytest.raises(ProviderError):
        wrapped.generate("system", "test", 20)
    assert wrapped.open_until > 0
    with pytest.raises(ProviderError):
        wrapped.generate("system", "test", 20)


@pytest.mark.parametrize("case", range(60))
def test_synthetic_rag_benchmark(case):
    from app.modules.ai.retrieval import Index, Source, grounded

    ctx = Context(uuid4(), uuid4(), uuid4(), 1)
    foreign = replace(ctx, tenant_id=uuid4())
    index = Index()
    try:
        word = f"service{case}"
        source = Source("source", 1, "Synthetic", f"{word} takes 30 minutes")
        index.replace(ctx, source)
        index.replace(foreign, Source("source", 1, "Foreign", f"{word} takes 99 minutes"))
        scenario = case % 6
        if scenario == 0:
            assert grounded(index, ctx, word).answer == source.text
        elif scenario == 1:
            assert grounded(index, ctx, "unrelated").handoff
        elif scenario == 2:
            index.delete(ctx, source.id)
            assert grounded(index, ctx, word).handoff
        elif scenario == 3:
            index.replace(ctx, replace(source, approved=False))
            assert grounded(index, ctx, word).handoff
        elif scenario == 4:
            assert grounded(index, foreign, word).answer != source.text
        else:
            ranked = [c.id for c in index.search(ctx, word)]
            assert retrieval_metrics(ranked, {"source:1:0"}).recall == 1
    finally:
        index.close()


def test_embedding_adapter_version_and_scoped_reuse():
    import httpx

    from app.modules.ai.embeddings import OpenAIEmbedder
    from app.modules.ai.retrieval import Index, Source

    calls = []

    def mock(request):
        calls.append(request)
        return httpx.Response(200, json={"data": [{"embedding": [1.0, 0.0]}]})

    ctx = Context(uuid4(), uuid4(), uuid4(), 1)
    embedder = OpenAIEmbedder(
        "synthetic", "test", 2, enabled=True, transport=httpx.MockTransport(mock)
    )
    index = Index(embedder=embedder)
    try:
        index.replace(ctx, Source("id", 1, "Title", "salon hours"))
        assert index.search(ctx, "salon hours")
        assert len(calls) == 1
        embedder.embed(replace(ctx, tenant_id=uuid4()), "salon hours")
        assert len(calls) == 2
    finally:
        index.close()
        embedder.close()
