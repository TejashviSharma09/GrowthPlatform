# Growth platform • Start here

**Founder’s implementation and sales playbook · Jaipur · 29 December 2026**

Build one system for enquiries, quotes, appointments, reminders and outcomes. Sell each business a specific improvement it can check against its own records. A salon buys a way to follow up on bridal quotes. A gym buys a way to turn trials into paid starts. Both use the same lead, task and reporting system.

This is a proposed build plan with examples. The checklist starts empty. No repository, live credentials, customer data or deployed infrastructure are included.

## Your first week

| Day | Action | Evidence to keep |
|---|---|---|
| 1 | Pick one Jaipur area you can revisit. List 10 salons and 10 gyms. | Owner or manager, public business contact route, reason for fit |
| 2–3 | Ask five decision-makers to walk you through their last lost enquiry without exposing customer details. | Counts, delay, consequence, current solution |
| 4 | Use the more frequent problem to create a phone demo with fictitious data. | A new lead, staff action and completed outcome in under three minutes |
| 5–6 | Show the same demo to three owners. Ask for a paid pilot, name a price and pause. | Objection, decision maker, next action with a date |
| 7 | Review evidence. If there is no common problem, change the offer before expanding the build. | One decision with supporting quotes and numbers |

## Reading order

| Guide | Use it to |
|---|---|
| [01 Feature Catalogue](01_Feature_Catalogue.md) | Find each of the 130 features, its phase and a test. |
| [02 Industry Packs](02_Industry_Packs.md) | Choose the pack, source of truth and capacity policy. |
| [03 Phase 0 Validation](03_Phase_0_Validation.md) | Interview owners and test willingness to pay. |
| [04 Phase 1 Stack and Setup](04_Phase_1_Stack_and_Setup.md) | Bootstrap FastAPI, PostgreSQL and Next.js. |
| [05 Phase 2 Tenancy and Security](05_Phase_2_Tenancy_and_Security.md) | Isolate tenants and protect customer data. |
| [06 Phase 3 Catalogue CRM and UX](06_Phase_3_Catalogue_CRM_and_UX.md) | Build the first public journey and staff queue. |
| [07 Phase 4 Bookings and Payments](07_Phase_4_Bookings_and_Payments.md) | Control availability, deposits and reconciliation. |
| [08 Phase 5 WhatsApp and Social](08_Phase_5_WhatsApp_and_Social.md) | Connect messaging, social content and reviews. |
| [09 Phase 6 AI and Qdrant](09_Phase_6_AI_and_Qdrant.md) | Evaluate DeepSeek, OpenAI and Qdrant. |
| [10 Phase 7 Retention BI and Operations](10_Phase_7_Retention_BI_and_Operations.md) | Automate follow-up and measure outcomes. |
| [11 Phase 8 Testing and CI](11_Phase_8_Testing_and_CI.md) | Build the test suite and delivery pipeline. |
| [12 Phase 9 Production Deployment](12_Phase_9_Production_Deployment.md) | Release to a VPS and rehearse recovery. |
| [13 Phase 10 Scale and SaaS](13_Phase_10_Scale_and_SaaS.md) | Productise onboarding, billing and expansion. |
| [14 Business Model and Pricing](14_Business_Model_and_Pricing.md) | Estimate delivery costs and price the offer. |
| [15 Sales Pitches and Demos](15_Sales_Pitches_and_Demos.md) | Choose an English or Hinglish pitch and demo. |
| [16 Negotiation and Closing](16_Negotiation_and_Closing.md) | Handle objections and close with limits. |
| [17 Pilot Proposal and Scope](17_Pilot_Proposal_and_Scope.md) | Customise the client-facing 30-day proposal. |
| [18 Onboarding ROI and Renewal](18_Onboarding_ROI_and_Renewal.md) | Run the pilot, measure value and renew or offboard. |

## Choose a release

| Release | Include | Hold back |
|---|---|---|
| Demo | Phase 0 plus the smallest public form, sample staff queue and report from Phases 1–3. Use fixtures and a message preview. | Live credentials, personal data and real charges |
| Paid assisted pilot | Phases 1–3, request-only mode from 4, staff follow-up, recording outcomes from 7, relevant checks in 8 and production controls in 9. Use files 14–18 throughout. | Unapproved channels, automatic confirmation, payments unless sold |
| Automated pilot | Add the specific verified integration from 4–5 and optionally one evaluated AI task from 6. Repeat 8–9 for each release. | Any action without an owner, recovery path or agreed limit |
| Repeatable service | Add one pack at a time. Complete Phase 10 when renewals and operating costs justify it. | Custom forks, premature microservices and unlimited support |

**First paid workflow** — A lead requests a quote, staff accept responsibility, the customer receives an approved response, staff mark the actual result and the owner sees missed follow-ups. Use one branch and a single channel. No payment integration is needed to test whether the customer came back.

## Solo-founder planning estimate

Assume 10 focused hours per week alongside a job. These are rough labour budgets for a narrow, fresh implementation. Track actual hours, overlap discovery with demo preparation and re-estimate after each milestone. External approvals and customer delays are extra.

| Work | Indicative hours | Spend decision |
|---|---:|---|
| Interviews and synthetic demo | 12–20 | Limit discovery cash to ₹2,000. Use local mock services. |
| Shared setup, identity and access | 18–32 | Keep adapters off until an owner commits. |
| Request-only form, queue and staff reporting | 22–40 | Build one theme and one workflow. Reuse across customers. |
| Release checks, deployment and restore exercise | 15–25 | Get actual quotes for hosting and backup first. |
| **First assisted production path** | **67–117** | **Roughly 7–12 weeks at this pace. Quote a launch date after discovery.** |
| Each live channel or payment connector | 12–30 additional hours | Verify access and price separately. |
| First retrieval assistant and evaluation | 16–35 additional hours | Start with a capped evaluation spend. |

The onboarding fee covers configuring an existing workflow. The first shared build is product development time. At an illustrative ₹500 per hour, the assisted path alone represents ₹33,500–58,500 in founder time. Count that investment when assessing whether repeat sales make sense. A 30-day pilot begins at go-live.

## Working rules

- The 130 features are options. The stage beside a feature indicates when to consider it for a particular buyer. It is never a promise that every pilot includes it.
- FastAPI owns business actions. Next.js owns the customer and staff interfaces. PostgreSQL owns durable operational data. A connected reservation system may be authoritative for external availability. Document that per branch.
- Adapt the existing AIEngine work through a small provider interface if its contracts pass Phase 6. The design works independently of that repository. Keep Laravel systems as optional integration clients.
- Use separate demo, staging and production accounts. Activate only capabilities signed off in the proposal. A simulated booking must be visibly labelled.
- All rupee amounts, time budgets and acceptance targets are planning assumptions. Recheck vendor terms and current usage rates before quoting. The proposal is a business worksheet for review.

## Copy this into each implementation session

> Work on Phase __, task __ for pack __ and release __. Inspect the actual repository, branch and tests first. Confirm assumptions and list existing reusable components. Implement the smallest complete workflow. Include migrations, permissions, UI states, test evidence and recovery steps. Keep unrelated modules disabled. Record what ran, what remains unverified and the exact next task.

| Phase / task | Owner | Evidence or commit | Test result | Rollback | Decision and next step |
|---|---|---|---|---|---|
| 0.1 | Founder | Interview notes | Pending | No live changes | Compare salons and gyms |
