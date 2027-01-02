# Phase 6E — LangGraph orchestration

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

Actual LangGraph StateGraph, typed state, worker subgraph, conditional routing, stream updates, interrupt and explicit resume. Scoped in-memory checkpoints are for lab use; durable domain execution arrives in H. Graph approval is review-only and cannot send, charge or publish. No distributed graph checkpointer yet.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
