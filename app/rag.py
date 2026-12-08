"""RAG yordamchilari: ma'no bo'yicha (semantic) qidiruv va natijalarni birlashtirish.

EMBEDDING — matnni sonlar vektoriga aylantirish. Ma'nosi yaqin matnlarning
vektorlari ham yaqin bo'ladi: "Qancha pul to'lash kerak?" va "To'lov-kontrakt"
umumiy so'zi bo'lmasa ham yaqin chiqadi. Yaqinlik = kosinus o'xshashlik
(normallangan vektorlarning skalyar ko'paytmasi).

HYBRID qidiruv: kalit so'z qidiruvi (aniq so'zlar, nomlar, raqamlar uchun yaxshi)
va embedding qidiruvi (boshqa so'zlar bilan berilgan savollar uchun yaxshi)
natijalarini RRF (Reciprocal Rank Fusion) bilan birlashtiramiz:
    ball(hujjat) = Σ 1 / (60 + o'rni)   — har bir ro'yxatdagi o'rni bo'yicha.
Ballarni emas, o'rinlarni qo'shamiz: ikki xil usulning ballari solishtirib bo'lmaydi.
"""
import hashlib
import math
import os

from google.genai import types

from .llm import client

DIM = 768  # 3072 o'rniga 768 o'lcham: sifat deyarli bir xil, xotira 4 baravar kam

_cache: dict[str, list[float]] = {}  # matn xeshi -> vektor (bo'lim o'zgarmasa qayta hisoblanmaydi)


def _model() -> str:
    return os.getenv("EMBEDDING_MODEL", "").strip() or "gemini-embedding-001"


async def _embed(texts: list[str], task: str) -> list[list[float]]:
    response = await client().aio.models.embed_content(
        model=_model(), contents=texts,
        config=types.EmbedContentConfig(task_type=task, output_dimensionality=DIM))
    vectors = []
    for e in response.embeddings:
        norm = math.sqrt(sum(x * x for x in e.values))  # 3072 dan kichik o'lchamda normallash kerak
        vectors.append([x / norm for x in e.values])
    return vectors


async def semantic_rank(query: str, docs: list[str]) -> list[int]:
    """Hujjat indekslarini so'rovga ma'no jihatdan yaqinligi bo'yicha tartiblaydi."""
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
