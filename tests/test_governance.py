"""Project structural tests and negative cases for the governance checker."""
from pathlib import Path
import tempfile
import unittest

from scripts.check_governance import ROOT, check, link_errors, tracker_errors


class GovernanceTests(unittest.TestCase):
    def test_repository_governance(self):
        self.assertEqual(check(ROOT), [])

    def test_valid_tracker(self):
        tracker = (ROOT / "docs/project/PROGRESS.md").read_text(encoding="utf-8")
        self.assertEqual(tracker_errors(tracker), [])

    def test_tracker_rejects_unknown_status(self):
        tracker = (ROOT / "docs/project/PROGRESS.md").read_text(encoding="utf-8")
        row = next(line for line in tracker.splitlines() if line.startswith("| 0.2 |"))
        cells = row.split("|")
        cells[3] = " MAGIC "
        self.assertTrue(any("Invalid status" in e for e in tracker_errors(
            tracker.replace(row, "|".join(cells), 1)
        )))

    def test_tracker_rejects_duplicate_and_missing_tasks(self):
        tracker = (ROOT / "docs/project/PROGRESS.md").read_text(encoding="utf-8")
        row = next(line for line in tracker.splitlines() if line.startswith("| 0.2 |"))
        self.assertTrue(any("Duplicate" in e for e in tracker_errors(tracker + "\n" + row)))
        self.assertTrue(any("missing=" in e for e in tracker_errors(tracker.replace(row, ""))))

    def test_phase1_task_rows_are_checked(self):
        tracker = (ROOT / "docs/project/PROGRESS.md").read_text(encoding="utf-8")
        row = next(line for line in tracker.splitlines() if line.startswith("| 1.1 |"))
        self.assertTrue(any("missing=" in e for e in tracker_errors(tracker.replace(row, ""))))
        self.assertTrue(any("Duplicate task: 1.1" in e for e in tracker_errors(tracker + "\n" + row)))
        self.assertTrue(any("Invalid status for 1.1" in e for e in tracker_errors(
            tracker.replace(row, row.replace("READY_FOR_REVIEW", "MAGIC"), 1)
        )))
        self.assertTrue(any("extra=" in e for e in tracker_errors(
            tracker + "\n| 1.99 | Unknown | NOT_STARTED | None |"
        )))

    def test_tracker_rejects_empty_evidence(self):
        self.assertTrue(any("Missing task or evidence" in e for e in tracker_errors(
            "| 0.1 | Example | COMPLETE | |"
        )))

    def test_links_reject_missing_and_outside_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "README.md"
            (root / "ok.md").touch()
            self.assertEqual(link_errors(root, source, "[ok](ok.md)"), [])
            self.assertEqual(len(link_errors(root, source, "[bad](missing.md)")), 1)
            self.assertEqual(len(link_errors(root, source, "[bad](../outside.md)")), 1)

    def test_links_ignore_examples_and_web_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(link_errors(root, root / "README.md",
                "```md\n[example](not-a-real-file.md)\n```\n[web](https://example.com)"
            ), [])

    def test_incomplete_repository_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(check(Path(tmp)))


if __name__ == "__main__":
    unittest.main()
