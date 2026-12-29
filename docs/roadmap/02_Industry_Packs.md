# Industry packs • One platform, six starting points

A pack supplies default vocabulary, templates, required fields and policies. A business can enable several packs. A hotel can offer rooms, a restaurant and a spa under one account. Cross-branch access still needs an explicit grant.

## Contract for adding a business type

| Layer | Shared implementation | Configurable or replaceable part |
|---|---|---|
| Identity | Tenant, membership, branch, permissions and audit | Labels and staff role presets |
| Selling | Customer, enquiry, offer, quote lines and source | Intake fields, price rules and eligibility checks |
| Fulfilment | Request, hold, confirmation, cancellation, completion | Capacity strategy and authoritative inventory connector |
| Messaging | Consent, template registry, inbox, outbox and approvals | Tone, language, timings, escalation contact |
| Reporting | Events, revenue records, cohorts and exports | Definition of a successful outcome, exclusions and comparison period |
| Experience | Accessible form renderer, catalogue, branded theme | Media, order of questions, controls and optional 3D assets |

### Example pack manifest

```yaml
pack: fitness.trial
version: 1
labels:
  offer: Trial class
  resource: Session
intake:
  - {key: class_id, type: catalog_ref, required: true}
  - {key: preferred_day, type: local_date, required: true}
capabilities: [lead_capture, staff_queue, class_capacity, reminders]
capacity_strategy: session_counter
confirmation: staff_required
outcome_event: membership.payment_captured
automation:
  trigger: trial.attended
  delay_hours: 24
  stop_on: [membership.payment_captured, contact.opted_out]
  approval: manager
```

Validate manifests using a strict Pydantic schema. Allow only registered field types, capability keys and strategy names. Reject arbitrary executable expressions, remote scripts, unknown fields and cyclic rules. Resolve enabled capabilities from the intersection of plan entitlements, installed adapters, branch settings and caller permissions. A pack never grants permissions.

Publish immutable versions. Store the version with each quote, form submission and workflow run. Preview a migration against sample records, keep old versions readable and allow rollback of defaults without rewriting accepted offers.

## Six practical starter configurations

| Business | Ask the customer | Authoritative check | First offer and outcome |
|---|---|---|---|
| Café | Pickup location, time, items, modifiers | Branch item availability and prep capacity for that interval | Repeat pickup from a QR link. Count fulfilled repeat orders. |
| Salon / spa | Service, stylist preference, date, occasion | Staff skill, overlapping time, equipment and cleanup buffer | Bridal follow-up. Count consultations attended and deposits separately. |
| Restaurant | Party size, occasion, seating preference, budget | Table combination, occupied interval, setup and turnover | Party quote and deposit. Count completed events and net receipts. |
| Hotel | Arrival, departure, guests, room category | Property management system (PMS), occupancy and inventory for every local night | Direct enquiry and staff quote. Count completed stays and net room revenue. |
| Trip / tour operator | Origin, route, dates, group size, preferences | Supplier confirmation, departure seats, cut-off and quote expiry | Compare two itinerary options. Count confirmed paid departures and cancellations. |
| Gym / studio | Class, preferred session, trial status | Class capacity, instructor and trial eligibility | Trial follow-up. Count first paid memberships after attended trials. |

## Failure cases to demonstrate

### Café • Build a drink

Use a quick SVG preview with milk, strength and toppings. Validate incompatible modifiers and show the new total before submission. Two customers ask for the last pastry. Only one confirmed order may reserve it. For an unconnected POS, show “staff will confirm”. Send ingredient uncertainty to staff.

### Salon • Bridal package

Collect date and event location, then show selectable services and travel charges. A hairstyle photo is optional and needs its own purpose and deletion date. Keep a 15-minute cleanup buffer in the example. An unavailable stylist triggers alternative times or a request for review.

### Restaurant • Party planner

Let the host explore example seating areas and priced menus per guest. A group of eight cannot reserve two unrelated four-seat tables unless the manager permits combining them. Put minimum spend, tax treatment and deposit terms on the quote. Treat floor-plan taps as preferences until checked.

### Hotel • Stay comparison

Compare packages for two adults over three nights. Use property-local check-in dates and exclusive checkout. If night two sells out, the whole requested stay fails. A slow PMS creates a pending request. Keep passports and identity documents outside this workflow.

### Trips • Itinerary builder

Offer a day-by-day route with inclusions, exclusions, pickup points, quote validity and optional extras. A provisional supplier quote can expire before payment. Reconfirm before committing. If one leg fails, hold the itinerary for staff rather than charging twice or promising the rest.

### Gym • Trial to membership

Let a visitor choose a trial, receive an attendance reminder and request a membership quote. After a paid start, cancel queued trial promotions. Test a 12-seat class with 13 simultaneous requests. One goes to a waitlist. Exclude medical questionnaires from the lead form.

## Adding a seventh industry

1. Interview three operators. Draw one real workflow and name the system responsible for each decision.
2. Start with the closest form and a request-only strategy. Adjust labels through translations.
3. Implement a new policy in code only for a genuinely new constraint. Register it with typed inputs, output states and contract tests.
4. Add sample fixtures, one cancellation case, a permissions test, an owner report and a three-minute demo.
5. Disable the pack and confirm existing records remain readable, scheduled work pauses and unrelated packs continue.

**Acceptance test** — Run salon and gym fixtures through the same lead API. Enable restaurant service at the hotel. A restaurant staff member cannot inspect guest stay records. No routing code should branch on a particular client's name.

---

[Start here](00_Start_Here.md) · [Previous guide](01_Feature_Catalogue.md) · [Next guide](03_Phase_0_Validation.md)
