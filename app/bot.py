"""Telegram qatlami (aiogram 3). Bu yerda agent haqida hech narsa yo'q —
faqat xabarni olish, agentga berish va javobni yuborish. Keyinchalik
Instagram/YouTube uchun xuddi shunday "adapter"lar yozamiz."""
import logging

from aiogram import Bot, Dispatcher, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from . import memory
from .agent import AgentError, run_agent
from .config import Settings

log = logging.getLogger(__name__)
TG_LIMIT = 4096


def build_dispatcher(settings: Settings) -> Dispatcher:
    router = Router()

    def allowed(message: Message) -> bool:
        if not settings.allowed_user_ids:
            return True
        return message.from_user is not None and message.from_user.id in settings.allowed_user_ids

    @router.message(CommandStart())
    async def on_start(message: Message) -> None:
        await message.answer("Assalomu alaykum! Savolingizni yozing. Suhbatni tozalash: /reset")

    @router.message(Command("reset"))
    async def on_reset(message: Message) -> None:
        memory.reset(message.chat.id)
        await message.answer("Suhbat tozalandi.")

    @router.message(F.text)
    async def on_text(message: Message, bot: Bot) -> None:
        if not allowed(message):
            return
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        history = memory.get_history(message.chat.id)
        try:
            reply = await run_agent(history, message.text, settings.model)
        except AgentError as exc:
            reply = str(exc)
        for i in range(0, len(reply), TG_LIMIT):
            await message.answer(reply[i : i + TG_LIMIT])

    dp = Dispatcher()
    dp.include_router(router)
    return dp
