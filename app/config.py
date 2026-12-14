"""Settings: every secret is read from the .env file.
Each platform is optional: it is enabled when its key is in .env, otherwise off."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, "").strip() or default


def sqlalchemy_url(url: str) -> str:
    """A plain postgres:// URL (as Neon/Vercel give it) -> the psycopg 3 driver for SQLAlchemy."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def database_url() -> str:
    """Database for menu data and users. Default: data/bot.db (SQLite)."""
    default = (Path(__file__).resolve().parent.parent / "data" / "bot.db").as_posix()
    return sqlalchemy_url(_env("DATABASE_URL", f"sqlite:///{default}"))


@dataclass(frozen=True)
class Settings:
    model: str
    memory_url: str  # empty = RAM; redis://... or postgresql://...
    # Telegram
    telegram_token: str
    telegram_proxy: str  # optional, e.g. socks5://127.0.0.1:1080
    allowed_user_ids: frozenset[int]
    # Human approval: replies on these platforms go to the admin chat first
    approval_platforms: frozenset[str]
    admin_chat_id: int  # 0 = none
    rate_limit_per_min: int  # messages per minute from one person
    # YouTube (filled in by scripts/youtube_auth.py)
    youtube_client_id: str
    youtube_client_secret: str
    youtube_refresh_token: str
    youtube_poll_seconds: int
    # Facebook / Instagram (Meta)
    meta_page_token: str
    meta_app_secret: str
    meta_verify_token: str
    meta_graph_version: str
    meta_port: int


def load_settings() -> Settings:
    # Never print the key's value anywhere; only check that it exists.
    if not _env("GEMINI_API_KEY"):
        raise SystemExit("GEMINI_API_KEY is missing from .env.")
    ids = _env("ALLOWED_USER_IDS")
    return Settings(
        model=_env("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        memory_url=_env("MEMORY_URL"),
        telegram_token=_env("TELEGRAM_BOT_TOKEN"),
        telegram_proxy=_env("TELEGRAM_PROXY"),
        allowed_user_ids=frozenset(int(x) for x in ids.split(",") if x.strip()),
        approval_platforms=frozenset(x.strip() for x in _env("APPROVAL_PLATFORMS").split(",") if x.strip()),
        admin_chat_id=int(_env("ADMIN_CHAT_ID", "0")),
        rate_limit_per_min=int(_env("RATE_LIMIT_PER_MIN", "6")),
        youtube_client_id=_env("YOUTUBE_CLIENT_ID"),
        youtube_client_secret=_env("YOUTUBE_CLIENT_SECRET"),
        youtube_refresh_token=_env("YOUTUBE_REFRESH_TOKEN"),
        youtube_poll_seconds=int(_env("YOUTUBE_POLL_SECONDS", "60")),
        meta_page_token=_env("META_PAGE_TOKEN"),
        meta_app_secret=_env("META_APP_SECRET"),
        meta_verify_token=_env("META_VERIFY_TOKEN"),
        meta_graph_version=_env("META_GRAPH_VERSION", "v26.0"),
        meta_port=int(_env("PORT", "8000")),
    )
