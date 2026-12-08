import asyncio
import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.config import load_settings
from app.hub import Incoming
from app.platforms.meta import Meta, parse_events

DM = {"object": "page", "entry": [{"id": "PAGE", "messaging": [
    {"sender": {"id": "U1"}, "message": {"text": "Salom"}},
    {"sender": {"id": "PAGE"}, "message": {"text": "bizniki", "is_echo": True}},
]}]}
FB_COMMENT = {"object": "page", "entry": [{"id": "PAGE", "changes": [
    {"field": "feed", "value": {"item": "comment", "verb": "add", "comment_id": "C1", "message": "Narxi?", "from": {"id": "U2"}}},
    {"field": "feed", "value": {"item": "comment", "verb": "add", "comment_id": "C2", "message": "javob", "from": {"id": "PAGE"}}},
]}]}
IG_COMMENT = {"object": "instagram", "entry": [{"id": "IG", "changes": [
    {"field": "comments", "value": {"id": "IC1", "text": "Manzil?", "from": {"id": "U3"}}},
]}]}


def test_parse_events():
    assert parse_events(DM) == [Incoming("facebook", "U1", "Salom", "U1", user="U1")]
    assert parse_events(FB_COMMENT) == [Incoming("facebook", "C1", "Narxi?", "C1", "comment", "U2")]
    assert parse_events(IG_COMMENT) == [Incoming("instagram", "IC1", "Manzil?", "IC1", "comment", "U3")]


class FakeHub:
    def __init__(self):
        self.got = []

    async def handle(self, platform, msg):
        self.got.append(msg)


def test_webhook(monkeypatch):
    for k, v in {"GEMINI_API_KEY": "x", "META_APP_SECRET": "sir", "META_VERIFY_TOKEN": "vt"}.items():
        monkeypatch.setenv(k, v)
    hub = FakeHub()
    client = TestClient(Meta(load_settings()).app(hub))

    ok = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "vt", "hub.challenge": "42"})
    assert ok.text == "42"
    assert client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "xato"}).status_code == 403

    body = json.dumps(IG_COMMENT).encode()
    sig = "sha256=" + hmac.new(b"sir", body, hashlib.sha256).hexdigest()
    assert client.post("/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=soxta"}).status_code == 403
    assert client.post("/webhook", content=body, headers={"X-Hub-Signature-256": sig}).status_code == 200
    assert [m.chat_id for m in hub.got] == ["IC1"]


def test_send_urls(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    meta = Meta(load_settings())
    calls = []

    class Resp:
        status = 200
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass

    class Http:
        def post(self, url, **kw):
            calls.append((url.split("/", 4)[-1], kw.get("json") or kw.get("data")))
            return Resp()

    meta.http = Http()
    asyncio.run(meta.send(Incoming("instagram", "U", "q", "U"), "dm javob"))
    asyncio.run(meta.send(Incoming("instagram", "IC1", "q", "IC1", "comment"), "ig javob"))
    asyncio.run(meta.send(Incoming("facebook", "C1", "q", "C1", "comment"), "fb javob"))
    assert calls[0][0] == "me/messages" and calls[0][1]["recipient"] == {"id": "U"}
    assert calls[1] == ("IC1/replies", {"message": "ig javob"})
    assert calls[2] == ("C1/comments", {"message": "fb javob"})
