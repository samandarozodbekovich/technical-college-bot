"""Sozlamalar: hamma maxfiy qiymatlar .env faylidan o'qiladi."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    telegram_token: str
    model: str
    effort: str
    allowed_user_ids: frozenset[int]


def load_settings(require_telegram: bool = True) -> Settings:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if require_telegram and not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN .env faylida yo'q. README'ni o'qing.")
    # ANTHROPIC_API_KEY ni anthropic SDK o'zi muhitdan o'qiydi.
    ids = os.getenv("ALLOWED_USER_IDS", "").strip()
    return Settings(
        telegram_token=token,
        model=os.getenv("CLAUDE_MODEL", "claude-opus-5-5").strip(),
        effort=os.getenv("CLAUDE_EFFORT", "medium").strip(),
        allowed_user_ids=frozenset(int(x) for x in ids.split(",") if x.strip()),
    )
