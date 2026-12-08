"""Hub va xotira testlari. Gemini'ga so'rov yubormaydi (run_agent soxta).
Redis/Postgres testi faqat TEST_REDIS_URL / TEST_POSTGRES_URL berilsa ishlaydi."""
import asyncio
import os

import pytest
from google.genai import types

from app import hub as hub_module
from app import memory
from app.hub import Hub, Incoming


class FakePlatform:
    name = "fake"

    def __init__(self):
        self.sent = []

    async def send(self, msg, text):
        self.sent.append((msg.reply_to, text))


async def fake_agent(history, text, model):
    # Haqiqiy agent kabi tarixga yozadi; ichida baytli "thought signature" ham bor.
    history.append(types.Content(role="user", parts=[types.Part.from_text(text=text)]))
    history.append(types.Content(role="model", parts=[types.Part(text=f"javob: {text}", thought_signature=b"\x00\xff")]))
    return f"javob: {text}"


def stores():
    yield memory.MemoryStore()
    if os.getenv("TEST_REDIS_URL"):
        yield memory.RedisStore(os.environ["TEST_REDIS_URL"])
    if os.getenv("TEST_POSTGRES_URL"):
        yield memory.PostgresStore(os.environ["TEST_POSTGRES_URL"])


@pytest.mark.parametrize("store", list(stores()), ids=lambda s: type(s).__name__)
def test_history_survives_store(store, monkeypatch):
    monkeypatch.setattr(hub_module, "run_agent", fake_agent)

    async def scenario():
        hub, platform = Hub(store, "m"), FakePlatform()
        await memory.reset_history(store, "fake:1")
        await hub.handle(platform, Incoming("fake", chat_id="1", text="salom", reply_to="1"))
        await hub.handle(platform, Incoming("fake", chat_id="1", text="qalaysiz", reply_to="1"))
        history = await memory.load_history(store, "fake:1")
        await memory.reset_history(store, "fake:1")
        return platform.sent, history

    sent, history = asyncio.run(scenario())
    assert sent == [("1", "javob: salom"), ("1", "javob: qalaysiz")]
    assert len(history) == 4
    assert history[1].parts[0].thought_signature == b"\x00\xff"  # baytlar buzilmadi


def test_approval_flow(monkeypatch):
    monkeypatch.setattr(hub_module, "run_agent", fake_agent)

    async def scenario():
        hub, platform = Hub(memory.MemoryStore(), "m", needs_approval=frozenset({"fake"})), FakePlatform()
        hub.add(platform)
        asked = []

        async def ask_admin(draft_id, msg, text):
            asked.append(draft_id)
        hub.ask_admin = ask_admin

        await hub.handle(platform, Incoming("fake", "c1", "narxi?", "c1", "comment"))
        await hub.handle(platform, Incoming("fake", "c2", "manzil?", "c2", "comment"))
        assert platform.sent == []  # admin tasdiqlamaguncha hech narsa ketmaydi
        assert await hub.decide(asked[0], approve=True) == "Yuborildi."
        assert (await hub.decide(asked[0], approve=True)).startswith("Bu loyiha topilmadi")  # ikkinchi marta yo'q
        await hub.decide(asked[1], approve=True, text="Tahrirlangan javob")
        return platform.sent

    assert asyncio.run(scenario()) == [("c1", "javob: narxi?"), ("c2", "Tahrirlangan javob")]
