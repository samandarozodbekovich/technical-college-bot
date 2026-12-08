"""Ishga tushirish: python main.py
.env da sozlangan har bir platforma bir vaqtda ishga tushadi."""
import asyncio
import logging

from app.config import load_settings
from app.hub import Hub
from app.memory import open_store
from app.platforms.meta import Meta
from app.platforms.telegram import Telegram
from app.platforms.youtube import YouTube


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = load_settings()
    hub = Hub(open_store(settings.memory_url), settings.model, settings.approval_platforms,
              settings.rate_limit_per_min)
    if settings.telegram_token:
        telegram = Telegram(settings)
        hub.add(telegram)
        if settings.admin_chat_id:
            hub.ask_admin = telegram.ask_admin  # javob loyihalari shu Telegram chatga boradi
    if settings.youtube_refresh_token:
        hub.add(YouTube(settings))
    if settings.meta_page_token:
        if not (settings.meta_app_secret and settings.meta_verify_token):
            raise SystemExit("META_APP_SECRET va META_VERIFY_TOKEN ham kerak (README).")
        hub.add(Meta(settings))
    if not hub.platforms:
        raise SystemExit("Birorta platforma sozlanmagan. .env ni to'ldiring (README).")
    logging.info("Ishga tushdi: model=%s, platformalar=%s, xotira=%s",
                 settings.model, list(hub.platforms), type(hub.store).__name__)
    await hub.run()


if __name__ == "__main__":
    asyncio.run(main())
