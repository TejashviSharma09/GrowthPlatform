# Phase 6H — Durable agent execution

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

PostgreSQL migration 0020_ai_preview_run, branch RLS, unique operation key, immutable draft digest, row-locked versioned approval/reject/complete, replay and current role checks. GET /runs/{id} resumes review after process restart. Complete records local acknowledgement only, never a provider effect; no automatic worker or durable LangGraph checkpointer. Run alembic upgrade head and alembic check, RUN_DB_TESTS=1 pytest with provisioned DB. Downgrade 0019_feedback_preview only after export/backup: deletes draft records. Crash before transaction commit rolls back; repeat same operation key and payload.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
