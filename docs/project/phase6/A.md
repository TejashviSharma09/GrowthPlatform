# Phase 6A — LLM foundations

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

Typed JSON output, bounded fallback, fake provider, HTTP adapters tested with MockTransport, authenticated draft route. Set AI_PROVIDER=fake for preview. Real credentials are still rejected by app settings; ChatProvider is a separate synthetic lab adapter, explicitly enabled and closed by the caller. JSON mode is not provider-native strict schema; Pydantic validates independently. Request caps are not global quotas. No live provider verification.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
