# Phase 6L — Evaluations and LLMOps

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

60 synthetic retrieval cases (six patterns repeated across ten variations), precision/recall/MRR/NDCG, exact evidence and trajectory checkers, judge rubric, cache with strict version/tenant/expiry keys, estimated costs from operator tariff, in-process rate limit and circuit breaker, actual OpenTelemetry spans with local exporter. For Langfuse, configure OTLP HTTP exporter externally using approved endpoint and credentials; no external tracing by default. The cache deliberately uses exact normalized question matching, not unsafe approximate similarity; the judge rubric is not a calibrated live LLM judge. Distributed quotas, tracing, learned semantic caching, benchmark on real multilingual approved fixtures, and load evaluation remain release gates.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.

Additional integration: OpenAI embedding adapter supports scoped content-hash reuse
and Qdrant collection names keyed by model/version/dimension. Only mock transport
is tested; no credentials or remote vector store needed. An advisory judge calls
a configured Provider once and requires exact evidence independently.
