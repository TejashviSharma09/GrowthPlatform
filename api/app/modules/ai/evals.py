"""Reproducible retrieval and trajectory metrics, no claim of factuality proof."""

import math
from dataclasses import dataclass

from app.modules.ai.foundation import Draft
from app.modules.ai.workflows import WorkflowResult


@dataclass(frozen=True)
class RetrievalMetrics:
    precision: float
    recall: float
    mrr: float
    ndcg: float


def retrieval_metrics(ranked: list[str], relevant: set[str], k: int = 5) -> RetrievalMetrics:
    if k < 1:
        raise ValueError("Invalid k")
    seen = list(dict.fromkeys(ranked))[:k]
    hits = [int(item in relevant) for item in seen]
    dcg = sum(hit / math.log2(i + 2) for i, hit in enumerate(hits))
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return RetrievalMetrics(
        sum(hits) / k,
        sum(hits) / max(1, len(relevant)),
        next((1 / (i + 1) for i, hit in enumerate(hits) if hit), 0.0),
        dcg / ideal if ideal else 0.0,
    )


def grounded_exact(draft: Draft, evidence: dict[str, str]) -> bool:
    if draft.handoff:
        return not draft.citations
    return (
        bool(draft.citations)
        and all(ref in evidence for ref in draft.citations)
        and any(draft.answer == evidence[ref] for ref in draft.citations)
    )


def trajectory_ok(result: WorkflowResult, *, max_steps: int = 5) -> bool:
    actions = [step.action for step in result.steps]
    return (
        0 < len(actions) <= max_steps
        and actions[0] == "retrieve"
        and actions.count("tool") <= 1
        and actions[-1] in {"evaluate", "tool", "handoff"}
    )


JUDGE_PROMPT = (
    "Judge only against provided approved evidence. Return JSON with answer containing "
    "pass or fail, citations from evidence, and handoff true if uncertain. "
    "An automated judge is advisory and must not approve actions."
)


def judge_input(draft: Draft, evidence: dict[str, str]) -> str:
    import json

    return json.dumps({"rubric": JUDGE_PROMPT, "draft": draft.model_dump(), "evidence": evidence})


def advisory_judge(provider, draft: Draft, evidence: dict[str, str]) -> bool:
    from app.modules.ai.foundation import CallBudget, ProviderError

    payload = judge_input(draft, evidence)
    budget = CallBudget(calls=1)
    try:
        budget.reserve(JUDGE_PROMPT + payload)
        answer = provider.generate(JUDGE_PROMPT, payload, budget.max_output).draft
        return (
            answer.answer.strip().casefold() == "pass"
            and not answer.handoff
            and grounded_exact(draft, evidence)
        )
    except ProviderError:
        return False
