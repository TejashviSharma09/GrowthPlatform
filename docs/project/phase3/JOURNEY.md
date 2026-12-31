# Task 3.2 — Mobile customer journey

Visit /studio/salon or /studio/gym on the existing Next.js development server.
The SSR fixtures are explicitly synthetic; the client supports search, free
filter, saved comparison, options, duration, indicative price and accessible
intake/confirmation. No PII is stored or transmitted in preview mode. The
illustrative comparison is keyboard-operated; gym class capacity is not
invented. No animation dependency or WebGL is required. The existing health
page remains available. No cache contains contact or staff data.

Task 3.3 connects a configured local site to the authoritative API, adds the
staff queue and report, and replaces preview-only submission on configured
sites. Task 3.4 adds operational follow-up. Preview-only features do not
constitute production customer acceptance.

Verify: npm ci, npm run lint, npm run typecheck, npm run build. On a narrow
mobile viewport and throttled connection, use keyboard only, filter to empty,
reset, save/compare, select an option, submit invalid then valid synthetic
email, verify confirmation and return to catalogue. Also test reduced motion.
No database migration in this task. Roll back by reverting this task commit.
