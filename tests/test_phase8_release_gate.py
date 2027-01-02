"""Gate tests use fabricated references only; never actual release attestation."""
import copy
import json
import unittest
from pathlib import Path

from scripts.phase8_release_gate import validate


class ReleaseGateTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "docs/project/phase8/release-ticket.template.json"
        self.blank = json.loads(path.read_text())
        self.valid = copy.deepcopy(self.blank)
        self.valid["commit"] = "a" * 40
        for k in self.valid:
            if k.endswith("_digest"):
                self.valid[k] = "sha256:" + "b" * 64
        for field in ("current_schema", "target_schema", "rollback_owner", "release_owner",
                      "change_ref", "observation_window_ref", "approval_ref"):
            self.valid[field] = "synthetic"
        self.valid.update(migration_seconds=1, restore_seconds=2, critical_open=0,
                          enabled_capabilities=["synthetic"],
                          load=dict(p95_ms=100, unexpected_error_rate=0, expected_peak_rps=5,
                                    achieved_rps=10, duration_seconds=900, evidence_ref="synthetic"))
        for check in self.valid["checks"].values():
            check.update(status="pass", evidence_ref="synthetic")

    def test_default_blocks(self):
        self.assertTrue(validate(self.blank))

    def test_structural_pass_only(self):
        self.assertEqual(validate(self.valid), [])

    def test_missing_or_failed_gate_blocks(self):
        self.valid["checks"]["restore"]["status"] = "fail"
        self.valid["critical_open"] = 1
        self.valid["load"]["duration_seconds"] = 899
        self.assertGreaterEqual(len(validate(self.valid)), 3)

    def test_invalid_values_fail_closed(self):
        self.valid["load"]["p95_ms"] = float("nan")
        self.valid["enabled_packs"] = [{}]
        self.valid["migration_seconds"] = True
        self.assertGreaterEqual(len(validate(self.valid)), 3)


if __name__ == "__main__":
    unittest.main()
