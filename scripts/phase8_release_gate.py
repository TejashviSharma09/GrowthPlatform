"""Validate recorded release evidence; never deploy or independently attest it."""
import argparse
import json
import math
import re
from pathlib import Path

GATES = {
    "ci", "dependency_review", "secret_scan", "image_scan", "db_concurrency",
    "schema_rehearsal", "previous_image_compatibility", "restore", "alarms",
    "rollback", "consent_handover_pause", "queue_recovery", "tenant_fairness",
    "operator_approval",
}


def identifier(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9_.:/-]{1,200}", value))


def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def validate(ticket):
    """Return every missing/invalid gate. Evidence IDs are opaque review references."""
    errors = []
    if not isinstance(ticket, dict):
        return ["ticket must be an object"]
    commit = ticket.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        errors.append("commit must be a full SHA")
    for field in ("api_manifest_digest", "web_manifest_digest", "previous_api_manifest_digest",
                  "previous_web_manifest_digest"):
        value = ticket.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", value):
            errors.append(field + " missing immutable registry manifest digest")
    for field in ("current_schema", "target_schema", "rollback_owner", "release_owner",
                  "change_ref", "observation_window_ref", "approval_ref"):
        if not identifier(ticket.get(field)):
            errors.append(field + " missing/invalid")
    for field in ("migration_seconds", "restore_seconds"):
        if not number(ticket.get(field)):
            errors.append(field + " missing/invalid")
    enabled = ticket.get("enabled_packs")
    if not isinstance(enabled, list) or not enabled or any(
        not isinstance(p, str) or p not in {"salon", "gym"} for p in enabled
    ) or len(set(enabled)) != len(enabled):
        errors.append("enabled_packs must contain distinct supported packs")
        enabled = []
    caps = ticket.get("enabled_capabilities")
    if not isinstance(caps, list) or not caps or any(not identifier(c) for c in caps):
        errors.append("enabled_capabilities missing/invalid")
    checks = ticket.get("checks")
    if not isinstance(checks, dict):
        checks = {}
    for gate in sorted(GATES | {"journey_" + pack for pack in enabled}):
        result = checks.get(gate)
        if not isinstance(result, dict) or result.get("status") != "pass" or not identifier(result.get("evidence_ref")):
            errors.append(gate + " missing passing evidence")
    if type(ticket.get("critical_open")) is not int or ticket["critical_open"] != 0:
        errors.append("zero critical unresolved issues required")
    issues = ticket.get("lesser_issues")
    if not isinstance(issues, list) or any(
        not isinstance(i, dict) or not all(identifier(i.get(k)) for k in ("ref", "owner", "deadline"))
        for i in issues
    ):
        errors.append("lesser issues must have reference, owner and deadline")
    load = ticket.get("load")
    if not isinstance(load, dict):
        load = {}
    for field in ("p95_ms", "unexpected_error_rate", "expected_peak_rps", "achieved_rps", "duration_seconds"):
        if not number(load.get(field)):
            errors.append("load " + field + " missing/invalid")
    if all(number(load.get(k)) for k in ("p95_ms", "unexpected_error_rate", "expected_peak_rps", "achieved_rps", "duration_seconds")):
        if not (load["p95_ms"] < 500 and load["unexpected_error_rate"] < .01
                and load["expected_peak_rps"] > 0
                and load["achieved_rps"] >= 2 * load["expected_peak_rps"]
                and load["duration_seconds"] >= 900):
            errors.append("load does not meet 2x peak/15m/latency/error targets")
    if not identifier(load.get("evidence_ref")):
        errors.append("load evidence reference missing")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ticket", type=Path)
    args = parser.parse_args()
    try:
        ticket = json.loads(args.ticket.read_text())
    except (OSError, ValueError):
        raise SystemExit("Cannot read valid ticket JSON") from None
    errors = validate(ticket)
    if errors:
        print("BLOCKED — evidence incomplete:")
        for error in errors:
            print("- " + error)
        return 1
    print("Evidence structure passes. Human review of authenticity and deployment approval still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
