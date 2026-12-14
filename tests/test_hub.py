"""Hub and memory tests. No Gemini requests (run_agent is faked).
The Redis/Postgres tests run only when TEST_REDIS_URL / TEST_POSTGRES_URL are set.
Test messages are in Uzbek, like the bot's real users."""
import asyncio
import json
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
    # Writes to the history like the real agent, including a bytes "thought signature".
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
    assert history[1].parts[0].thought_signature == b"\x00\xff"  # the bytes survived


def test_approval_flow(monkeypatch):
    monkeypatch.setattr(hub_module, "run_agent", fake_agent)

    async def scenario():
        hub, platform = Hub(memory.MemoryStore(), "m", needs_approval=frozenset({"fake"})), FakePlatform()
        hub.add(platform)
        asked = []

        async def ask_admin(draft_id, msg, text, escalation):
            asked.append(draft_id)
        hub.ask_admin = ask_admin

        await hub.handle(platform, Incoming("fake", "c1", "narxi?", "c1", "comment"))
        await hub.handle(platform, Incoming("fake", "c2", "manzil?", "c2", "comment"))
        assert platform.sent == []  # nothing is sent until the admin approves
        assert await hub.decide(asked[0], approve=True) == "Yuborildi."
        assert (await hub.decide(asked[0], approve=True)).startswith("Bu loyiha topilmadi")  # gone the second time
        await hub.decide(asked[1], approve=True, text="Tahrirlangan javob")
        return platform.sent

    assert asyncio.run(scenario()) == [("c1", "javob: narxi?"), ("c2", "Tahrirlangan javob")]


def test_escalation_and_traces(monkeypatch, tmp_traces):
    async def escalating_agent(history, text, model):
        history.append(types.Content(role="user", parts=[types.Part.from_text(text=text)]))
        history.append(types.Content(role="model", parts=[types.Part.from_function_call(
            name="escalate_to_human", args={"summary": "Shikoyat: hujjat qabul qilinmadi"})]))
        history.append(types.Content(role="model", parts=[types.Part.from_text(text="Xodim javob beradi.")]))
        return "Xodim javob beradi."
    monkeypatch.setattr(hub_module, "run_agent", escalating_agent)

    async def scenario():
        hub, platform = Hub(memory.MemoryStore(), "m"), FakePlatform()
        hub.add(platform)
        asked = []

        async def ask_admin(draft_id, msg, text, escalation):
            asked.append((draft_id, escalation))
        hub.ask_admin = ask_admin
        await hub.handle(platform, Incoming("fake", "u1", "Operator kerak!", "u1"))
        draft_id = asked[0][0]
        assert (await hub.decide(draft_id, approve=True)).startswith("Javob matni yo'q")  # needs a reply, not a button
        assert await hub.decide(draft_id, approve=True, text="Salom, men adminman") == "Yuborildi (tahrirlangan matn)."
        return platform.sent, asked

    sent, asked = asyncio.run(scenario())
    assert asked[0][1] == "Shikoyat: hujjat qabul qilinmadi"
    assert sent == [("u1", "Xodim javob beradi."), ("u1", "Salom, men adminman")]  # the agent's reply is sent right away
    rows = [json.loads(line) for line in tmp_traces.read_text(encoding="utf-8").splitlines()]
    assert [r["event"] for r in rows] == ["answer", "decision"]
    assert rows[0]["tools"][0]["name"] == "escalate_to_human"


def test_rate_limit(monkeypatch):
    monkeypatch.setattr(hub_module, "run_agent", fake_agent)

    async def scenario():
        hub, platform = Hub(memory.MemoryStore(), "m", rate_limit=2), FakePlatform()
        for i in range(4):
            await hub.handle(platform, Incoming("fake", f"c{i}", "spam", f"c{i}", "comment", user="bot1"))
        await hub.handle(platform, Incoming("fake", "c9", "savol", "c9", "comment", user="odam"))
        return platform.sent

    assert [r for r, _ in asyncio.run(scenario())] == ["c0", "c1", "c9"]


def test_triage_skips_non_questions(monkeypatch):
    from app import triage
    monkeypatch.setattr(hub_module, "run_agent", fake_agent)

    async def fake_classify(text, model):
        return "spam" if "pul" in text else "question"
    monkeypatch.setattr(triage, "classify", fake_classify)

    async def scenario():
        hub, platform = Hub(memory.MemoryStore(), "m"), FakePlatform()
        await hub.handle(platform, Incoming("fake", "c1", "Tez pul ishlang!", "c1", "comment"))
        await hub.handle(platform, Incoming("fake", "c2", "Qabul qachon?", "c2", "comment"))
        await hub.handle(platform, Incoming("fake", "d1", "pul haqida savol", "d1"))  # DMs are not classified
        return platform.sent

    assert [r for r, _ in asyncio.run(scenario())] == ["c2", "d1"]


def test_admin_text_goes_into_history(monkeypatch):
    monkeypatch.setattr(hub_module, "run_agent", fake_agent)

    async def scenario():
        store = memory.MemoryStore()
        hub, platform = Hub(store, "m", needs_approval=frozenset({"fake"})), FakePlatform()
        hub.add(platform)
        asked = []

        async def ask_admin(draft_id, msg, text, escalation):
            asked.append(draft_id)
        hub.ask_admin = ask_admin
        await hub.handle(platform, Incoming("fake", "c1", "narxi?", "c1", "comment"))
        await hub.decide(asked[0], approve=True, text="Narx: 5 mln so'm")
        history = await memory.load_history(store, "fake:c1")
        return history[-1].parts[0].text

    assert asyncio.run(scenario()) == "Narx: 5 mln so'm"  # the agent now "remembers" the text that was actually sent
