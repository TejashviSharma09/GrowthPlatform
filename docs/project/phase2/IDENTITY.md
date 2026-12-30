# Task 2.2 — local identity and sessions

Synthetic local/test only. No live IdP or real staff accounts authorized. This
adapter uses standard-library scrypt, TOTP (all users, including privileged),
opaque random session tokens hashed in PostgreSQL, 8h maximum lifetime,
Secure/HttpOnly/SameSite=Strict host-only cookie, exact Origin on mutations
and session-bound CSRF token for authenticated mutations. Login rotates the
previous token. Rate limit is DB-backed (60 global/minute and 5/account/minute);
the global cap is deliberately conservative for a local demo. Recovery is an
offline operator-issued 15-minute single-use token, not an email service.
Reset revokes sessions but cannot bypass TOTP. Disabled accounts cannot log in.

From api after migration: `uv run python -m app.modules.identity.admin create demo-owner`
prompts for password and prints a synthetic TOTP secret once. Add it manually
to an authenticator (SHA1, 6 digits, 30s); keep it private. Use
`recovery demo-owner`, `revoke demo-owner`, `disable demo-owner` or `purge` as
operator commands. The CLI uses the local migration identity, never in an API.
Passwords and tokens are not command-line arguments. No real personal data.
TOTP seeds are stored in the local disposable DB, not production encrypted
storage. Review a maintained IdP, recovery and MFA enrollment lifecycle,
credential encryption, rate-limit capacity and security review before live use.

API: POST /auth/login with username, password, code and exact configured
Origin; returns user_id and csrf_token. Keep CSRF in memory, send as
X-CSRF-Token on POST /auth/logout; GET /auth/me checks current session.
POST /auth/recover accepts token/password and Origin. Secure cookies require
HTTPS in production; local test client uses https://testserver. Browser
integration and same-origin proxy are later work; no permissive CORS.

Apply migration `0003_local_identity`, run Ruff and pytest, and run real
PostgreSQL tests. Downgrade destroys identity/session records: disposable
empty test database only. No password/credential data in logs.
