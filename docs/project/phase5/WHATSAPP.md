# 5.2 WhatsApp rehearsal

Synthetic preview only. Register a demo-wa-* account using existing offline
preview registry. Owner PUT /v1/whatsapp/preview/setup with nine boolean
checks and a demo evidence reference; GET /setup?account=demo-wa-* reports
pending checks and always reports live_enabled=false. Checklists are synthetic
evidence, not live verification. No Meta secrets, numbers or real messages.

POST /v1/whatsapp/preview/events uses the same raw-body preview HMAC and
authenticated manager scope. Body has account_id, event_id, conversation_ref,
occurred_at, message; text is transient and is never stored. Whitelisted basic
enquiries go to staff review; STOP / unsubscribe / common refusal phrases
suppress immediately; unknown language, price, payment dispute or requests for
human interaction take over. Ambiguous refusals require staff-recorded opt-out.
Repeated inbound shares the durable event ledger. Separate service and
marketing consent/template evidence is enforced by 5.1; no blanket marketing.

GET /appointments/{reservation_id}/draft uses trusted booking state and offers
manual change/contact choices; never sends. A request/hold is not confirmation.
Flow publishing and scoped signed public quote links require live authorization;
use the existing branded public form manually in the pilot. No automatic link
delivery or real Meta template approval. An actual client-owned test number,
ownership, permissions, billing, approved templates and opt-in must be verified
before launch. Check current provider terms then. Migration 0017 stores only
the synthetic setup checklist; downgrade loses it. Integration verification pending.
