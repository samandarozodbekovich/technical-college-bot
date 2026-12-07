"""Ishga tushirish: python main.py"""
import asyncio
import logging

from aiogram import Bot

from app.bot import build_dispatcher
from app.config import load_settings


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = load_settings()
    bot = Bot(token=settings.telegram_token)
    dp = build_dispatcher(settings)
    logging.info("Bot ishga tushdi (provayder=%s, model=%s)", settings.provider, settings.model)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
