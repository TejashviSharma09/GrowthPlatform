# Repository instructions for contributors and coding agents

## Before editing

- Read this file, the current [tracker](docs/project/PROGRESS.md), the relevant
  roadmap chapter and [engineering standards](docs/engineering/STANDARDS.md).
- Inspect the actual branch, latest commit, working tree and existing tests.
  Preserve unrelated changes. Stop and ask if a decision or access is missing.
- Confirm task ID, release (demo, assisted pilot, automated pilot or repeatable
  service), industry pack, acceptance criteria and explicit exclusions.
- The roadmap guides scope. Do not mark future features implemented just because
  they are described. Do not invent an interview, payment, performance result or test run.

## Implementation rules

- Prefer small, cohesive modules; FastAPI is the future business authority.
  No client-specific forks, arbitrary executable pack rules or duplicate domain logic.
- Derive tenant and branch context from trusted identity and authorized membership.
  Scope queries, caches, jobs, files and future vector searches. Deny by default.
- Validate inputs server-side. Keep secrets, personal data, tokens and provider
  payloads out of source, tests, logs, prompts and patches. Use synthetic fixtures.
- For durable mutations, define transaction boundaries, integrity constraints,
  concurrency preconditions and idempotency semantics. Do not hold DB transactions
  open during remote calls. Keep approved external side effects retriable and observable.
- External integrations must be disabled by default in demo, use explicit consent
  and authorization for live actions, have bounded retries/timeouts and manual fallback.
- Prefer deterministic behavior before AI; provider adapters must support fakes.
  Never permit model outputs to bypass business policy or human approval.
- Avoid infrastructure and dependencies that do not serve the current acceptance criteria.

## Delivery

- Add or update tests, explain important design decisions, and record migrations,
  setup, verification, limitations, recovery and rollback where applicable.
- Run relevant checks on the actual changed files. State what could not run.
- Update the [tracker](docs/project/PROGRESS.md) using its status definitions.
  Keep real business evidence outside Git; reference opaque identifiers only.
- Make small reviewable patches. Do not push, merge, deploy, change GitHub settings
  or send external communications unless explicitly authorized.
