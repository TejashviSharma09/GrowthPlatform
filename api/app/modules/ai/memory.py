"""Bounded scoped memory; no raw customer conversation persistence in preview."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID, uuid4

from app.modules.ai.foundation import Context
from app.modules.ai.retrieval import tokens


@dataclass(frozen=True)
class Memory:
    id: UUID
    kind: Literal["short", "episodic", "semantic"]
    text: str
    expires_at: float


class MemoryStore:
    def __init__(self, capacity: int = 100):
        if not 1 <= capacity <= 1000:
            raise ValueError("Invalid capacity")
        self.capacity = capacity
        self._items: dict[tuple[str, UUID], Memory] = {}

    def remember(
        self,
        ctx: Context,
        kind: Literal["short", "episodic", "semantic"],
        text: str,
        *,
        now: float,
        ttl: int = 600,
    ) -> UUID:
        if kind not in {"short", "episodic", "semantic"} or not 1 <= ttl <= 86400:
            raise ValueError("Invalid retention")
        if not 1 <= len(text) <= 1000:
            raise ValueError("Invalid memory size")
        self.expire(now)
        if len(self._items) >= self.capacity:
            raise ValueError("Memory capacity reached")
        id_ = uuid4()
        self._items[ctx.key, id_] = Memory(id_, kind, text, now + ttl)
        return id_

    def expire(self, now: float) -> None:
        for key, item in list(self._items.items()):
            if item.expires_at <= now:
                del self._items[key]

    def forget(self, ctx: Context, id_: UUID) -> None:
        self._items.pop((ctx.key, id_), None)

    def retrieve(self, ctx: Context, question: str, *, now: float, max_chars: int = 1000):
        if not 0 <= max_chars <= 10000:
            raise ValueError("Invalid context budget")
        self.expire(now)
        query = tokens(question)
        candidates = sorted(
            (
                item
                for (scope, _), item in self._items.items()
                if scope == ctx.key and query & tokens(item.text)
            ),
            key=lambda item: -len(query & tokens(item.text)),
        )
        result = []
        for item in candidates:
            if len(item.text) + 1 <= max_chars:
                result.append(item.text)
                max_chars -= len(item.text) + 1
        return "\n".join(result)


def compress(text: str, max_chars: int) -> str:
    """Deterministic extractive deduplication; no synthetic summary facts."""
    if max_chars < 0:
        raise ValueError("Negative context budget")
    lines = list(dict.fromkeys(line.strip() for line in text.splitlines() if line.strip()))
    result = []
    for line in lines:
        if len(line) + 1 <= max_chars:
            result.append(line)
            max_chars -= len(line) + 1
    return "\n".join(result)
