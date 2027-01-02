# Phase 6J — Multimodal AI

Release: synthetic assisted-preview; salon/gym fixtures; no customer data or autonomous sends.

Local pypdf text extraction and PNG validation/re-encoding, fixed Tesseract OCR command with timeout (install tesseract-ocr locally), explicit image description, WAV transcription and TTS adapters tested with mock transport. Media consent and size caps are required. No live customer uploads, voice agent loop, arbitrary document sandbox or provider verification; those need isolated workers and privacy acceptance before exposure.

Validation: from api run `uv sync --frozen`, `uv run ruff check .`, `uv run pytest -q`. Run governance from root.
Rollback: revert this patch and all later dependent patches in reverse order; preserve private evidence.
