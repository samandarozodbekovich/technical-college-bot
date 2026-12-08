import pytest

from app import traces


@pytest.fixture(autouse=True)
def tmp_traces(tmp_path, monkeypatch):
    """Testlar haqiqiy data/traces.jsonl ga yozmasin."""
    path = tmp_path / "traces.jsonl"
    monkeypatch.setattr(traces, "TRACE_PATH", path)
    return path


@pytest.fixture(autouse=True)
def no_triage(monkeypatch):
    """Testlarda Gemini'ga murojaat yo'q: hamma izoh "question" deb hisoblanadi."""
    from app import triage

    async def always_question(text, model):
        return "question"
    monkeypatch.setattr(triage, "classify", always_question)
