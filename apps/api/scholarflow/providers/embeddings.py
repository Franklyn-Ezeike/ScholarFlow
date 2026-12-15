"""Embedding providers. `hashing` is a deterministic, offline, bag-of-ngrams embedder (no network, no key).
`openai` calls any OpenAI-compatible /embeddings endpoint."""
from __future__ import annotations

import hashlib
import math
from typing import Protocol

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from ..core.config import get_settings
from ..core.errors import ProviderError
from ..core.logging import get_logger
from ..services.textutil import stem, tokenize

log = get_logger()


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def _l2(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class HashingEmbedder:
    """Feature hashing of stemmed unigrams + bigrams with sublinear TF and signed buckets, L2-normalised.

    This is NOT a neural embedding: it captures lexical overlap only (no synonymy). It exists so the whole pipeline
    runs offline/deterministically and for reproducible tests. Use a real embedding model for production quality."""

    name = "hashing-v1"

    def __init__(self, dim: int):
        self.dim = dim

    def _h(self, token: str) -> tuple[int, float]:
        d = hashlib.blake2b(token.encode(), digest_size=8).digest()
        n = int.from_bytes(d, "little")
        return n % self.dim, 1.0 if (n >> 63) & 1 else -1.0

    def embed_one(self, text: str) -> list[float]:
        toks = [stem(t) for t in tokenize(text)]
        feats: dict[str, int] = {}
        for t in toks:
            feats[t] = feats.get(t, 0) + 1
        for a, b in zip(toks, toks[1:], strict=False):
            k = f"{a}_{b}"
            feats[k] = feats.get(k, 0) + 1
        vec = [0.0] * self.dim
        for f, c in feats.items():
            i, sign = self._h(f)
            w = (1.0 + math.log(c)) * (1.0 if "_" not in f else 0.7)
            vec[i] += sign * w
        return _l2(vec)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_one(t) for t in texts]


def _retryable(e: BaseException) -> bool:
    if isinstance(e, httpx.HTTPStatusError):
        return e.response.status_code in (408, 409, 425, 429, 500, 502, 503, 504)
    return isinstance(e, httpx.TransportError)


class OpenAIEmbedder:
    def __init__(self, *, model: str, base_url: str, api_key: str, dim: int, timeout: float = 60.0,
                 transport: httpx.BaseTransport | None = None):
        self.name, self.model, self.dim = f"openai:{model}", model, dim
        self._client = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout, transport=transport,
                                    headers={"Authorization": f"Bearer {api_key}"})

    @retry(retry=retry_if_exception(_retryable), stop=stop_after_attempt(4),
           wait=wait_exponential_jitter(initial=0.5, max=8), reraise=True)
    def _post(self, batch: list[str]) -> list[list[float]]:
        r = self._client.post("/embeddings", json={"model": self.model, "input": batch, "dimensions": self.dim})
        r.raise_for_status()
        data = sorted(r.json()["data"], key=lambda d: d["index"])
        return [d["embedding"] for d in data]

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        try:
            for i in range(0, len(texts), 64):
                batch = [t[:8000] for t in texts[i : i + 64]]
                vecs = self._post(batch)
                for v in vecs:
                    if len(v) != self.dim:
                        raise ProviderError(f"Embedding dimension {len(v)} != configured EMBEDDING_DIM {self.dim}")
                    out.append(_l2(v))
        except httpx.HTTPError as e:
            raise ProviderError(f"Embedding provider request failed: {e}") from e
        return out


_cached: Embedder | None = None


def get_embedder() -> Embedder:
    global _cached
    if _cached is not None:
        return _cached
    s = get_settings()
    if s.embedding_provider == "openai":
        key = s.embedding_api_key or s.llm_api_key
        if not key:
            raise ProviderError("EMBEDDING_PROVIDER=openai requires EMBEDDING_API_KEY or LLM_API_KEY")
        _cached = OpenAIEmbedder(model=s.embedding_model, base_url=s.embedding_base_url or s.llm_base_url,
                                 api_key=key, dim=s.embedding_dim, timeout=s.llm_timeout_s)
    else:
        _cached = HashingEmbedder(s.embedding_dim)
    return _cached


def set_embedder(e: Embedder | None) -> None:
    global _cached
    _cached = e
