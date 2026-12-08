import pytest

from app import traces


@pytest.fixture(autouse=True)
def tmp_traces(tmp_path, monkeypatch):
    """Testlar haqiqiy data/traces.jsonl ga yozmasin."""
    path = tmp_path / "traces.jsonl"
    monkeypatch.setattr(traces, "TRACE_PATH", path)
    return path
