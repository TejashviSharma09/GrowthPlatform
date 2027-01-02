"""Synthetic approved-source RAG. Dense + lexical RRF with authoritative recheck."""

import hashlib
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient, models

from app.modules.ai.foundation import Context, Draft


def tokens(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", text.casefold()))


class Embedder(Protocol):
    version: str
    dimension: int

    def embed(self, ctx: Context, text: str) -> list[float]: ...


class HashEmbedder:
    """Deterministic fake embeddings: no claim of learned semantics."""

    version = "hash-v1-64"
    dimension = 64

    def __init__(self):
        self.cache: dict[str, list[float]] = {}

    def embed(self, ctx: Context, text: str) -> list[float]:
        key = hashlib.sha256(f"{ctx.key}:{self.version}:{text}".encode()).hexdigest()
        if key not in self.cache:
            v = [0.0] * self.dimension
            for token in tokens(text):
                v[int(hashlib.sha256(token.encode()).hexdigest(), 16) % len(v)] += 1
            norm = math.sqrt(sum(x * x for x in v)) or 1
            if len(self.cache) >= 512:
                self.cache.clear()
            self.cache[key] = [x / norm for x in v]
        return self.cache[key].copy()


@dataclass(frozen=True)
class Source:
    id: str
    revision: int
    title: str
    text: str
    language: str = "en"
    approved: bool = True
    expires: datetime | None = None

    def valid(self, now: datetime) -> bool:
        return self.approved and (self.expires is None or self.expires > now)


@dataclass(frozen=True)
class Chunk:
    id: str
    parent: str
    text: str
    source: Source


def chunks(source: Source) -> list[Chunk]:
    # Parent is the source section; children overlap by 20 tokens.
    words = source.text.split()[:2000]
    return [
        Chunk(f"{source.id}:{source.revision}:{i}", source.id, " ".join(words[i : i + 100]), source)
        for i in range(0, len(words), 80)
    ]


def rewrite(question: str) -> list[str]:
    question = " ".join(question.casefold().split())[:1000]
    parts = re.split(r"\band\b|\?|;", question)
    return list(dict.fromkeys([question, *(x.strip() for x in parts if x.strip())]))[:4]


class Index:
    collection = "growth_preview_v1"

    def __init__(self, client: QdrantClient | None = None, embedder: Embedder | None = None):
        self.client = client or QdrantClient(":memory:")
        self.embedder = embedder or HashEmbedder()
        version = hashlib.sha256(self.embedder.version.encode()).hexdigest()[:12]
        self.collection = f"growth_preview_{version}"
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                self.collection,
                vectors_config=models.VectorParams(
                    size=self.embedder.dimension, distance=models.Distance.COSINE
                ),
            )
        self.authority: dict[tuple[str, str], Chunk] = {}

    @staticmethod
    def scope_filter(ctx: Context):
        return models.Filter(
            must=[
                models.FieldCondition(key="scope", match=models.MatchValue(value=ctx.key)),
            ]
        )

    def replace(self, ctx: Context, source: Source):
        self.delete(ctx, source.id)
        if not source.valid(datetime.now(UTC)):
            return
        for chunk in chunks(source):
            point = str(uuid5(NAMESPACE_URL, f"{ctx.key}:{chunk.id}"))
            self.authority[ctx.key, point] = chunk
            self.client.upsert(
                self.collection,
                points=[
                    models.PointStruct(
                        id=point,
                        vector=self.embedder.embed(ctx, chunk.text),
                        payload={
                            "scope": ctx.key,
                            "source": source.id,
                            "revision": source.revision,
                            "language": source.language,
                        },
                    )
                ],
            )

    def delete(self, ctx: Context, source_id: str):
        # Authority blocks reads before index deletion.
        for key, chunk in list(self.authority.items()):
            if key[0] == ctx.key and chunk.source.id == source_id:
                del self.authority[key]
        scope = self.scope_filter(ctx)
        scope.must.append(
            models.FieldCondition(key="source", match=models.MatchValue(value=source_id))
        )
        self.client.delete(self.collection, models.FilterSelector(filter=scope))

    def search(
        self, ctx: Context, question: str, *, language: str = "en", limit: int = 5
    ) -> list[Chunk]:
        if not 1 <= limit <= 10:
            raise ValueError("Invalid limit")
        now = datetime.now(UTC)
        eligible = {
            point: c
            for (scope, point), c in self.authority.items()
            if scope == ctx.key and c.source.valid(now) and c.source.language == language
        }
        scores: dict[str, float] = {}
        for query in rewrite(question):
            q = tokens(query)
            scope = self.scope_filter(ctx)
            scope.must.append(
                models.FieldCondition(key="language", match=models.MatchValue(value=language))
            )
            dense = self.client.query_points(
                self.collection, query=self.embedder.embed(ctx, query), query_filter=scope, limit=20
            ).points
            lexical = sorted(eligible, key=lambda p: -len(q & tokens(eligible[p].text)))
            for ranked in ([str(p.id) for p in dense], lexical[:20]):
                for rank, point in enumerate(ranked, 1):
                    if point in eligible and q & tokens(eligible[point].text):
                        scores[point] = scores.get(point, 0) + 1 / (60 + rank)
        # Rerank by exact query coverage before RRF score.
        q = tokens(question)
        order = sorted(scores, key=lambda p: (-len(q & tokens(eligible[p].text)), -scores[p], p))
        return [eligible[p] for p in order[:limit]]

    def close(self):
        self.client.close()


def grounded(index: Index, ctx: Context, question: str) -> Draft:
    found = index.search(ctx, question, limit=2)
    if not found:
        return Draft(answer="Please ask staff to confirm.", citations=[], handoff=True)
    return Draft(answer=found[0].text[:2000], citations=[found[0].id], handoff=False)
