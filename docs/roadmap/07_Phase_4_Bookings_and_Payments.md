# Phase 4 • Quotes, bookings, capacity and payments

**Decision first** — If staff use a diary, implement request and manual confirmation. If a connected system controls inventory, confirm only after it returns a durable reference. Use automatic local allocation only where this application owns all competing writes.

## 4.1 Version the quote

Capture service revision, quantities, unit price, taxes, travel, fees, discounts, currency, total, deposit, cancellation terms, expiry, approver and accepted version. Calculate on the server with integer minor units and defined rounding. Changing a line creates a new version and invalidates old acceptance links. Publish only approved amounts.

Example in INR with tax included in line prices. Bridal ₹15,000 + hair ₹3,000 + travel ₹2,000 = ₹20,000. A 20% deposit is ₹4,000 or 400,000 paise. The remaining ₹16,000 is due separately. A deposit is part of the invoice amount.

## 4.2 Separate lifecycle states

| Record | Normal path | Exceptions |
|---|---|---|
| Quote | draft → sent → accepted | expired, superseded, declined |
| Reservation | requested → held → confirmed → completed | expired, cancelled, no_show, needs_review |
| Payment attempt | created → pending → captured | failed, unknown, disputed |
| Refund | requested → approved → submitted → settled | failed or pending reconciliation |

Manual confirmation can go from requested to confirmed after staff verify the external record. Store actual start/end as UTC instants and preserve the venue time zone. For hotels use property-local stay dates. Detail which statuses occupy capacity. Release capacity and emit cancellation tasks exactly once.

## 4.3 Prevent double booking

- **Exclusive resource.** Use an exclusion constraint for overlapping active intervals. Include cleanup time. For multiple resources, claim all inside a transaction in consistent order.
- **Shared capacity.** Use a conditional counter update while inserting the reservation in the same transaction. Zero updated rows means waitlist or alternative. Lock all affected nights or departure legs in a stable order.
- **External availability.** Send a durable request ID, query remote status after timeout and reconcile. A local transaction cannot guarantee success at a third party.

Example on an existing resource allocation table with non-null UUID keys and timestamp columns. Install `btree_gist` through an authorised migration if available.

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;
ALTER TABLE allocations ADD CHECK (ends_at > starts_at);
ALTER TABLE allocations ADD CONSTRAINT no_active_overlap
EXCLUDE USING gist (
  tenant_id WITH =, resource_id WITH =,
  tstzrange(starts_at, ends_at, '[)') WITH &&
) WHERE (status IN ('held', 'confirmed'));
```

Expire old holds through an explicit state transition under lock. Recheck expiration during confirmation. For shared sessions require positive integer quantity and capacity constraints.

```sql
UPDATE sessions
SET reserved = reserved + :qty
WHERE tenant_id = :tenant AND id = :session
  AND :qty > 0 AND reserved + :qty <= capacity
RETURNING id, reserved;
```

## 4.4 Integrate a hosted checkout only when sold

1. Authorise the customer and revalidate quote, expiry and inventory. Create an attempt with an operation key, amount and merchant connection. Commit before calling the gateway. Keep the merchant account under the client's control.
2. Create or recover the gateway order. Save the external reference. Use the provider's documented idempotency facility where available. For ambiguous errors query status before repeating any charge.
3. Show hosted checkout. Treat browser success as pending until backend verification. Never store card numbers or CVVs.
4. Verify webhook signature on the original request bytes using the configured provider secret and supported verification method. Check account, event, payment, order, amount, currency and capture state. Persist a verified inbox record with a unique provider, connection and event ID before acknowledging receipt.
5. Process under a row lock. Protect business effects separately with a unique merchant, external payment and effect key. Ignore stale transitions. Insert one receipt, record the deposit, confirm valid capacity and enqueue a confirmation atomically.
6. If payment arrives after expiry, mark for review. Staff may reconfirm another slot with permission or approve a refund. Do not silently confirm unavailable inventory.
7. Reconcile pending attempts, partial refunds, disputes and settlement differences against provider records daily. Route mismatches to a named person. Cap cumulative refunds at the captured amount.

## 4.5 Acceptance suite

| Scenario | Expected evidence |
|---|---|
| 20 identical retries | One request and one logical financial effect |
| Two different customers compete for the last slot | One confirmation, one conflict or waitlist |
| Captured event arrives before pending event | Payment remains captured |
| Provider retries with a new event ID for same capture | No duplicate receipt |
| Amount mismatch or wrong merchant | No confirmation, case opened |
| Payment succeeds after hold expiry | Recorded funds, staff review, no oversell |
| Cancellation races with callback | Consistent state, one capacity release and auditable resolution |

**References** — [PostgreSQL ranges](https://www.postgresql.org/docs/current/rangetypes.html), [Razorpay validation](https://razorpay.com/docs/webhooks/validate-test/), [webhook best practices](https://razorpay.com/docs/webhooks/best-practices/).

---

[Start here](00_Start_Here.md) · [Previous guide](06_Phase_3_Catalogue_CRM_and_UX.md) · [Next guide](08_Phase_5_WhatsApp_and_Social.md)
