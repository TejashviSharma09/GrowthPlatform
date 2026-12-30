# Task 1.5 — Safe optional configuration

Settings validate at API startup. Keep only local/test APP_ENV and loopback
PUBLIC_ORIGIN. OUTBOUND_MODE and AI_PROVIDER accept disabled or fake; fake is
a reserved policy mode, not an implemented adapter. Both budgets remain zero
in Phase 1. Introducing a live provider requires a code change, approved scope,
tests, a scoped secret and explicit authorization. Merely setting a provider
key cannot activate a live integration.

Reserved Redis, Qdrant, embedding, OpenAI, DeepSeek, Meta and Razorpay keys
are rejected if nonempty; their clients are not installed. This prevents
accidental contact with live services. Do not add real keys to the local
.env or logs. Blank lines for reserved settings are safe. The application
does not connect to any provider, nor perform a DB call during startup.

Run `cd api && uv run --no-sync pytest`; test coverage includes invalid modes,
nonzero budgets, secret redaction and startup denial. Production will need
a dedicated configuration profile and actual authorization, consent, budget,
idempotency and provider tests. No live action is allowed by this patch.
