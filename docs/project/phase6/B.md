# Phase 6B — Advanced RAG

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

Real local Qdrant client (in-memory), synthetic hash embeddings, scoped embedding reuse, parent-child overlapping chunks, query decomposition, dense/lexical reciprocal rank fusion and lexical reranking, language and scope filters, revision replacement and deletion. Authoritative registry rechecks each candidate. Hash embeddings are not semantic models; persistent approved-document registry, remote Qdrant, learned embeddings, alias migration and calibrated reranker are future acceptance work.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
