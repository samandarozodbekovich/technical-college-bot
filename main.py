"""Ishga tushirish: python main.py"""
import asyncio
import logging

from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramNetworkError

from app.bot import build_dispatcher
from app.config import load_settings


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = load_settings()
    session = AiohttpSession(proxy=settings.telegram_proxy) if settings.telegram_proxy else None
    bot = Bot(token=settings.telegram_token, session=session)
    dp = build_dispatcher(settings)
    logging.info("Bot ishga tushdi (provayder=%s, model=%s)", settings.provider, settings.model)
    try:
        # Boshida bir marta ulanishni tekshiramiz: ulanib bo'lmasa, uzun traceback
        # o'rniga tushunarli xabar chiqaramiz.
        try:
            me = await bot.get_me()
        except TelegramNetworkError:
            logging.error(
                "api.telegram.org ga ulanib bo'lmadi. Internetni, VPN/proxy'ni tekshiring "
                "yoki .env ga TELEGRAM_PROXY qo'shing."
            )
            raise SystemExit(1)
        logging.info("Telegram'ga ulandi: @%s", me.username)
        # Ishga tushgandan keyin aiogram polling vaqtinchalik tarmoq xatolarida
        # o'zi kutib (backoff), qayta urinadi.
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
