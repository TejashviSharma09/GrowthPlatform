# Task 0.6 — Domain and workflow map

| Context | Entities | Source of truth |
|---|---|---|
| Identity (future) | Tenant, branch, user, membership, role | Trusted identity + authorized membership |
| Selling | Customer reference, Lead, Quote/QuoteLine | Platform lead/approved quote |
| Fulfilment | Request, resource, reservation, outcome | Staff-confirmed register, external POS/PMS when integrated |
| Workflow | Assignment, follow-up, approval, outbox event | Platform workflow state |
| Reporting | Eligible lead, completed outcome, contribution | Verified outcome record, reconciled register |

Salon: enquiry → assign callback → estimate preview → contact → attended
consultation or lost. Gym: attended trial fixture → assign → follow-up preview
→ contact → paid membership or lost. Booking, payment and messaging are all
simulated. Do not represent a quote preview as an accepted price.

Demo lead states: NEW → ASSIGNED → CONTACTED → WON/LOST; ASSIGNED may become
LOST; terminal states cannot reopen. Assignment is a required staff action;
follow-ups are pending for nonterminal leads. WON has pack-specific meaning.
In production add timestamps, permissions, durable transitions and audit events;
assignments need an explicit owner and deadline. Separate booking/payment states
from lead states. Use transaction boundaries and unique keys for actual writes.

Acceptance: allowed/rejected transitions testable, six-industry shared core
documented, authority remains outside demo. Learn: bounded contexts, aggregate
invariants, state machine, policy vs mechanism, sources of truth.
