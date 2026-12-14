"""HUB — the center between the platforms and the agent.

Every platform (Telegram, YouTube, Instagram...) connects through an "adapter".
An adapter knows only two things:
  run(hub)        — listens to its platform and hands every new message to
                    hub.handle() as an `Incoming`;
  send(msg, text) — sends a finished reply to its platform.
The agent knows nothing about platforms: it takes text and returns text.
Adding a new platform = one new adapter file.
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
    """One message from a platform — the same shape for every platform."""
    platform: str    # "telegram", "youtube", "facebook", "instagram"
    chat_id: str     # conversation key: history is stored under it
    text: str
    reply_to: str = ""  # where to reply: Telegram chat, comment or user id
    kind: str = "dm"    # "dm" (private message), "comment" (public comment) or "appeal"
    user: str = ""      # author's id (for the rate limit)
    ref: str = ""       # adapter's own tag (Telegram: appeal id -> feedback buttons)


class Platform(Protocol):
    name: str

    async def run(self, hub: "Hub") -> None: ...
    async def send(self, msg: Incoming, text: str) -> None: ...


# ask_admin(draft_id, msg, text, escalation): sends the admin a draft or a "human needed" message
AskAdmin = Callable[[str, Incoming, str, str | None], Awaitable[None]]


class Hub:
    def __init__(self, store, model: str, needs_approval: frozenset[str] = frozenset(),
                 rate_limit: int = 6) -> None:
        self.store = store
        self.model = model
        self.platforms: dict[str, Platform] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        # Rate limit: no more than rate_limit messages per minute from one person reach the agent
        # (every message spends Gemini quota).
        self.rate_limit = rate_limit
        self._recent: dict[str, deque] = defaultdict(deque)
        # HUMAN-IN-THE-LOOP: replies on these platforms are shown to the admin first.
        self.needs_approval = needs_approval
        self.ask_admin: AskAdmin | None = None  # set by the Telegram adapter

    def add(self, platform: Platform) -> None:
        self.platforms[platform.name] = platform

    def _too_fast(self, msg: Incoming) -> bool:
        """Sliding window: counts the messages from the last 60 seconds."""
        q, now = self._recent[f"{msg.platform}:{msg.user or msg.chat_id}"], time.monotonic()
        while q and now - q[0] > 60:
            q.popleft()
        q.append(now)
        return len(q) > self.rate_limit

    async def answer(self, msg: Incoming) -> tuple[str, bool, list[dict]]:
        """Loads the history, runs the agent, saves the history.
        Returns (reply_text, succeeded, tool_calls)."""
        key = f"{msg.platform}:{msg.chat_id}"
        # If two messages arrive in one conversation at once, keep the history consistent: a lock.
        async with self._locks.setdefault(key, asyncio.Lock()):
            history = await memory.load_history(self.store, key)
            start = len(history)
            try:
                reply = await run_agent(history, msg.text, self.model)
            except AgentError as exc:
                return str(exc), False, []  # the error text is not written to the history
            await memory.save_history(self.store, key, history)
            return reply, True, traces.tool_calls(history[start:])

    async def handle(self, platform: Platform, msg: Incoming) -> None:
        """Adapters call this: prepares a reply and sends it to the platform
        (or, if approval is needed, sends it to the admin as a draft)."""
        try:
            if self._too_fast(msg):
                log.warning("%s: %s is writing too fast, message skipped", msg.platform, msg.user or msg.chat_id)
                traces.write("rate_limited", platform=msg.platform, chat_id=msg.chat_id, user=msg.user)
                return
            if msg.kind == "comment":  # public comments are classified first (routing)
                label = await triage.classify(msg.text, self.model)
                if label != "question":
                    log.info("%s comment skipped: %s", msg.platform, label)
                    traces.write("skipped", platform=msg.platform, chat_id=msg.chat_id, label=label, question=msg.text)
                    return
            started = time.monotonic()
            reply, ok, tools = await self.answer(msg)
            draft_id = uuid.uuid4().hex[:10]
            traces.write("answer", draft_id=draft_id, platform=msg.platform, kind=msg.kind,
                         chat_id=msg.chat_id, question=msg.text, answer=reply, ok=ok, tools=tools,
                         ms=int((time.monotonic() - started) * 1000))
            if not ok and msg.kind == "comment":
                log.warning("%s comment not answered: %s", msg.platform, reply)
                return  # never post errors like "quota exceeded" as a public comment
            escalation = next((t["args"].get("summary", "") for t in tools if t["name"] == "escalate_to_human"), None)
            needs_approval = ok and msg.platform in self.needs_approval
            if needs_approval or escalation is not None:
                # Store the draft: it is needed when the admin presses a button or replies.
                await self.store.set(f"draft:{draft_id}", {
                    "platform": platform.name, "msg": asdict(msg),
                    "text": "" if escalation is not None and not needs_approval else reply})
                if self.ask_admin is None:
                    log.warning("Escalation requested, but ADMIN_CHAT_ID is not set")
                else:
                    await self.ask_admin(draft_id, msg, reply, escalation)
            if not needs_approval:
                await platform.send(msg, reply)
        except Exception:  # an error in one message must not stop the whole bot
            log.exception("Error while handling a %s message", msg.platform)

    async def decide(self, draft_id: str, approve: bool, text: str | None = None) -> str:
        """The admin's decision. If text is given, it is sent instead of the agent's reply.
        The returned status strings are shown to the (Uzbek-speaking) admin."""
        draft = await self.store.get(f"draft:{draft_id}")
        if draft is None:
            return "Bu loyiha topilmadi yoki allaqachon hal qilingan."
        await self.store.delete(f"draft:{draft_id}")  # never send twice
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
            log.exception("Could not send the approved reply")
            await self.store.set(f"draft:{draft_id}", draft)  # allow a retry
            return f"Yuborishda xato: {str(exc)[:150]}"
        if text:
            await self._remember_admin_text(msg, text, replace=bool(draft["text"]))
        traces.write("decision", draft_id=draft_id, approve=True, edited=bool(text), text=text or draft["text"])
        return "Yuborildi" + (" (tahrirlangan matn)." if text else ".")

    async def _remember_admin_text(self, msg: Incoming, text: str, replace: bool) -> None:
        """Put the admin's text into the conversation history too; otherwise on the next
        question the agent "remembers" a reply the user never actually saw.
        replace=True  — edited draft: the admin's text was sent instead of the agent's reply;
        replace=False — "human needed": the admin wrote after the agent's reply."""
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
        """Runs all connected platforms at the same time (concurrently)."""
        if self.needs_approval and self.ask_admin is None:
            raise SystemExit("APPROVAL_PLATFORMS needs the Telegram bot and ADMIN_CHAT_ID.")
        await asyncio.gather(*(p.run(self) for p in self.platforms.values()))
