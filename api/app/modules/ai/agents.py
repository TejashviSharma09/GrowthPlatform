"""Supervisor-worker collaboration with explicit handoffs, bounded delegation."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from app.modules.ai.foundation import Context, Draft


@dataclass(frozen=True)
class Assignment:
    context: Context
    question: str
    worker: str


@dataclass(frozen=True)
class Report:
    worker: str
    draft: Draft


class Supervisor:
    def __init__(self, workers: dict[str, Callable[[Assignment], Draft]]):
        if not workers or len(workers) > 4:
            raise ValueError("Worker limit")
        self.workers = dict(workers)

    def delegate(self, ctx: Context, question: str, names: list[str]) -> list[Report]:
        if len(names) > 4 or len(set(names)) != len(names):
            raise ValueError("Delegation budget")
        if any(name not in self.workers for name in names):
            raise PermissionError("Unknown worker")
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [
                pool.submit(self.workers[name], Assignment(ctx, question, name)) for name in names
            ]
            reports = []
            for name, future in zip(names, futures, strict=True):
                try:
                    reports.append(Report(name, future.result()))
                except (ValueError, PermissionError):
                    reports.append(
                        Report(
                            name, Draft(answer="Staff review required.", citations=[], handoff=True)
                        )
                    )
            return reports

    def resolve(self, reports: list[Report]) -> Draft:
        # Conflict and missing evidence always hand off; workers cannot approve.
        accepted = [r.draft for r in reports if not r.draft.handoff and r.draft.citations]
        answers = {d.answer for d in accepted}
        if len(answers) != 1 or len(accepted) != len(reports):
            return Draft(answer="Staff review required.", citations=[], handoff=True)
        citations = sorted({c for d in accepted for c in d.citations})[:12]
        return Draft(answer=accepted[0].answer, citations=citations, handoff=False)

    def run(self, ctx: Context, question: str, names: list[str]) -> Draft:
        return self.resolve(self.delegate(ctx, question, names))
