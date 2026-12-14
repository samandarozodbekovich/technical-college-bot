"""RAG helpers: semantic search and merging of result lists.

EMBEDDING — turning text into a vector of numbers. Texts with similar meaning get
similar vectors: "How much do I have to pay?" and "Tuition fee" end up close even
without a shared word. Closeness = cosine similarity (the dot product of
normalized vectors).

HYBRID search: we merge keyword search (good for exact words, names, numbers)
and embedding search (good for questions phrased in other words) with
RRF (Reciprocal Rank Fusion):
    score(doc) = Σ 1 / (60 + rank)   — over the doc's rank in each list.
We add ranks, not scores: scores from two different methods are not comparable.
"""
import hashlib
import math
import os

from google.genai import types

from .llm import client

DIM = 768  # 768 dimensions instead of 3072: nearly the same quality, 4x less memory

_cache: dict[str, list[float]] = {}  # text hash -> vector (not recomputed while a section is unchanged)


def _model() -> str:
    return os.getenv("EMBEDDING_MODEL", "").strip() or "gemini-embedding-001"


async def _embed(texts: list[str], task: str) -> list[list[float]]:
    response = await client().aio.models.embed_content(
        model=_model(), contents=texts,
        config=types.EmbedContentConfig(task_type=task, output_dimensionality=DIM))
    vectors = []
    for e in response.embeddings:
        norm = math.sqrt(sum(x * x for x in e.values))  # below 3072 dimensions the vectors must be normalized
        vectors.append([x / norm for x in e.values])
    return vectors


async def semantic_rank(query: str, docs: list[str]) -> list[int]:
    """Orders document indexes by semantic closeness to the query."""
    keys = [hashlib.sha1(f"{_model()}:{d}".encode()).hexdigest() for d in docs]
    missing = [i for i, k in enumerate(keys) if k not in _cache]
    if missing:
        for i, v in zip(missing, await _embed([docs[i] for i in missing], "RETRIEVAL_DOCUMENT")):
            _cache[keys[i]] = v
    q = (await _embed([query], "RETRIEVAL_QUERY"))[0]
    scores = [sum(a * b for a, b in zip(q, _cache[k])) for k in keys]
    return sorted(range(len(docs)), key=lambda i: scores[i], reverse=True)


def rrf(*rankings: list[int], k: int = 60) -> list[int]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking):
            scores[doc] = scores.get(doc, 0) + 1 / (k + rank + 1)
    return sorted(scores, key=scores.get, reverse=True)
