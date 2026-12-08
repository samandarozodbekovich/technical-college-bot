"""Sozlamalar: hamma maxfiy qiymatlar .env faylidan o'qiladi.
Har bir platforma ixtiyoriy: kaliti .env da bo'lsa yoqiladi, bo'lmasa o'chiq."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, "").strip() or default


@dataclass(frozen=True)
class Settings:
    model: str
    memory_url: str  # bo'sh = RAM; redis://... yoki postgresql://...
    # Telegram
    telegram_token: str
    telegram_proxy: str  # ixtiyoriy, masalan socks5://127.0.0.1:1080
    allowed_user_ids: frozenset[int]
    # YouTube (scripts/youtube_auth.py to'ldiradi)
    youtube_client_id: str
    youtube_client_secret: str
    youtube_refresh_token: str
    youtube_poll_seconds: int


def load_settings() -> Settings:
    # Kalitning qiymatini hech qayerga chiqarmaymiz, faqat borligini tekshiramiz.
    if not _env("GEMINI_API_KEY"):
        raise SystemExit("GEMINI_API_KEY .env faylida yo'q.")
    ids = _env("ALLOWED_USER_IDS")
    return Settings(
        model=_env("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        memory_url=_env("MEMORY_URL"),
        telegram_token=_env("TELEGRAM_BOT_TOKEN"),
        telegram_proxy=_env("TELEGRAM_PROXY"),
        allowed_user_ids=frozenset(int(x) for x in ids.split(",") if x.strip()),
        youtube_client_id=_env("YOUTUBE_CLIENT_ID"),
        youtube_client_secret=_env("YOUTUBE_CLIENT_SECRET"),
        youtube_refresh_token=_env("YOUTUBE_REFRESH_TOKEN"),
        youtube_poll_seconds=int(_env("YOUTUBE_POLL_SECONDS", "60")),
    )
