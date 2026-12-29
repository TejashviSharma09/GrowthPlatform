# Phase 1 • Choose the stack and set up local development

**Goal** — Run one web application and one API on a laptop with no paid provider or external account. Work in a new repository. These are setup instructions and example files. Pin the resolved toolchain and test it before onboarding.

## 1.1 Record the architecture

| Layer | Choice | Responsibility and limit |
|---|---|---|
| Web | Next.js App Router, TypeScript, React, Tailwind, Motion for React | Public catalogue, lead forms, authenticated dashboard. Load Three.js / React Three Fiber only on selected product pages. |
| API | Python 3.12, FastAPI, Pydantic, SQLAlchemy 2, Psycopg 3, Alembic | One modular backend. Keep pricing, policy and permissions here. |
| Storage | PostgreSQL, private S3-compatible objects | Durable records, outbox and authorised media. Start with synthetic local files. |
| Async | Celery + Redis when scheduling is needed | Retriable jobs, short-lived cache and rate limits. Rebuild pending work from PostgreSQL. |
| AI | DeepSeek and OpenAI adapters, optional Qdrant | Controlled drafts, semantic retrieval and evaluation. Start with local fake providers. |
| Channels | WhatsApp Cloud API, Instagram, hosted Razorpay checkout | Add each through a verified adapter only when sold. |
| Delivery | Docker Compose, Nginx, GitHub Actions, VPS | First deployment. Add managed PostgreSQL, CloudWatch or OpenTelemetry collectors as justified. |
| QA | pytest, Ruff, Vitest, React Testing Library, Playwright | Domain, API, browser and delivery checks. |

Recommended modules under `api/app/` are identity, tenants, catalog, leads, bookings, payments, messaging, automation, analytics, ai and adapters. Use one Alembic history. Put pack manifests under `packs/` and deployment configuration under `infra/`. Keep a record of architecture choices under `docs/decisions/`.

## 1.2 Bootstrap a clean shell

Assume Bash, Git, OpenSSL, Docker with Compose v2, uv and a supported Node.js LTS with npm, for example Node 24. Check the linked Next.js requirements when creating the project. Run from an empty parent directory.

```bash
git init growth-platform
cd growth-platform
mkdir -p packs infra docs/decisions
printf '%s\n' '.env' '.env.*' '!.env.example' '.venv/' 'node_modules/' '.next/' '__pycache__/' '*.pem' 'backups/' > .gitignore
uv init --bare --python 3.12 --vcs none api
(
  cd api
  uv add 'fastapi[standard]' pydantic-settings 'sqlalchemy>=2,<3' 'psycopg[binary]' alembic httpx
  uv add --dev pytest ruff
  mkdir -p app tests
  touch app/__init__.py
  uv run alembic init migrations
)
npx create-next-app@latest web --ts --tailwind --eslint --app --src-dir --use-npm --yes
(cd web && npm install motion zod)
```

Use the current generator once. Commit `api/uv.lock` and `web/package-lock.json`. Record runtime versions in the repository. CI installs with `uv sync --frozen` and `npm ci`. Add Celery, Redis, provider SDKs and Qdrant clients when their phases start.

## 1.3 Local database only

Save the following as `compose.yaml` at the root. This disposable example binds to loopback and uses a local-only bootstrap user. Production has separate migration and runtime identities.

```yaml
services:
  db:
    image: postgres:17
    environment:
      POSTGRES_USER: local_admin
      POSTGRES_DB: growth
      POSTGRES_PASSWORD: ${LOCAL_DB_PASSWORD:?set LOCAL_DB_PASSWORD}
    ports: ["127.0.0.1:55432:5432"]
    volumes: ["devdb:/var/lib/postgresql/data"]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U local_admin -d growth"]
      interval: 5s
      timeout: 3s
      retries: 12
volumes:
  devdb: {}
```

```bash
umask 077
printf 'LOCAL_DB_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env
docker compose config --quiet
docker compose up -d --wait db
docker compose exec -T db psql -U local_admin -d growth -c 'SELECT 1'
```

Generate the password once. Replacing the environment file later does not change an existing database password. Document variable names in `.env.example` without values. Configure `MIGRATION_DATABASE_URL` for Alembic and `DATABASE_URL` for the restricted runtime after Phase 2 roles exist. Use `postgresql+psycopg://USER:PASSWORD@127.0.0.1:55432/growth` locally. Load settings explicitly in Alembic and FastAPI. Never commit URLs with credentials.

## 1.4 Verify the skeleton

Save as `api/app/main.py`.

```python
from fastapi import FastAPI

app = FastAPI(title="Growth API")

@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}
```

Run the first two commands in separate terminals at the project root. Run the remaining commands in a third.

```bash
(cd api && uv run fastapi dev app/main.py)
(cd web && npm run dev -- --hostname 127.0.0.1)
curl -fsS http://127.0.0.1:8000/health/live
curl -fsS -o /dev/null http://127.0.0.1:3000/
```

Add `/health/ready` with a bounded database check when the connection exists. Keep liveness independent of downstream services. Proxy `/api/*` to FastAPI on the same origin, stripping the prefix, or configure explicit local origins for development. No server credential belongs in `NEXT_PUBLIC_*`.

## 1.5 Configure optional dependencies when needed

From the API directory, add the selected packages as you implement each integration. Use `uv add 'celery[redis]'` for background processing and `uv add openai qdrant-client` for the corresponding AI adapters. Use HTTPX for a separate DeepSeek adapter if preferred. Keep dependencies locked. For the web experience, add `three @react-three/fiber` only after checking React peer compatibility.

| Setting group | Suggested configuration keys | Local behaviour |
|---|---|---|
| Runtime | APP_ENV, PUBLIC_ORIGIN, DATABASE_URL, MIGRATION_DATABASE_URL | Development, loopback and separate database roles |
| Async | REDIS_URL, OUTBOUND_MODE, MAX_DAILY_SENDS | Fake delivery and zero live sends |
| AI | AI_PROVIDER, OPENAI_API_KEY, DEEPSEEK_API_KEY, AI_DAILY_BUDGET | Fake provider and zero live usage |
| Search | QDRANT_URL, QDRANT_API_KEY, EMBEDDING_MODEL | Disabled until retrieval tests exist |
| Channels and payment | META_APP_SECRET, WHATSAPP_VERIFY_TOKEN, RAZORPAY_WEBHOOK_SECRET | Sandbox or fixture secrets only |

These are application-defined names. Store tenant-specific connection secrets in a secret store referenced by connection ID. Fail startup when a live capability lacks required credentials. Never silently substitute a production account in development.

## Exit checks

- [ ] A second checkout reproduces the build from lockfiles. The health route returns `{"status":"ok"}`.
- [ ] Document development startup, stop with `docker compose stop`, and a recovery procedure that preserves existing volumes.
- [ ] Verify Git ignores secrets and sample customer data is fabricated. Add a smoke test before introducing modules.

**References** — [uv projects](https://docs.astral.sh/uv/guides/projects/), [Next.js setup](https://nextjs.org/docs/app/getting-started/installation), [FastAPI containers](https://fastapi.tiangolo.com/deployment/docker/), [Docker port exposure](https://docs.docker.com/engine/network/port-publishing/).

---

[Start here](00_Start_Here.md) · [Previous guide](03_Phase_0_Validation.md) · [Next guide](05_Phase_2_Tenancy_and_Security.md)
