# Phase 6C — Tool calling

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

Role-filtered function schemas, provider function-call decoding, Pydantic arguments, deny-by-default registry, captured catalogue scope and bounded output. Read-only tools; no tool accepts tenant IDs or mutations. Provider-driven tool selection is exercised through synthetic call envelopes; live function-call execution remains gated.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
