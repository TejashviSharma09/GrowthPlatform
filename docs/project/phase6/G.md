# Phase 6G — Multi-agent systems

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

Supervisor delegates to named workers with scope-bound assignments, capped parallel collaboration, typed reports, deterministic conflict resolution and handoff. Nested supervisors can be composed through worker callbacks but no free-form agent network or recursive delegation is enabled. Worker implementations must remain bounded read-only.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
