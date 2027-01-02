# Phase 6K — AI security

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

NFKC/format-character normalization, injection and obvious credential/PII heuristics, output guard and authenticated API handoff. Fixed calculator child with isolated interpreter, bounded integer inputs, CPU/address-space/file-size caps and deadline. Not an OS container or arbitrary code sandbox. Mandatory authorization, RLS and no live provider access remain the actual security boundaries; red-team suite includes evasion and scope checks. Do not expose raw media uploads or general tools.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
