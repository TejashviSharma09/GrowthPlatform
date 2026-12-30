# Task 1.2 — Local application bootstrap

This is a manual, minimal scaffold based on the Phase 1 ADR; the disposable
Phase 0 demo is untouched. Python 3.12.16, uv 0.13.15, Node 24.24.0 and npm
11.21.3 are the tested toolchain targets. Install these versions before use.
The API and UI have independent locks and run on loopback.

From the repository root:

```bash
(cd api && uv sync --frozen && uv run --no-sync pytest && uv run --no-sync ruff check . && uv run --no-sync ruff format --check .)
(cd web && npm ci && npm run lint && npm run typecheck && npm run build)
```

In separate terminals:

```bash
(cd api && uv run --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000)
(cd web && npm run dev)
```

Open http://127.0.0.1:3000/ and check the API with
`curl -fsS http://127.0.0.1:8000/health/live`.
The API health contract is `{"status":"ok"}`. No business endpoints or
authorization are implemented. The UI does not yet connect to the API.

FastAPI is separate from the browser; TypeScript strict mode and ESLint
protect the web scaffold. Tailwind uses local CSS, no external font or image
requests. Development dependencies are resolved by the committed locks; use
`uv add` or `npm install --save-exact` deliberately for changes and commit the
resulting locks. Never use dependency upgrade commands during frozen CI.

Stop either server with Ctrl+C. To roll back, revert this task's commit; no
database or user data exists. No provider SDK or credential is needed.

Version note: TypeScript 5.9 and ESLint 9 are deliberately locked for the
Next.js ESLint plugin peer ranges; ESLint 9 is deprecated upstream. Upgrade
when the full lint plugin set supports a maintained major. Do not force
installation past peer conflicts.
