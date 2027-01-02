"""Scoped caches, circuit breaking, budgets and sanitized OTel spans."""

import time
from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from threading import Lock

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter
from opentelemetry.sdk.trace.sampling import ALWAYS_ON

from app.modules.ai.foundation import Completion, Context, Draft, Provider, ProviderError, Usage
from app.modules.ai.retrieval import tokens


@dataclass(frozen=True)
class CacheEntry:
    scope: str
    version: str
    question: str
    draft: Draft
    expires: float


class SemanticCache:
    """Synthetic FAQ only; never cache transactional pricing or availability."""

    def __init__(self):
        self.entries: list[CacheEntry] = []

    def put(
        self,
        ctx: Context,
        version: str,
        question: str,
        draft: Draft,
        now: float,
        *,
        safe_faq: bool = False,
    ):
        if safe_faq and not draft.handoff and len(question) <= 1000:
            self.entries = [e for e in self.entries if e.expires > now][-99:]
            self.entries.append(
                CacheEntry(ctx.key, version, question, draft.model_copy(deep=True), now + 60)
            )

    def get(
        self, ctx: Context, version: str, question: str, now: float, *, safe_faq: bool = False
    ) -> Draft | None:
        if not safe_faq:
            return None
        q = tokens(question)
        # Exact token set: conservative similarity; avoid conflating negation.
        for entry in reversed(self.entries):
            if (
                entry.scope == ctx.key
                and entry.version == version
                and entry.expires > now
                and q
                and question.casefold().strip() == entry.question.casefold().strip()
            ):
                return entry.draft.model_copy(deep=True)
        return None


@dataclass(frozen=True)
class Tariff:
    input_per_million: Decimal
    output_per_million: Decimal

    def cost(self, usage: Usage) -> Decimal:
        return (
            self.input_per_million * usage.input_tokens
            + self.output_per_million * usage.output_tokens
        ) / Decimal(1_000_000)


class ResilientProvider:
    """In-process provider rate limit + circuit breaker. Never distributed quota."""

    def __init__(
        self, provider: Provider, *, per_minute: int = 10, threshold: int = 3, cooldown: float = 30
    ):
        if min(per_minute, threshold, cooldown) <= 0:
            raise ValueError("Invalid policy")
        self.provider = provider
        self.name, self.model = provider.name, provider.model
        self.per_minute, self.threshold, self.cooldown = per_minute, threshold, cooldown
        self.calls: deque[float] = deque()
        self.failures = 0
        self.open_until = 0.0
        self.lock = Lock()

    def generate(self, system: str, question: str, max_tokens: int) -> Completion:
        now = time.monotonic()
        with self.lock:
            while self.calls and self.calls[0] <= now - 60:
                self.calls.popleft()
            if now < self.open_until or len(self.calls) >= self.per_minute:
                raise ProviderError("Provider temporarily unavailable")
            self.calls.append(now)
        try:
            result = self.provider.generate(system, question, max_tokens)
        except ProviderError:
            with self.lock:
                self.failures += 1
                if self.failures >= self.threshold:
                    self.open_until = time.monotonic() + self.cooldown
            raise
        with self.lock:
            self.failures = 0
        return result


class Telemetry:
    """Local tracer provider; exporter supplied explicitly by operator."""

    def __init__(self, exporter: SpanExporter):
        self.provider = TracerProvider(
            sampler=ALWAYS_ON, resource=Resource({"service.name": "growth-ai-preview"})
        )
        self.provider.add_span_processor(SimpleSpanProcessor(exporter))
        self.tracer = self.provider.get_tracer("growth.ai.preview", "1")

    def record(self, usage: Usage, prompt_version: str, *, accepted: bool):
        with self.tracer.start_as_current_span("ai.completion") as span:
            # No question, raw prompt, credentials, customer identifiers or source payload.
            span.set_attributes(
                {
                    "ai.provider": usage.provider,
                    "ai.model": usage.model,
                    "ai.prompt.version": prompt_version,
                    "ai.input_tokens": usage.input_tokens,
                    "ai.output_tokens": usage.output_tokens,
                    "ai.latency_ms": usage.milliseconds,
                    "ai.accepted": accepted,
                }
            )

    def close(self):
        self.provider.shutdown()
