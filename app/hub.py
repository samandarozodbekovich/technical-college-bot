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
import time
import uuid
from collections import defaultdict, deque
from dataclasses import asdict, dataclass
from typing import Awaitable, Callable, Protocol

from google.genai import types

from . import memory, traces, triage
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
    user: str = ""      # yozgan odamning id'si (spam cheklovi uchun)


class Platform(Protocol):
    name: str

    async def run(self, hub: "Hub") -> None: ...
    async def send(self, msg: Incoming, text: str) -> None: ...


# ask_admin(draft_id, msg, text, escalation): adminga loyiha yoki "odam kerak" xabari
AskAdmin = Callable[[str, Incoming, str, str | None], Awaitable[None]]


class Hub:
    def __init__(self, store, model: str, needs_approval: frozenset[str] = frozenset(),
                 rate_limit: int = 6) -> None:
        self.store = store
        self.model = model
        self.platforms: dict[str, Platform] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        # Spam cheklovi: bitta odamdan daqiqasiga rate_limit tadan ortiq xabar agentga bormaydi
        # (har bir xabar Gemini kvotasini sarflaydi).
        self.rate_limit = rate_limit
        self._recent: dict[str, deque] = defaultdict(deque)
        # HUMAN-IN-THE-LOOP: shu platformalardagi javoblar avval adminga ko'rsatiladi.
        self.needs_approval = needs_approval
        self.ask_admin: AskAdmin | None = None  # Telegram adapteri ulaydi

    def add(self, platform: Platform) -> None:
        self.platforms[platform.name] = platform

    def _too_fast(self, msg: Incoming) -> bool:
        """Sirpanuvchi oyna (sliding window): oxirgi 60 soniyadagi xabarlarni sanaydi."""
        q, now = self._recent[f"{msg.platform}:{msg.user or msg.chat_id}"], time.monotonic()
        while q and now - q[0] > 60:
            q.popleft()
        q.append(now)
        return len(q) > self.rate_limit

    async def answer(self, msg: Incoming) -> tuple[str, bool, list[dict]]:
        """Tarixni o'qiydi, agentni yuritadi, tarixni saqlaydi.
        (javob_matni, muvaffaqiyatlimi, chaqirilgan_toollar) qaytaradi."""
        key = f"{msg.platform}:{msg.chat_id}"
        # Bitta suhbatga ikki xabar birdan kelsa, tarix aralashib ketmasin: navbat (lock).
        async with self._locks.setdefault(key, asyncio.Lock()):
            history = await memory.load_history(self.store, key)
            start = len(history)
            try:
                reply = await run_agent(history, msg.text, self.model)
            except AgentError as exc:
                return str(exc), False, []  # xato matni tarixga yozilmaydi
            await memory.save_history(self.store, key, history)
            return reply, True, traces.tool_calls(history[start:])

    async def handle(self, platform: Platform, msg: Incoming) -> None:
        """Adapterlar shuni chaqiradi: javob tayyorlab, platformaga yuboradi
        (yoki tasdiq kerak bo'lsa, adminga loyiha sifatida jo'natadi)."""
        try:
            if self._too_fast(msg):
                log.warning("%s: %s juda tez yozmoqda, xabar o'tkazib yuborildi", msg.platform, msg.user or msg.chat_id)
                traces.write("rate_limited", platform=msg.platform, chat_id=msg.chat_id, user=msg.user)
                return
            if msg.kind == "comment":  # ochiq izohlar avval tasniflanadi (routing)
                label = await triage.classify(msg.text, self.model)
                if label != "question":
                    log.info("%s izohi o'tkazib yuborildi: %s", msg.platform, label)
                    traces.write("skipped", platform=msg.platform, chat_id=msg.chat_id, label=label, question=msg.text)
                    return
            started = time.monotonic()
            reply, ok, tools = await self.answer(msg)
            draft_id = uuid.uuid4().hex[:10]
            traces.write("answer", draft_id=draft_id, platform=msg.platform, kind=msg.kind,
                         chat_id=msg.chat_id, question=msg.text, answer=reply, ok=ok, tools=tools,
                         ms=int((time.monotonic() - started) * 1000))
            if not ok and msg.kind == "comment":
                log.warning("%s izohiga javob yozilmadi: %s", msg.platform, reply)
                return  # "limit tugadi" kabi xatoni ochiq izohga yozmaymiz
            escalation = next((t["args"].get("summary", "") for t in tools if t["name"] == "escalate_to_human"), None)
            needs_approval = ok and msg.platform in self.needs_approval
            if needs_approval or escalation is not None:
                # Loyiha xotiraga yoziladi: admin tugma bosganda yoki reply qilganda shu kerak bo'ladi.
                await self.store.set(f"draft:{draft_id}", {
                    "platform": platform.name, "msg": asdict(msg),
                    "text": "" if escalation is not None and not needs_approval else reply})
                if self.ask_admin is None:
                    log.warning("Odamga uzatish so'raldi, lekin ADMIN_CHAT_ID sozlanmagan")
                else:
                    await self.ask_admin(draft_id, msg, reply, escalation)
            if not needs_approval:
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
            traces.write("decision", draft_id=draft_id, approve=False)
            return "Rad etildi, hech narsa yuborilmadi."
        if not (text or draft["text"]):
            await self.store.set(f"draft:{draft_id}", draft)
            return "Javob matni yo'q: shu xabarga reply qilib yozing."
        msg = Incoming(**draft["msg"])
        try:
            await self.platforms[draft["platform"]].send(msg, text or draft["text"])
        except Exception as exc:
            log.exception("Tasdiqlangan javobni yuborib bo'lmadi")
            await self.store.set(f"draft:{draft_id}", draft)  # qayta urinish mumkin bo'lsin
            return f"Yuborishda xato: {str(exc)[:150]}"
        if text:
            await self._remember_admin_text(msg, text, replace=bool(draft["text"]))
        traces.write("decision", draft_id=draft_id, approve=True, edited=bool(text), text=text or draft["text"])
        return "Yuborildi" + (" (tahrirlangan matn)." if text else ".")

    async def _remember_admin_text(self, msg: Incoming, text: str, replace: bool) -> None:
        """Admin yozgan matnni suhbat tarixiga ham kiritamiz, aks holda agent keyingi
        savolda foydalanuvchi aslida ko'rmagan javobni "eslaydi".
        replace=True  — tahrirlangan loyiha: agentning javobi o'rniga admin matni ketdi;
        replace=False — "odam kerak": agent javobidan keyin admin ham yozdi."""
        key = f"{msg.platform}:{msg.chat_id}"
        async with self._locks.setdefault(key, asyncio.Lock()):
            history = await memory.load_history(self.store, key)
            if not history or history[-1].role != "model":
                return
            old = "".join(p.text or "" for p in history[-1].parts or [])
            new = text if replace else f"{old}\n\n(Mas'ul xodim javobi:) {text}"
            history[-1] = types.Content(role="model", parts=[types.Part.from_text(text=new)])
            await memory.save_history(self.store, key, history)

    async def run(self) -> None:
        """Hamma ulangan platformalarni bir vaqtda (parallel) ishga tushiradi."""
        if self.needs_approval and self.ask_admin is None:
            raise SystemExit("APPROVAL_PLATFORMS uchun Telegram bot va ADMIN_CHAT_ID kerak.")
        await asyncio.gather(*(p.run(self) for p in self.platforms.values()))
