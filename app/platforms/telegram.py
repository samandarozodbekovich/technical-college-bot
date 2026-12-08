"""Telegram adapteri (aiogram 3). Agent haqida hech narsa bilmaydi: xabarni
`Incoming` ga aylantirib hub'ga beradi va hub qaytargan javobni yuboradi."""
import logging
import re

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramNetworkError
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from .. import memory
from ..config import Settings
from ..hub import Hub, Incoming

log = logging.getLogger(__name__)
TG_LIMIT = 4096
DRAFT_TAG = re.compile(r"#d([0-9a-f]{10})")  # loyiha xabaridagi id: #d1a2b3c4d5e


class Telegram:
    name = "telegram"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        session = AiohttpSession(proxy=settings.telegram_proxy) if settings.telegram_proxy else None
        self.bot = Bot(token=settings.telegram_token, session=session)

    async def send(self, msg: Incoming, text: str) -> None:
        for i in range(0, len(text), TG_LIMIT):
            await self.bot.send_message(int(msg.reply_to), text[i : i + TG_LIMIT])

    # ---------- Inson tasdig'i (admin chat) ----------

    async def ask_admin(self, draft_id: str, msg: Incoming, text: str, escalation: str | None = None) -> None:
        """Adminga ikki xil xabar: javob loyihasi (tasdiq uchun) yoki "odam kerak" (escalation)."""
        if escalation is not None:
            # Agent foydalanuvchiga "xodim javob beradi" degan; admin reply qilib o'zi yozadi.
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
            await cb.message.edit_text(f"{cb.message.text}\n\n— {status}")  # tugmalar olib tashlanadi

        @router.message(is_admin_chat, F.text, F.reply_to_message.text.regexp(DRAFT_TAG.pattern))
        async def on_edit(message: Message) -> None:
            draft_id = DRAFT_TAG.search(message.reply_to_message.text).group(1)
            await message.reply(await hub.decide(draft_id, approve=True, text=message.text))

        return router

    # ---------- Oddiy foydalanuvchilar ----------

    def _router(self, hub: Hub) -> Router:
        router = Router()
        allowed_ids = self.settings.allowed_user_ids

        @router.message(CommandStart())
        async def on_start(message: Message) -> None:
            await message.answer("Assalomu alaykum! Savolingizni yozing. Suhbatni tozalash: /reset")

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

    async def run(self, hub: Hub) -> None:
        try:
            # Boshida bir marta ulanishni tekshiramiz: ulanib bo'lmasa, uzun traceback
            # o'rniga tushunarli xabar chiqaramiz.
            try:
                me = await self.bot.get_me()
            except TelegramNetworkError:
                log.error("api.telegram.org ga ulanib bo'lmadi. Internetni, VPN/proxy'ni "
                          "tekshiring yoki .env ga TELEGRAM_PROXY qo'shing.")
                raise SystemExit(1)
            log.info("Telegram'ga ulandi: @%s", me.username)
            dp = Dispatcher()
            if self.settings.admin_chat_id:
                dp.include_router(self._admin_router(hub))  # birinchi: admin reply'lari agentga ketmasin
            dp.include_router(self._router(hub))
            # handle_signals=False: Ctrl+C ni asyncio o'zi ushlaydi va BARCHA platformalarni to'xtatadi.
            await dp.start_polling(self.bot, handle_signals=False)
        finally:
            await self.bot.session.close()
