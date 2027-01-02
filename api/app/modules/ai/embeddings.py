"""Explicit OpenAI embedding lab; no app settings or routes instantiate it."""

import hashlib
import math

import httpx

from app.modules.ai.foundation import Context, ProviderError


class OpenAIEmbedder:
    def __init__(
        self,
        key: str,
        model: str,
        dimension: int,
        *,
        enabled: bool = False,
        transport: httpx.BaseTransport | None = None,
    ):
        if not enabled or not key or not model or not 1 <= dimension <= 4096:
            raise ValueError("Explicit synthetic lab configuration required")
        self.dimension = dimension
        self.version = f"openai:{model}:{dimension}:v1"
        self.model = model
        self.cache: dict[str, list[float]] = {}
        self.client = httpx.Client(
            transport=transport,
            timeout=10,
            follow_redirects=False,
            trust_env=False,
            headers={"Authorization": f"Bearer {key}"},
        )

    def embed(self, ctx: Context, text: str) -> list[float]:
        if not 1 <= len(text) <= 8000:
            raise ValueError("Invalid embedding input")
        key = hashlib.sha256(f"{ctx.key}:{self.version}:{text}".encode()).hexdigest()
        if key not in self.cache:
            try:
                response = self.client.post(
                    "https://api.openai.com/v1/embeddings",
                    json={"model": self.model, "input": text, "dimensions": self.dimension},
                )
                response.raise_for_status()
                v = [float(x) for x in response.json()["data"][0]["embedding"]]
                if len(v) != self.dimension or not all(math.isfinite(x) for x in v):
                    raise ValueError
            except (httpx.HTTPError, KeyError, ValueError, IndexError, TypeError):
                raise ProviderError("Embedding unavailable") from None
            if len(self.cache) >= 512:
                self.cache.clear()
            self.cache[key] = v
        return self.cache[key].copy()

    def close(self):
        self.client.close()
