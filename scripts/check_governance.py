"""Structural checks for project documentation; no third-party dependencies."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
STATUS = {"NOT_STARTED", "IN_PROGRESS", "READY_FOR_REVIEW", "BLOCKED", "COMPLETE"}
TASKS = {f"0.{number}" for number in range(1, 13)} | {f"1.{number}" for number in range(1, 8)} | {f"2.{number}" for number in range(1, 7)} | {f"3.{number}" for number in range(1, 5)} | {f"4.{number}" for number in range(1, 6)} | {f"5.{number}" for number in range(1, 5)} | {f"6.{number}" for number in range(1, 13)}
TASKS |= {f"7.{number}" for number in range(1, 5)}
TASKS |= {f"8.{number}" for number in range(1, 5)}
GOVERNANCE_DOCS = (
    "docs/project/phase8/PYRAMID.md",
    "docs/project/phase8/PIPELINE.md",
    "docs/project/phase8/FAILURES.md",
    "docs/project/phase8/RELEASE.md",
    "docs/project/phase7/LEDGER.md",
    "docs/project/phase7/RULES.md",
    "docs/project/phase7/VIEWS.md",
    "docs/project/phase7/COMMERCIAL.md",
    "README.md",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "docs/engineering/STANDARDS.md",
    "docs/project/PROGRESS.md",
    "docs/project/TASK_TEMPLATE.md",
    "docs/project/RISKS.md",
    "docs/business/README.md",
    "docs/architecture/adr/TEMPLATE.md",
    "docs/architecture/adr/0001-modular-monolith.md",
    "docs/architecture/adr/0002-phase1-runtime-boundaries.md",
    "docs/project/phase1/ENTRY.md",
    "docs/project/phase1/BOOTSTRAP.md",
    "docs/project/phase1/DATABASE.md",
    "docs/project/phase1/HEALTH.md",
    "docs/project/phase1/SETTINGS.md",
    "docs/project/phase1/RUNBOOK.md",
    "docs/project/phase1/EXIT.md",
    "docs/project/phase2/ENTRY.md",
    "docs/project/phase2/TRUST_BOUNDARIES.md",
    "docs/project/phase2/IDENTITY.md",
    "docs/project/phase2/SCOPE.md",
    "docs/project/phase2/RLS.md",
    "docs/project/phase2/PRIVACY.md",
    "docs/project/phase2/EXIT.md",
    "docs/project/phase3/CATALOGUE.md",
    "docs/project/phase3/JOURNEY.md",
    "docs/project/phase3/CRM.md",
    "docs/project/phase3/FOLLOWUP.md",
    "docs/project/phase4/QUOTES.md",
    "docs/project/phase5/CHANNEL_PREVIEW.md",
    "docs/project/phase5/DISPATCH.md",
    "docs/project/phase5/WHATSAPP.md",
    "docs/project/phase5/SOCIAL.md",
    "docs/project/phase5/FEEDBACK.md",
)
REQUIRED = (
    *GOVERNANCE_DOCS, "docs/project/phase8/release-ticket.template.json", ".gitignore", ".gitattributes", ".editorconfig",
    ".env.example", ".node-version", "compose.yaml", "api/.python-version",
    "api/pyproject.toml", "api/uv.lock", "api/alembic.ini",
    "api/migrations/versions/0001_baseline.py", "api/app/main.py",
    "web/package.json", "web/package-lock.json", "web/src/app/page.tsx",
    ".github/workflows/phase1-ci.yml", "scripts/smoke_phase1.py",
)
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(([^)\s]+)\)")


def tracker_errors(content: str) -> list[str]:
    """Check task IDs, status vocabulary and nonempty task/evidence columns."""
    errors = []
    seen = set()
    for line in content.splitlines():
        if not re.match(r"^\|\s*\d+\.", line):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 4:
            errors.append(f"Malformed tracker row: {line}")
            continue
        task_id, task, status, evidence = cells
        if task_id in seen:
            errors.append(f"Duplicate task: {task_id}")
        seen.add(task_id)
        if status not in STATUS:
            errors.append(f"Invalid status for {task_id}: {status}")
        if not task or not evidence:
            errors.append(f"Missing task or evidence/next action for {task_id}")
    if seen != TASKS:
        errors.append(f"Task IDs differ: missing={sorted(TASKS-seen)}, extra={sorted(seen-TASKS)}")
    return errors


def link_errors(root: Path, source: Path, content: str) -> list[str]:
    """Validate relative file references in our governance Markdown files."""
    errors = []
    in_fence = False
    for line in content.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for match in LINK.finditer(line):
            dest = match.group(1).split("#", 1)[0]
            if not dest or "://" in dest or dest.startswith("mailto:"):
                continue
            resolved = (source.parent / dest).resolve()
            if not resolved.is_relative_to(root.resolve()) or not resolved.exists():
                errors.append(f"{source.name}: broken or external relative path: {dest}")
    return errors


def check(root: Path) -> list[str]:
    errors = []
    for rel in REQUIRED:
        if not (root / rel).is_file():
            errors.append(f"Missing governance file: {rel}")
    for rel in GOVERNANCE_DOCS:
        source = root / rel
        if source.is_file():
            errors.extend(link_errors(root, source, source.read_text(encoding="utf-8")))
    tracker = root / "docs/project/PROGRESS.md"
    if tracker.is_file():
        errors.extend(tracker_errors(tracker.read_text(encoding="utf-8")))
    roadmap = root / "docs/roadmap"
    numbers = [p.name.split("_", 1)[0] for p in roadmap.glob("*.md")]
    if sorted(numbers) != [f"{n:02}" for n in range(19)]:
        errors.append("Expected all nineteen numbered roadmap chapters (00–18)")
    return errors


if __name__ == "__main__":
    issues = check(ROOT)
    if issues:
        print("\n".join(issues), file=sys.stderr)
        sys.exit(1)
    print("Governance checks passed: required files, links, tracker and roadmap inventory.")
