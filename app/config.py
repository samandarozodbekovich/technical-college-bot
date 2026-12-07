"""Sozlamalar: hamma maxfiy qiymatlar .env faylidan o'qiladi."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    telegram_token: str
    telegram_proxy: str  # ixtiyoriy, masalan socks5://127.0.0.1:1080
    model: str
    allowed_user_ids: frozenset[int]


def load_settings(require_telegram: bool = True) -> Settings:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if require_telegram and not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN .env faylida yo'q. README'ni o'qing.")
    # Kalitning qiymatini hech qayerga chiqarmaymiz, faqat borligini tekshiramiz.
    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise SystemExit("GEMINI_API_KEY .env faylida yo'q.")
    ids = os.getenv("ALLOWED_USER_IDS", "").strip()
    return Settings(
        telegram_token=token,
        telegram_proxy=os.getenv("TELEGRAM_PROXY", "").strip(),
        model=os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite",
        allowed_user_ids=frozenset(int(x) for x in ids.split(",") if x.strip()),
    )
