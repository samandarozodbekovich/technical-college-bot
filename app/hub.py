"""HUB — platformalar va agent o'rtasidagi markaz.

Har bir platforma (Telegram, YouTube, Instagram...) "adapter" orqali ulanadi.
Adapter faqat ikki ishni biladi:
  run(hub)        — o'z platformasini tinglaydi va har bir yangi xabarni
                    `Incoming` ko'rinishida hub.handle() ga beradi;
  send(msg, text) — tayyor javobni o'z platformasiga yuboradi.
Agent esa platformalar haqida hech narsa bilmaydi: u faqat matn oladi va
matn qaytaradi. Yangi platforma qo'shish = bitta yangi adapter fayli.
"""
import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol

from . import memory
from .agent import AgentError, run_agent

log = logging.getLogger(__name__)


@dataclass
class Incoming:
    """Platformadan kelgan bitta xabar — hamma platformalar uchun bir xil shakl."""
    platform: str    # "telegram", "youtube", "facebook", "instagram"
    chat_id: str     # suhbat kaliti: shu bo'yicha tarix saqlanadi
    text: str
    reply_to: str = ""  # javob qayerga: Telegram chat, izoh (comment) yoki foydalanuvchi id
    kind: str = "dm"    # "dm" (shaxsiy xabar) yoki "comment" (ochiq izoh)


class Platform(Protocol):
    name: str

    async def run(self, hub: "Hub") -> None: ...
    async def send(self, msg: Incoming, text: str) -> None: ...


class Hub:
    def __init__(self, store, model: str) -> None:
        self.store = store
        self.model = model
        self.platforms: dict[str, Platform] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def add(self, platform: Platform) -> None:
        self.platforms[platform.name] = platform

    async def answer(self, msg: Incoming) -> str:
        """Tarixni o'qiydi, agentni yuritadi, tarixni saqlaydi va javob matnini qaytaradi."""
        key = f"{msg.platform}:{msg.chat_id}"
        # Bitta suhbatga ikki xabar birdan kelsa, tarix aralashib ketmasin: navbat (lock).
        async with self._locks.setdefault(key, asyncio.Lock()):
            history = await memory.load_history(self.store, key)
            try:
                reply = await run_agent(history, msg.text, self.model)
            except AgentError as exc:
                return str(exc)  # xato matni tarixga yozilmaydi
            await memory.save_history(self.store, key, history)
            return reply

    async def handle(self, platform: Platform, msg: Incoming) -> None:
        """Adapterlar shuni chaqiradi: javob tayyorlab, platformaga yuboradi."""
        try:
            reply = await self.answer(msg)
            await platform.send(msg, reply)
        except Exception:  # bitta xabardagi xato butun botni to'xtatmasin
            log.exception("%s xabarini qayta ishlashda xato", msg.platform)

    async def run(self) -> None:
        """Hamma ulangan platformalarni bir vaqtda (parallel) ishga tushiradi."""
        await asyncio.gather(*(p.run(self) for p in self.platforms.values()))
