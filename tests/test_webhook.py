"""The serverless app (index.py -> app/web.py): webhook routes, secrets and persistent FSM state."""
import importlib
import sys

from fastapi.testclient import TestClient


def load_index(monkeypatch):
    for k, v in {"GEMINI_API_KEY": "x", "TELEGRAM_BOT_TOKEN": "1:test", "TELEGRAM_WEBHOOK_SECRET": "s3cret",
                 "MEMORY_URL": "database", "YOUTUBE_REFRESH_TOKEN": "r", "CRON_SECRET": "c"}.items():
        monkeypatch.setenv(k, v)
    import app.web
    return importlib.reload(app.web)


def update(text, update_id=1):
    return {"update_id": update_id, "message": {
        "message_id": update_id, "date": 0, "text": text, "chat": {"id": 55, "type": "private"},
        "from": {"id": 55, "is_bot": False, "first_name": "Ali"}}}


def test_telegram_webhook(monkeypatch):
    index = load_index(monkeypatch)
    sent = []

    async def fake_call(bot, method, request_timeout=None):  # no real Telegram API calls
        sent.append(method)
    monkeypatch.setattr(type(index.telegram.bot), "__call__", fake_call)
    client = TestClient(index.app)

    assert client.post("/telegram", json=update("/start")).status_code == 403  # no secret
    headers = {"X-Telegram-Bot-Api-Secret-Token": "s3cret"}
    assert client.post("/telegram", json=update("/start"), headers=headers).status_code == 200
    assert sent  # the bot answered (language choice)

    # The appeal flow keeps its FSM state in the database (MEMORY_URL=database),
    # so it works even if the next request lands on another instance.
    client.post("/telegram", json=update("✍️ Murojaat qilish", 2), headers=headers)
    key = next(k for k in _kv_keys() if k.startswith("fsm:") and k.endswith(":state"))
    assert key.split(":")[2] == "55"


def test_cron_needs_secret(monkeypatch):
    index = load_index(monkeypatch)
    polled = []

    async def fake_poll(hub):
        polled.append(hub)
    monkeypatch.setattr(index.youtube, "poll_once", fake_poll)
    client = TestClient(index.app)
    assert client.get("/cron/youtube").status_code == 403
    assert client.get("/cron/youtube", headers={"Authorization": "Bearer c"}).status_code == 200
    assert len(polled) == 1
    assert client.get("/health").json()["platforms"] == ["telegram", "youtube"]


def _kv_keys():
    from app.database import db
    from app.database.models import KV

    with db.session() as s:
        return [k for (k,) in s.query(KV.key)]


def test_startup_error_is_shown(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///x.db")
    monkeypatch.delitem(sys.modules, "app.web", raising=False)  # force a fresh start-up
    import index
    client = TestClient(importlib.reload(index).app)
    r = client.get("/health")
    assert r.status_code == 503 and "DATABASE_URL" in r.json()["startup_error"]
