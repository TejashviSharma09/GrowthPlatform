# Phase 5 • WhatsApp, Instagram, content and reviews

**Goal** — Route an eligible inbound conversation to a real employee, keep a reliable record and follow up only when permitted. Start with a preview adapter. Make the first live connection in a client-owned account.

## 5.1 Build a channel adapter

Implement `verify_inbound`, `normalise_event`, `check_eligibility`, `send` and `fetch_status`. Store connection ID, account ID, provider event ID, event time, tenant, conversation reference and delivery status. Keep channel credentials separate from message content. Avoid linking people across platforms without verification.

1. Verify callback authenticity before trusting identifiers. Resolve the tenant from the registered account and store a deduplicated inbox item. Acknowledge promptly after durable receipt.
2. Apply the event once, assign staff, persist the draft and enqueue work through an outbox. A human takeover pauses automated conversation replies.
3. Check consent, purpose, current policy window, valid template, send cap, branch hours, booking state and opt-outs immediately before delivery.
4. Log a logical message key, provider reference and final state. Retry temporary failures with a bounded delay and jitter. Pause on invalid credentials or policy rejection. For ambiguous sends check status and request human review before replay.
5. Expose tenant and global pause switches. An outage creates a visible staff task with the last known state.

## 5.2 WhatsApp

Confirm business ownership, registered number, app permissions, subscribed events, webhook verification, templates, billing owner and escalation contact. Test a real opt-in on an authorised test number before production.

| Condition | Action |
|---|---|
| Customer sends an enquiry | Open or refresh the customer-service window. Answer approved questions or transfer to staff. |
| Within 24 hours of latest customer message | Use an eligible service reply. Do not interpret the enquiry as blanket marketing permission. |
| Outside that window or business initiates | Require applicable opt-in and an approved template for the intended purpose. Otherwise suppress. |
| STOP, unsubscribe or staff-recorded refusal | Immediately suppress applicable outreach and cancel queued campaigns. Handle natural-language requests too. |
| Price unknown, disputed charge or user asks for a person | Hand over with a concise summary and contact alternative. |

Use WhatsApp Flows for simple appointment choices when available. For a rich quotation, use a short-lived scoped link to the branded web form. Keep reactivation campaigns separate from appointment updates.

**Draft for review** — “Hi {{name}}, your appointment request at {{branch}} is for {{date}}. Choose Confirm, Change time or Speak to staff.” This copy does not imply template approval. Do not send confirmation wording for an unconfirmed request.

## 5.3 Instagram and Facebook

Use authorised professional accounts and confirm required permissions, account type and app review before promising delivery. For an eligible post or Reel comment, one private reply may be sent within seven days. Follow-up requires a reply and must fit the 24-hour response window. Live comments have a separate during-broadcast limit.

- Configure a keyword such as BRIDAL. Send one relevant link, record campaign and post IDs, and deduplicate repeated webhook deliveries.
- Let the user choose whether to move to WhatsApp and opt in there. Record resulting leads with the original campaign when evidence exists.
- Draft a weekly plan from approved offers. Provide caption, photo source, usage rights, call to action, landing page, language, owner approval and expiry. Schedule approved supported formats. Retain manual publishing for unsupported formats.
- Record post ID, link visits, qualified leads, completed sales and ad spend. Avoid collecting unrelated follower profiles.

## 5.4 Feedback and Google reviews

Collect private feedback through an accessible QR form. Route a low score to a manager without removing the same neutral public review option offered to other genuine customers. Never incentivise a Google review or ask only happy customers to post. Where Business Profile API access is available, fetch authorised reviews and save a proposed reply. Require a person to approve public responses and remove personal details.

## Exit checks

- [ ] Simulate an expired window, a rejected template, repeated inbound event, failed delivery, opt-out just before dispatch, human takeover and revoked connection.
- [ ] Show one end-to-end authorised test, provider receipt, cost estimate, suppression history and an operator pause/resume drill.
- [ ] Recheck platform terms before launch. If approval is pending, deliver the agreed staff queue and label messaging as manual.

**Primary references** — [WhatsApp policy](https://business.whatsapp.com/policy), [Flows](https://business.whatsapp.com/products/whatsapp-flows), [Instagram private replies](https://developers.facebook.com/docs/instagram-platform/private-replies/), [Meta Instagram API](https://www.postman.com/meta/instagram/collection/6yqw8pt/instagram-api), [Google review rules](https://support.google.com/contributionpolicy/answer/7400114), [Business Profile review management](https://developers.google.com/my-business/content/reviews-api).

---

[Start here](00_Start_Here.md) · [Previous guide](07_Phase_4_Bookings_and_Payments.md) · [Next guide](09_Phase_6_AI_and_Qdrant.md)
