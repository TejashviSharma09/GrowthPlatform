# 7.1 — Outcome ledger (synthetic preview)
Manager/owner reconcile via POST /v1/operations/ledger/reconcile with tenant,
branch and CSRF; repeat batches until inserted=0. GET /ledger lists opaque records
(owner only for monetary rows). Source receipt uniqueness prevents counting deposits
twice; external imports of money are deliberately not supported. Refund occurrence
is first observed settlement (source has no settlement timestamp); not bank-date
accounting. Source coverage is local only; no provider or CRM identity matching.
Workflow version 1, received time = created_at; source actor is nullable when unknown.
Manual pack facts require an existing scoped lead and stable UUID evidence;
reverse only staff-attested facts, then append a new fact referencing new evidence.
Financial corrections use the authoritative refund workflow; no manual cash entry.
Append-only RLS grants; downgrade loses ledger and corrections, take backup first.
