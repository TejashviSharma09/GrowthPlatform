# Contribution workflow

1. Fetch and inspect main before work. Use one short-lived branch per task, e.g.
   `phase-0/task-0.1-governance`. Never reset or overwrite someone else's work.
2. Define scope and acceptance criteria using the
   [task template](docs/project/TASK_TEMPLATE.md). Record substantial architectural
   decisions with the [ADR template](docs/architecture/adr/TEMPLATE.md).
3. Implement only the chosen task. Add corresponding tests and update the tracker.
4. From root, run the checks in [README](README.md). Inspect staged changes and
   confirm no secrets, real personal data, generated caches or unrelated edits.
5. Commit with an informative message, e.g. `docs: establish phase 0 governance`.
   Open a PR against main, include task ID, evidence, verification and rollback.
6. Review the diff and test results before merging. For the solo founder, document
   self-review explicitly; do not claim independent approval.

## Recommended GitHub controls (manual configuration)

Protect main from accidental deletion and force pushes; use a PR-based merge
process. When working CI exists, require its named checks before merge and keep
them stable. Require independent review when a second collaborator is available;
do not configure mandatory reviewer gates that lock out the solo maintainer.
Restrict bypass permissions, keep recovery access and verify settings afterwards.
These are recommendations, not applied repository settings.

## Applying a downloaded patch

Use a clean working tree on an appropriate branch. Review first with
`git apply --stat /path/to/patch`, then `git apply --check /path/to/patch`,
then `git apply /path/to/patch`. Run verification before staging.
For the unchanged, uncommitted patch, `git apply -R --check /path/to/patch`
followed by `git apply -R /path/to/patch` reverts it.
If committed, prefer reverting that specific commit; do not discard later work.
