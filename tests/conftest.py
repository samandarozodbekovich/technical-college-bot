import os
import tempfile
from pathlib import Path

import pytest

# Tests must not touch the real data/bot.db: use a temporary file. An in-memory DB (sqlite://)
# won't work, because aiogram runs filters in another thread and an in-memory DB is per-thread.
os.environ["DATABASE_URL"] = f"sqlite:///{(Path(tempfile.mkdtemp()) / 'test.db').as_posix()}"

from app import traces


@pytest.fixture(autouse=True)
def tmp_traces(tmp_path, monkeypatch):
    """Tests must not write to the real data/traces.jsonl."""
    path = tmp_path / "traces.jsonl"
    monkeypatch.setattr(traces, "TRACE_PATH", path)
    return path


@pytest.fixture(autouse=True)
def no_triage(monkeypatch):
    """No Gemini calls in tests: every comment counts as a "question"."""
    from app import triage

    async def always_question(text, model):
        return "question"
    monkeypatch.setattr(triage, "classify", always_question)
