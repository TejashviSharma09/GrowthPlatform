# Phase 3 • Build the catalogue, customer experience and CRM

**Finish line** — A visitor completes a branded form on a phone. An authorised employee sees one actionable lead with source, due time and next step. The owner can see unresolved requests. Start with a salon and prove reuse using a gym.

## 3.1 Publish a configurable catalogue

Create `offer`, `offer_revision`, `variant`, `modifier`, `media_asset`, `form_revision` and `branch_offer`. Give each record a tenant key. Store price in integer minor units, currency, tax treatment, duration, branch, active dates, availability mode and published version. Preserve historical versions used by quotes.

Seed a fictitious haircut at ₹450, beard service at ₹250 and trial class at ₹0. Disable an offer and verify an old link explains the change. An enquiry-only service can show “request an estimate” without treating the price as zero.

## 3.2 Build a mobile journey

| Screen | Main action | Edge state |
|---|---|---|
| Branded landing | Pick location and offer | Closed branch shows next contact time |
| Catalogue | Search, filter, compare, save | No results offers help and resets filters |
| Configurator | Show choices, estimated duration and server total | Unavailable modifier prompts a new selection |
| Intake | Contact, preferred date, service request and separate optional marketing choice | Invalid field retains previous work |
| Confirmation | Show reference, expected response and contact route | Timeout offers a safe status check or retry with same key |
| Staff queue | Assign, contact, snooze with reason, complete or mark lost | Two staff updates return a conflict and refresh |
| Owner view | Open overdue leads and completed results | Missing outcome is shown as unknown |

Use Next.js server rendering for public catalogue pages. Cache only published public records with tenant, branch, locale and revision in the key. Use client components for Motion, filters, drawers and live calculators. Keep personal or authenticated responses private.

**Visual rule** — Use SVG for a coffee glass, a two-panel slider for salon transformations, a price timeline for trips and a seat counter for gyms. Load an optional 3D model on explicit interaction with a static fallback. Keep the request button usable without WebGL. Honour reduced motion, keyboard navigation, labelled inputs, text alternatives and screen reader error summaries. Test a narrow Android viewport on a throttled connection.

## 3.3 Implement the first API contract

Public paths below are relative to the API prefix. Resolve the tenant from the verified public site. Generate an idempotency key per submission attempt and reuse it only for retries of identical data.

```http
POST /v1/public/requests
Content-Type: application/json
Idempotency-Key: demo-request-0001

{
  "branch": "studio-one",
  "offer_revision": "bridal-3",
  "form_revision": "consult-2",
  "answers": {"event_date": "2027-02-14", "guests": 1},
  "contact": {"email": "demo@example.com"},
  "marketing_opt_in": false
}
```

Return `201` with a non-guessable reference and status `requested`. An identical retry returns the stored response. A changed payload under the same key returns `409`. Invalid fields return `422`. Never return an internal customer record or calculate a price from a client total.

| Route | Responsibility |
|---|---|
| GET /v1/public/offers | Published branch and locale projection |
| POST /v1/public/estimates | Validate choices and return a versioned estimate |
| GET /v1/leads | Staff filters with pagination and access policy |
| PATCH /v1/leads/{id} | Assign owner or change state with expected version |
| POST /v1/leads/{id}/activities | Append an interaction, due date or outcome |
| GET /v1/reports/lead-funnel | Report by authorised branch, period and source |

## 3.4 Make follow-up reliable

1. Save the request, lead, initial activity and `lead.created` outbox event in one transaction. Keep marketing permission separate from the request itself.
2. Normalise contact details conservatively. A shared phone number is insufficient to merge two people's histories. Require verified evidence and logged staff review for ambiguous matches.
3. Route to the branch queue, calculate due time using local business hours and assign a backup owner if overdue.
4. Track `new → assigned → contacted → qualified → won / lost`. A completed sale needs a separate verified outcome. Capture reasons such as timing, price, unavailable or no reply.
5. For CSV import, provide preview, field mapping, duplicate report, rejected-row export, batch ID and dry run. Never infer campaign consent from a purchase list.

**Exit checks** — Submit twice on a slow connection and get one lead. Verify tenant separation, no automatic marketing, edit conflicts, a keyboard-only booking request, an unpublished offer, staff handover and an owner report that reconciles to the fixture data.

---

[Start here](00_Start_Here.md) · [Previous guide](05_Phase_2_Tenancy_and_Security.md) · [Next guide](07_Phase_4_Bookings_and_Payments.md)
