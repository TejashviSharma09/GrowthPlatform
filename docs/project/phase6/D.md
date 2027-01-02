# Phase 6D — Multi-step workflows

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

Conditional retrieval, bounded corrective RAG, parallel independent read branches, step records (actions and observations), evaluator and staff fallback. The draft endpoint reads approved catalogue SQL projection in a scoped transaction, then uses local RAG and typed price lookup outside it. No live chain-of-thought, no external calls, no uncertain transaction facts. More advanced learned planning/reasoning needs provider evaluation.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
