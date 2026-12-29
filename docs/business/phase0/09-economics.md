# Task 0.9 — Price one paid pilot

Test the roadmap offer: INR 5,000 onboarding + 3,000 first 30 days = 8,000.
Renewal 3,000/month; one branch/one workflow, named operator, approved usage
caps, one hour pilot support. These are hypotheses; verify actual costs and
tax treatment before quoting; no promise of bookings or revenue.

Run from root:

```sh
python -m phase0.economics --clients 10 --fee 3000 --monthly-cost 1350
```

Baseline illustrative monthly cost: hosting 350, provider reserve 250,
support 500, reporting 250 = 1,350. Contribution = 1,650 (55%) per client
before overhead, acquisition/shared development/taxes. Setup cost 4,000 leaves
1,000 before acquisition. CAC 3,000 / 1,650 = 1.82 months (ignores setup).
With 600 contribution per extra sale and 600 monthly messaging, customer
needs 6 incremental outcomes ongoing and 15 in the first month (ceil).

Record founder hours and allocated fixed cost, support, acquisition effort,
provider usage and refunds. Include customer labour/discounts in the buyer's
actual marginal contribution, once. Calculate with actual verified data; if
margin is zero, break-even is undefined. Never count setup or usage pass-through
as recurring revenue. Compare observed mature outcomes with baseline and
report uncertainty, seasonality and staffing changes.

Acceptance: tested planning calculator, actual cost and willingness to pay
validated by founder before pricing a real contract. Learn: contribution
margin, MRR, CAC payback, buyer break-even and unit economics.
