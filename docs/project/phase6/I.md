# Phase 6I — MCP and A2A

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

Actual MCP SDK server with tools/resources/prompts and in-memory client round trip. Identity is bound by host, not tool args. Local A2A-style agent card, discovery, message/send JSON-RPC request and response correlation via MockTransport. This is a limited protocol lab, not a complete A2A SDK implementation or authenticated network deployment. No cross-tenant or external agent forwarding.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
