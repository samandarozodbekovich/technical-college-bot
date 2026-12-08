import asyncio

from app import rag, tools


def test_rrf_merges_rankings():
    # 2 ikkala ro'yxatda ham yuqorida -> birinchi; 0 faqat birida birinchi
    assert rag.rrf([0, 2, 1], [2, 1]) == [2, 0, 1]


def test_search_falls_back_to_keywords(monkeypatch):
    async def broken(query, docs):
        raise RuntimeError("embedding API ishlamayapti")
    monkeypatch.setattr(rag, "semantic_rank", broken)
    monkeypatch.setattr(tools, "_load_sections", lambda: [("Ish vaqti", "08:00-17:00"), ("Manzil", "Zarafshon")])
    assert asyncio.run(tools.search_knowledge("ish vaqtingiz")).startswith("## Ish vaqti")


def test_search_uses_semantic(monkeypatch):
    async def fake_semantic(query, docs):
        return [1, 0]  # "Manzil" ma'no jihatdan yaqinroq
    monkeypatch.setattr(rag, "semantic_rank", fake_semantic)
    monkeypatch.setattr(tools, "_load_sections", lambda: [("Ish vaqti", "08:00-17:00"), ("Manzil", "Zarafshon")])
    assert asyncio.run(tools.search_knowledge("qayerdasizlar")).startswith("## Manzil")
