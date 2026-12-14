"""Entry point: python main.py
Starts every platform configured in .env plus the admin panel
(http://127.0.0.1:8001/admin) at the same time."""
import asyncio
import logging
import os

import uvicorn

from admin import app as admin_app
from app import portal
from app.config import load_settings
from app.hub import Hub
from app.memory import open_store
from app.platforms.meta import Meta
from app.platforms.telegram import Telegram
from app.platforms.youtube import YouTube


async def run_admin() -> None:
    """The admin panel runs in the bot's process: both share one asyncio loop."""
    port = int(os.getenv("ADMIN_PORT", "8001"))
    # Docker sets ADMIN_HOST=0.0.0.0; compose still publishes the port only on the host's 127.0.0.1.
    host = os.getenv("ADMIN_HOST", "127.0.0.1")
    config = uvicorn.Config(admin_app, host=host, port=port, log_level="warning")
    logging.info("Admin panel and staff page: http://127.0.0.1:%s/login", port)
    try:
        await uvicorn.Server(config).serve()
    except SystemExit:  # uvicorn exits if the port is taken — the bot keeps running
        logging.error("Admin panel did not start: port %s is in use (is admin.py running separately?)", port)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = load_settings()
    hub = Hub(open_store(settings.memory_url), settings.model, settings.approval_platforms,
              settings.rate_limit_per_min)
    if settings.telegram_token:
        telegram = Telegram(settings)
        hub.add(telegram)
        portal.bot = telegram.bot  # answers written on the /staff page are sent by this bot
        if settings.admin_chat_id:
            hub.ask_admin = telegram.ask_admin  # reply drafts go to this Telegram chat
    if settings.youtube_refresh_token:
        hub.add(YouTube(settings))
    if settings.meta_page_token:
        if not (settings.meta_app_secret and settings.meta_verify_token):
            raise SystemExit("META_APP_SECRET and META_VERIFY_TOKEN are required too (see README).")
        hub.add(Meta(settings))
    if not hub.platforms:
        raise SystemExit("No platform is configured. Fill in .env (see README).")
    logging.info("Started: model=%s, platforms=%s, memory=%s",
                 settings.model, list(hub.platforms), type(hub.store).__name__)
    await asyncio.gather(hub.run(), run_admin())


if __name__ == "__main__":
    asyncio.run(main())
