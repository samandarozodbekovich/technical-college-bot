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
import uuid
from dataclasses import asdict, dataclass
from typing import Awaitable, Callable, Protocol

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


AskAdmin = Callable[[str, Incoming, str], Awaitable[None]]


class Hub:
    def __init__(self, store, model: str, needs_approval: frozenset[str] = frozenset()) -> None:
        self.store = store
        self.model = model
        self.platforms: dict[str, Platform] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        # HUMAN-IN-THE-LOOP: shu platformalardagi javoblar avval adminga ko'rsatiladi.
        self.needs_approval = needs_approval
        self.ask_admin: AskAdmin | None = None  # Telegram adapteri ulaydi

    def add(self, platform: Platform) -> None:
        self.platforms[platform.name] = platform

    async def answer(self, msg: Incoming) -> tuple[str, bool]:
        """Tarixni o'qiydi, agentni yuritadi, tarixni saqlaydi.
        (javob_matni, muvaffaqiyatlimi) qaytaradi."""
        key = f"{msg.platform}:{msg.chat_id}"
        # Bitta suhbatga ikki xabar birdan kelsa, tarix aralashib ketmasin: navbat (lock).
        async with self._locks.setdefault(key, asyncio.Lock()):
            history = await memory.load_history(self.store, key)
            try:
                reply = await run_agent(history, msg.text, self.model)
            except AgentError as exc:
                return str(exc), False  # xato matni tarixga yozilmaydi
            await memory.save_history(self.store, key, history)
            return reply, True

    async def handle(self, platform: Platform, msg: Incoming) -> None:
        """Adapterlar shuni chaqiradi: javob tayyorlab, platformaga yuboradi
        (yoki tasdiq kerak bo'lsa, adminga loyiha sifatida jo'natadi)."""
        try:
            reply, ok = await self.answer(msg)
            if not ok and msg.kind == "comment":
                log.warning("%s izohiga javob yozilmadi: %s", msg.platform, reply)
                return  # "limit tugadi" kabi xatoni ochiq izohga yozmaymiz
            if ok and msg.platform in self.needs_approval:
                draft_id = uuid.uuid4().hex[:10]
                await self.store.set(f"draft:{draft_id}", {
                    "platform": platform.name, "msg": asdict(msg), "text": reply})
                await self.ask_admin(draft_id, msg, reply)
                return
            await platform.send(msg, reply)
        except Exception:  # bitta xabardagi xato butun botni to'xtatmasin
            log.exception("%s xabarini qayta ishlashda xato", msg.platform)

    async def decide(self, draft_id: str, approve: bool, text: str | None = None) -> str:
        """Admin qarori. text berilsa, agent javobi o'rniga shu matn yuboriladi."""
        draft = await self.store.get(f"draft:{draft_id}")
        if draft is None:
            return "Bu loyiha topilmadi yoki allaqachon hal qilingan."
        await self.store.delete(f"draft:{draft_id}")  # ikki marta yuborilmasin
        if not approve:
            return "Rad etildi, hech narsa yuborilmadi."
        msg = Incoming(**draft["msg"])
        try:
            await self.platforms[draft["platform"]].send(msg, text or draft["text"])
        except Exception as exc:
            log.exception("Tasdiqlangan javobni yuborib bo'lmadi")
            await self.store.set(f"draft:{draft_id}", draft)  # qayta urinish mumkin bo'lsin
            return f"Yuborishda xato: {str(exc)[:150]}"
        return "Yuborildi" + (" (tahrirlangan matn)." if text else ".")

    async def run(self) -> None:
        """Hamma ulangan platformalarni bir vaqtda (parallel) ishga tushiradi."""
        if self.needs_approval and self.ask_admin is None:
            raise SystemExit("APPROVAL_PLATFORMS uchun Telegram bot va ADMIN_CHAT_ID kerak.")
        await asyncio.gather(*(p.run(self) for p in self.platforms.values()))
