"""LangGraph orchestration for draft-only workflows."""

from collections.abc import Callable
from typing import TypedDict
from uuid import UUID

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.modules.ai.foundation import Context, Draft


class State(TypedDict, total=False):
    question: str
    draft: dict
    approved: bool
    status: str


class DraftGraph:
    """One graph instance bound to verified scope; in-memory checkpoints only."""

    def __init__(self, ctx: Context, worker: Callable[[str], Draft]):
        self.ctx = ctx
        sub = StateGraph(State)
        sub.add_node("generate", lambda state: {"draft": worker(state["question"]).model_dump()})
        sub.add_edge(START, "generate")
        sub.add_edge("generate", END)
        graph = StateGraph(State)
        graph.add_node("worker", sub.compile())
        graph.add_node("review", self.review)
        graph.add_node("handoff", lambda _: {"status": "handoff"})
        graph.add_edge(START, "worker")
        graph.add_conditional_edges(
            "worker",
            lambda s: "handoff" if s["draft"]["handoff"] else "review",
            {"handoff": "handoff", "review": "review"},
        )
        graph.add_edge("review", END)
        graph.add_edge("handoff", END)
        self.graph = graph.compile(checkpointer=InMemorySaver())

    @staticmethod
    def review(state: State) -> dict:
        approved = interrupt({"draft": state["draft"], "action": "review_only"})
        return {
            "approved": approved is True,
            "status": "approved" if approved is True else "rejected",
        }

    def config(self, ctx: Context, run_id: UUID) -> dict:
        if ctx != self.ctx:
            raise PermissionError("Graph scope mismatch")
        return {"configurable": {"thread_id": f"{ctx.key}:{run_id}"}, "recursion_limit": 12}

    def start(self, ctx: Context, run_id: UUID, question: str):
        config = self.config(ctx, run_id)
        if self.graph.get_state(config).values:
            raise ValueError("Run already exists")
        return self.graph.invoke({"question": question}, config)

    def resume(self, ctx: Context, run_id: UUID, approved: bool):
        config = self.config(ctx, run_id)
        if not self.graph.get_state(config).interrupts:
            raise ValueError("No pending decision")
        return self.graph.invoke(Command(resume=approved), config)

    def stream(self, ctx: Context, run_id: UUID, question: str):
        config = self.config(ctx, run_id)
        if self.graph.get_state(config).values:
            raise ValueError("Run already exists")
        yield from self.graph.stream({"question": question}, config, stream_mode="updates")
