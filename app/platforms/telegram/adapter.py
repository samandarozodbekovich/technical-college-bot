"""Telegram adapter (aiogram 3). Knows nothing about the agent: turns a message
into an `Incoming`, hands it to the hub and sends back the hub's reply.
Messages to the admin chat and to users stay in Uzbek (user-facing)."""
import logging
import re

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramNetworkError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, Update

from ... import memory
from ...config import Settings
from ...database import db
from ...hub import Hub, Incoming
from .fsm import StoreStorage
from .menu import feedback_kb, menu_router

log = logging.getLogger(__name__)
TG_LIMIT = 4096
DRAFT_TAG = re.compile(r"#d([0-9a-f]{10})")  # draft id inside the admin message: #d1a2b3c4d5e


class Telegram:
    name = "telegram"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        session = AiohttpSession(proxy=settings.telegram_proxy) if settings.telegram_proxy else None
        self.bot = Bot(token=settings.telegram_token, session=session)

    async def send(self, msg: Incoming, text: str) -> None:
        buttons = None
        if msg.kind == "appeal":  # AI answer to an appeal: store it and add the rating buttons
            appeal = db.update_appeal(int(msg.ref), ai_answer=text)
            buttons = feedback_kb(int(msg.ref), db.get_user(appeal.user_id).lang or "uz")
        chunks = [text[i : i + TG_LIMIT] for i in range(0, len(text), TG_LIMIT)]
        for n, chunk in enumerate(chunks, 1):
            await self.bot.send_message(int(msg.reply_to), chunk, reply_markup=buttons if n == len(chunks) else None)

    # ---------- Human approval (admin chat) ----------

    async def ask_admin(self, draft_id: str, msg: Incoming, text: str, escalation: str | None = None) -> None:
        """Two kinds of admin message: a reply draft (for approval) or "human needed" (escalation)."""
        if escalation is not None:
            # The agent told the user "a staff member will answer"; the admin writes by replying.
            buttons = None
            body = (f"#d{draft_id} · 🙋 ODAM KERAK · {msg.platform} {msg.kind}\n\n"
                    f"Xulosa: {escalation[:500]}\n\nOxirgi xabar:\n{msg.text[:1200]}\n\n"
                    f"Agent javobi:\n{text[:1500]}\n\n"
                    "Foydalanuvchiga javob berish uchun: shu xabarga reply qilib yozing.")
        else:
            buttons = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="✅ Yuborish", callback_data=f"ok:{draft_id}"),
                InlineKeyboardButton(text="❌ Rad etish", callback_data=f"no:{draft_id}"),
            ]])
            body = (f"#d{draft_id} · {msg.platform} {msg.kind}\n\n"
                    f"Savol:\n{msg.text[:1200]}\n\nJavob loyihasi:\n{text[:2500]}\n\n"
                    "Tahrirlash uchun: shu xabarga reply qilib, yangi matnni yozing.")
        await self.bot.send_message(self.settings.admin_chat_id, body, reply_markup=buttons)

    def _admin_router(self, hub: Hub) -> Router:
        router = Router()
        is_admin_chat = F.chat.id == self.settings.admin_chat_id

        @router.callback_query(F.data.regexp(r"^(ok|no):"), F.message.chat.id == self.settings.admin_chat_id)
        async def on_button(cb: CallbackQuery) -> None:
            action, draft_id = cb.data.split(":", 1)
            status = await hub.decide(draft_id, approve=(action == "ok"))
            await cb.answer(status)
            await cb.message.edit_text(f"{cb.message.text}\n\n— {status}")  # removes the buttons

        @router.message(is_admin_chat, F.text, F.reply_to_message.text.regexp(DRAFT_TAG.pattern))
        async def on_edit(message: Message) -> None:
            draft_id = DRAFT_TAG.search(message.reply_to_message.text).group(1)
            await message.reply(await hub.decide(draft_id, approve=True, text=message.text))

        return router

    # ---------- Regular users ----------

    def _router(self, hub: Hub) -> Router:
        router = Router()
        allowed_ids = self.settings.allowed_user_ids

        @router.message(Command("reset"))
        async def on_reset(message: Message) -> None:
            await memory.reset_history(hub.store, f"telegram:{message.chat.id}")
            await message.answer("Suhbat tozalandi.")

        @router.message(F.text)
        async def on_text(message: Message) -> None:
            if allowed_ids and (message.from_user is None or message.from_user.id not in allowed_ids):
                return
            await self.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
            chat = str(message.chat.id)
            user = str(message.from_user.id) if message.from_user else chat
            await hub.handle(self, Incoming("telegram", chat_id=chat, text=message.text, reply_to=chat, user=user))

        return router

    def dispatcher(self, hub: Hub) -> Dispatcher:
        # FSM state lives in the memory store: it survives restarts and serverless instances.
        dp = Dispatcher(storage=StoreStorage(hub.store))
        if self.settings.admin_chat_id:
            dp.include_router(self._admin_router(hub))  # first, so admin replies never reach the agent
        # Menu buttons answer from the database; only unmatched text goes to the AI (_router).
        dp.include_router(menu_router(self, hub))
        dp.include_router(self._router(hub))
        return dp

    async def feed_webhook(self, dp: Dispatcher, data: dict) -> None:
        """Webhook mode (webhook.py): Telegram POSTs one update, we handle it right away."""
        await dp.feed_update(self.bot, Update.model_validate(data, context={"bot": self.bot}))

    async def run(self, hub: Hub) -> None:
        """Polling mode (python main.py): asks Telegram for new updates in a loop."""
        try:
            # Check the connection once at startup: if it fails, print a clear message
            # instead of a long traceback.
            try:
                me = await self.bot.get_me()
            except TelegramNetworkError:
                log.error("Could not connect to api.telegram.org. Check the internet and VPN/proxy, "
                          "or add TELEGRAM_PROXY to .env.")
                raise SystemExit(1)
            log.info("Connected to Telegram: @%s", me.username)
            dp = self.dispatcher(hub)
            # handle_signals=False: asyncio handles Ctrl+C itself and stops ALL platforms.
            await dp.start_polling(self.bot, handle_signals=False)
        finally:
            await self.bot.session.close()
