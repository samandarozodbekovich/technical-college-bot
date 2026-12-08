"""Facebook sahifasi va Instagram (Meta Graph API) adapteri.

YouTube'dan farqli, Meta o'zi xabar yuboradi — WEBHOOK. Biz kichik veb-server
(FastAPI) ko'taramiz, Meta har bir yangi xabar/izohda unga POST so'rov yuboradi.

  GET  /webhook  — Meta bir marta tekshiradi: verify_token to'g'rimi? (challenge qaytaramiz)
  POST /webhook  — hodisalar. X-Hub-Signature-256 imzosini App Secret bilan tekshiramiz:
                   shunda soxta so'rov yubora olmaydi.

Qo'llab-quvvatlanadi: Messenger va Instagram Direct xabarlari (dm), Facebook post
izohlari va Instagram post izohlari (comment). Javob Page Access Token bilan yuboriladi.
Meta javobni 20 soniyada kutadi, shuning uchun darhol 200 qaytarib, agentni fonda yuritamiz.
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
    return hmac.compare_digest(expected, header or "")  # compare_digest: vaqt bo'yicha hujumdan himoya


def parse_events(data: dict) -> list[Incoming]:
    """Meta webhook JSON'idan bizga kerakli xabarlarni ajratadi."""
    platform = {"page": "facebook", "instagram": "instagram"}.get(data.get("object"))
    if platform is None:
        return []
    result = []
    for entry in data.get("entry", []):
        own_id = entry.get("id")  # sahifa yoki Instagram akkauntimizning id'si
        # 1) Shaxsiy xabarlar (Messenger / Instagram Direct)
        for ev in entry.get("messaging", []):
            message = ev.get("message", {})
            if message.get("is_echo") or not message.get("text"):  # o'zimiz yuborgan yoki rasm/stiker
                continue
            sender = ev["sender"]["id"]
            result.append(Incoming(platform, chat_id=sender, text=message["text"], reply_to=sender, user=sender))
        # 2) Izohlar
        for ch in entry.get("changes", []):
            v = ch.get("value", {})
            if platform == "facebook" and ch.get("field") == "feed" and v.get("item") == "comment" and v.get("verb") == "add":
                cid, text, author = v.get("comment_id"), v.get("message"), v.get("from", {}).get("id")
            elif platform == "instagram" and ch.get("field") == "comments":
                cid, text, author = v.get("id"), v.get("text"), v.get("from", {}).get("id")
            else:
                continue
            if cid and text and author != own_id:  # o'z izohimizga javob yozib, cheksiz siklga tushmaymiz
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
        token = {"access_token": self.s.meta_page_token}
        if msg.kind == "dm":
            url = f"{self.graph}/me/messages"
            body = {"recipient": {"id": msg.reply_to}, "messaging_type": "RESPONSE",
                    "message": {"text": text[:1000]}}  # Instagram DM chegarasi ~1000 belgi
            kwargs = {"params": token, "json": body}
        else:
            edge = "replies" if msg.platform == "instagram" else "comments"
            url = f"{self.graph}/{msg.reply_to}/{edge}"
            kwargs = {"params": token, "data": {"message": text}}
        async with self.http.post(url, **kwargs) as r:
            if r.status >= 400:
                raise RuntimeError(f"Meta API {r.status}: {(await r.text())[:300]}")

    def app(self, hub: Hub) -> FastAPI:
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
                task = asyncio.create_task(hub.handle(self, msg))
                self._tasks.add(task)  # havola saqlaymiz, aks holda vazifa yarim yo'lda yo'qolishi mumkin
                task.add_done_callback(self._tasks.discard)
            return {"ok": True}

        return api

    async def run(self, hub: Hub) -> None:
        async with aiohttp.ClientSession() as self.http:
            config = uvicorn.Config(self.app(hub), host="0.0.0.0", port=self.s.meta_port, log_level="warning")
            log.info("Meta webhook tinglanmoqda: http://0.0.0.0:%s/webhook", self.s.meta_port)
            await uvicorn.Server(config).serve()
