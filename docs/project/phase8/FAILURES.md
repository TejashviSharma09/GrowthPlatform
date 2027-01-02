# 8.3 — Failure rehearsals

| Condition | Executable evidence / limit |
|---|---|
| Last seat | Existing Phase 4 concurrent final-slot and exclusive allocation tests |
| Late/repeated payment | Existing fake signed webhook replay, refund, expiry and capture race tests |
| Ambiguous provider send | Existing dispatch outcome/review tests; fake adapter only, no actual process kill |
| AI outage | Phase 8 mock provider timeout and disabled AI + real DB lead → report journeys for both packs; local Qdrant only |
| Consent withdrawn | Existing Phase 5 suppression and Phase 7 campaign tests |
| Disabled user | Phase 8 DB session denial and stale job authority tests; actual queued export adapter absent |
| Redis restart | Blocked: Redis explicitly disabled by settings; no real Redis-backed queue |
| Schema expansion | Upgrade 0020 → head with persisted synthetic sentinel, isolated DB restore; old image compatibility remains a Phase 9 gate |
| Load | Bounded loopback read probe, p95 <500ms, unexpected errors <1%, achieved rate ≥90% |

Run default smoke at five reads/second; for a synthetic environment with measured
expected peak of e.g. 10 reads/second, run the 15-minute 2× test:
`python scripts/phase8_load.py --synthetic-only --seconds 900 --rate 20`.
Select actual measured peak; do not interpret health checks as business workload
performance, or claim queue age/pool/fairness evidence from this probe.
For real release, extend the workload with scoped synthetic business reads,
record queue age, pool saturation and per-tenant fairness, and run restart/crash
recovery with live-equivalent isolated infrastructure.
Restore script is CI-only and checks schema and sentinel; real encrypted backups,
RPO, full data checks, rollback and previous-image rehearsal still required.
