"""The serverless app (loaded by index.py). One FastAPI app, no long-running loops:
every platform pushes events to us, and scheduled work arrives as an HTTP call.

  POST /telegram       Telegram webhook (checked with TELEGRAM_WEBHOOK_SECRET)
  GET/POST /webhook    Meta webhook (Facebook/Instagram), if META_PAGE_TOKEN is set
  GET  /cron/youtube   one YouTube check (Vercel Cron or an external cron; Bearer CRON_SECRET)
  /login               one login page: admins -> /admin, responsible staff -> /staff
  /admin               admin panel (SQLAdmin)
  /staff               staff page: all appeals, answer from the site
  GET  /health         health check

Local test: uvicorn index:app --port 8000. Polling mode (no webhook) is still python main.py.
"""
import hmac
import logging
import os

from fastapi import FastAPI, HTTPException, Request

from app.config import database_url, load_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("index")

# On Vercel and Render the disk is not kept (read-only, or wiped on every restart/sleep):
# SQLite files and RAM memory would be lost, so fail early with a clear message.
if os.getenv("VERCEL") or os.getenv("RENDER"):
    if database_url().startswith("sqlite"):
        raise SystemExit("Set DATABASE_URL to a hosted Postgres (e.g. Neon) in the hosting settings.")
    if not os.getenv("MEMORY_URL"):
        raise SystemExit("Set MEMORY_URL=database (or a redis:// URL) in the hosting settings.")
    if not os.getenv("ADMIN_SECRET_KEY"):
        log.error("ADMIN_SECRET_KEY is not set: admin panel logins won't survive between instances.")

from admin import app as admin_app  # noqa: E402  (imports the database: after the checks above)
from app import portal  # noqa: E402
from app.hub import Hub  # noqa: E402
from app.memory import open_store  # noqa: E402
from app.platforms.meta import Meta  # noqa: E402
from app.platforms.telegram import Telegram  # noqa: E402
from app.platforms.youtube import YouTube  # noqa: E402

settings = load_settings()
hub = Hub(open_store(settings.memory_url), settings.model, settings.approval_platforms,
          settings.rate_limit_per_min)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def _same(given: str, expected: str) -> bool:
    """Constant-time comparison; an empty expected secret never matches."""
    return bool(expected) and hmac.compare_digest(given.encode(), expected.encode())


@app.get("/health")
async def health() -> dict:
    return {"ok": True, "platforms": list(hub.platforms)}


if settings.telegram_token:
    telegram = Telegram(settings)
    hub.add(telegram)
    portal.bot = telegram.bot  # answers written on the /staff page are sent by this bot
    if settings.admin_chat_id:
        hub.ask_admin = telegram.ask_admin
    dp = telegram.dispatcher(hub)

    @app.post("/telegram")
    async def telegram_webhook(request: Request) -> dict:
        # Telegram sends the secret we gave in setWebhook (scripts/set_webhook.py) in this header.
        if not _same(request.headers.get("X-Telegram-Bot-Api-Secret-Token", ""),
                     os.getenv("TELEGRAM_WEBHOOK_SECRET", "")):
            raise HTTPException(403)
        await telegram.feed_webhook(dp, await request.json())
        return {"ok": True}

if settings.meta_page_token:
    meta = Meta(settings)
    hub.add(meta)
    app.include_router(meta.app(hub, inline=True).router)

if settings.youtube_refresh_token:
    youtube = YouTube(settings)
    hub.add(youtube)

    @app.get("/cron/youtube")
    async def youtube_cron(request: Request) -> dict:
        # Vercel Cron sends "Authorization: Bearer <CRON_SECRET>" when CRON_SECRET is set.
        secret = os.getenv("CRON_SECRET", "")
        if not secret or not _same(request.headers.get("Authorization", ""), f"Bearer {secret}"):
            raise HTTPException(403)
        await youtube.poll_once(hub)
        return {"ok": True}

app.mount("/", admin_app)  # last: SQLAdmin at /admin; the routes above take precedence
