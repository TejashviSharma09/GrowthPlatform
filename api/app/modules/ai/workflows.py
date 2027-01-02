"""Bounded observe/act loops and corrective grounding; no hidden reasoning stored."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Literal

from app.modules.ai.foundation import Context, Draft
from app.modules.ai.retrieval import Index, grounded, rewrite
from app.modules.ai.tools import Registry, ToolCall


@dataclass(frozen=True)
class Step:
    action: Literal["retrieve", "tool", "evaluate", "handoff"]
    outcome: str


@dataclass(frozen=True)
class WorkflowResult:
    draft: Draft
    steps: tuple[Step, ...]


def evaluate(draft: Draft, evidence: list[str]) -> bool:
    return draft.handoff or (bool(draft.citations) and set(draft.citations).issubset(evidence))


def run_workflow(
    ctx: Context,
    question: str,
    index: Index,
    registry: Registry,
    role: str,
    *,
    offer_slug: str | None = None,
) -> WorkflowResult:
    steps: list[Step] = []
    # Parallel independent read branches; Qdrant local client used only by retrieval.
    with ThreadPoolExecutor(max_workers=2) as pool:
        retrieval = pool.submit(grounded, index, ctx, question)
        tool = (
            pool.submit(
                registry.execute,
                ctx,
                role,
                ToolCall(name="get_offer", arguments={"slug": offer_slug}),
            )
            if offer_slug
            else None
        )
        draft = retrieval.result()
        steps.append(Step("retrieve", "miss" if draft.handoff else "hit"))
        if tool:
            try:
                fact = tool.result()
                steps.append(Step("tool", "read"))
                if fact.get("status") == "available":
                    draft = Draft(
                        answer=str(fact["price_label"]),
                        citations=[f"catalogue:{offer_slug}"],
                        handoff=False,
                    )
                    return WorkflowResult(draft, tuple(steps))
            except (PermissionError, ValueError, KeyError):
                steps.append(Step("tool", "denied"))
    # Adaptive retrieval: one bounded reformulation followed by evidence check.
    if draft.handoff:
        alternatives = rewrite(question)
        if len(alternatives) > 1:
            draft = grounded(index, ctx, alternatives[-1])
            steps.append(Step("retrieve", "corrective"))
    allowed = [c.id for c in index.search(ctx, question)]
    if not evaluate(draft, allowed):
        draft = Draft(answer="Please ask staff to confirm.", citations=[], handoff=True)
    steps.append(Step("evaluate", "handoff" if draft.handoff else "supported"))
    return WorkflowResult(draft, tuple(steps))
