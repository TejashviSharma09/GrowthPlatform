# Phase 6F — Memory and context engineering

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

Short-term, semantic and episodic records, scope/access-version isolation, expiry, explicit forgetting, relevance retrieval, capped memory and extractive compression. Character budget is a conservative context proxy, not exact model tokenization. Persistent long-term customer memory and retention consent remain blocked; this is a synthetic in-memory lab.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
