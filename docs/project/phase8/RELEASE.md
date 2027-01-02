# 8.4 — Release ticket and exit gate

Copy the [blank ticket](release-ticket.template.json) into ignored private
evidence storage. It intentionally blocks. Use opaque evidence references,
never customer data or credentials.

```bash
mkdir -p .private
cp docs/project/phase8/release-ticket.template.json .private/release-ticket.json
python scripts/phase8_release_gate.py .private/release-ticket.json
python -m unittest discover -s tests -p 'test_phase8_release_gate.py' -v
```

Record commit, verified registry manifest digests, previous compatible images,
enabled packs and capabilities, schema/rehearsal duration, restore duration,
rollback owner, critical findings, lesser-issue owner and deadline, latency,
queue/pool/fairness, monitoring/alarm and observation window evidence. Each
enabled pack needs a passing end-to-end journey. Separate approval is mandatory.
The validator checks evidence shape and thresholds; it cannot attest the contents
of evidence references, verify image manifests or authorize deployment. The
operator must verify evidence freshness and provenance.

Current exit: synthetic technical deliverables READY_FOR_REVIEW, not production
approved. PostgreSQL, hosted Actions, Docker image build/scan, Playwright,
actual queue recovery, 15-minute realistic workload, old-image compatibility,
staging and live release evidence are still outstanding. Phase 0 commercial
validation remains open. Phase 9 is deployment engineering, not permission
to enable actual providers.
