"""Facebook Page and Instagram adapter (Meta Graph API).

Unlike YouTube, Meta pushes messages to us — a WEBHOOK. We run a small web server
(FastAPI), and Meta sends it a POST request for every new message/comment.

  GET  /webhook  — Meta's one-time check: is verify_token correct? (we return the challenge)
  POST /webhook  — events. We verify the X-Hub-Signature-256 signature with the App Secret,
                   so nobody can send fake requests.

Supported: Messenger and Instagram Direct messages (dm), Facebook post comments and
Instagram post comments (comment). Replies are sent with the Page Access Token.
Meta waits only 20 seconds for a response, so we return 200 immediately and run the agent
in the background.
"""
import asyncio
import hashlib
import hmac
import json
import logging

import aiohttp
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse

from ..config import Settings
from ..hub import Hub, Incoming

log = logging.getLogger(__name__)


def valid_signature(body: bytes, header: str, app_secret: str) -> bool:
    expected = "sha256=" + hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header or "")  # compare_digest: protects against timing attacks


def parse_events(data: dict) -> list[Incoming]:
    """Extracts the messages we care about from Meta's webhook JSON."""
    platform = {"page": "facebook", "instagram": "instagram"}.get(data.get("object"))
    if platform is None:
        return []
    result = []
    for entry in data.get("entry", []):
        own_id = entry.get("id")  # id of our page or Instagram account
        # 1) Private messages (Messenger / Instagram Direct)
        for ev in entry.get("messaging", []):
            message = ev.get("message", {})
            if message.get("is_echo") or not message.get("text"):  # sent by us, or an image/sticker
                continue
            sender = ev["sender"]["id"]
            result.append(Incoming(platform, chat_id=sender, text=message["text"], reply_to=sender, user=sender))
        # 2) Comments
        for ch in entry.get("changes", []):
            v = ch.get("value", {})
            if platform == "facebook" and ch.get("field") == "feed" and v.get("item") == "comment" and v.get("verb") == "add":
                cid, text, author = v.get("comment_id"), v.get("message"), v.get("from", {}).get("id")
            elif platform == "instagram" and ch.get("field") == "comments":
                cid, text, author = v.get("id"), v.get("text"), v.get("from", {}).get("id")
            else:
                continue
            if cid and text and author != own_id:  # never reply to our own comment (infinite loop)
                result.append(Incoming(platform, chat_id=cid, text=text, reply_to=cid, kind="comment", user=author or ""))
    return result


class Meta:
    name = "meta"

    def __init__(self, settings: Settings) -> None:
        self.s = settings
        self.graph = f"https://graph.facebook.com/{settings.meta_graph_version}"
        self.http: aiohttp.ClientSession | None = None
        self._tasks: set[asyncio.Task] = set()

    async def send(self, msg: Incoming, text: str) -> None:
        if self.http is None:  # webhook.py mode: no run(), open a session lazily
            self.http = aiohttp.ClientSession()
        token = {"access_token": self.s.meta_page_token}
        if msg.kind == "dm":
            url = f"{self.graph}/me/messages"
            body = {"recipient": {"id": msg.reply_to}, "messaging_type": "RESPONSE",
                    "message": {"text": text[:1000]}}  # Instagram DM limit is ~1000 characters
            kwargs = {"params": token, "json": body}
        else:
            edge = "replies" if msg.platform == "instagram" else "comments"
            url = f"{self.graph}/{msg.reply_to}/{edge}"
            kwargs = {"params": token, "data": {"message": text}}
        async with self.http.post(url, **kwargs) as r:
            if r.status >= 400:
                raise RuntimeError(f"Meta API {r.status}: {(await r.text())[:300]}")

    def app(self, hub: Hub, inline: bool = False) -> FastAPI:
        """inline=True (serverless): handle events before answering Meta, because work left
        running after the response may be frozen. Meta retries if we take longer than ~20 s."""
        api = FastAPI()

        @api.get("/webhook")
        async def verify(request: Request):
            q = request.query_params
            if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == self.s.meta_verify_token:
                return PlainTextResponse(q.get("hub.challenge", ""))
            raise HTTPException(403)

        @api.post("/webhook")
        async def receive(request: Request):
            body = await request.body()
            if not valid_signature(body, request.headers.get("X-Hub-Signature-256", ""), self.s.meta_app_secret):
                raise HTTPException(403)
            for msg in parse_events(json.loads(body)):
                if inline:
                    await hub.handle(self, msg)
                    continue
                task = asyncio.create_task(hub.handle(self, msg))
                self._tasks.add(task)  # keep a reference, otherwise the task may be garbage-collected mid-way
                task.add_done_callback(self._tasks.discard)
            return {"ok": True}

        return api

    async def run(self, hub: Hub) -> None:
        async with aiohttp.ClientSession() as self.http:
            config = uvicorn.Config(self.app(hub), host="0.0.0.0", port=self.s.meta_port, log_level="warning")
            log.info("Meta webhook listening on http://0.0.0.0:%s/webhook", self.s.meta_port)
            await uvicorn.Server(config).serve()
