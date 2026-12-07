"""Sozlamalar: hamma maxfiy qiymatlar .env faylidan o'qiladi."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

DEFAULT_MODELS = {"gemini": "gemini-3.5-flash-lite", "anthropic": "claude-opus-5-5"}


@dataclass(frozen=True)
class Settings:
    telegram_token: str
    telegram_proxy: str
    provider: str
    model: str
    claude_effort: str
    allowed_user_ids: frozenset[int]


def load_settings(require_telegram: bool = True) -> Settings:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if require_telegram and not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN .env faylida yo'q. README'ni o'qing.")

    provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower() or "gemini"
    if provider not in DEFAULT_MODELS:
        raise SystemExit(f"LLM_PROVIDER noto'g'ri: {provider!r}. 'gemini' yoki 'anthropic' bo'lishi kerak.")

    # Kalitning QIYMATINI emas, faqat bor-yo'qligini tekshiramiz.
    # Kalitni SDK o'zi muhitdan o'qiydi.
    if provider == "gemini":
        if not (os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("GOOGLE_API_KEY", "").strip()):
            raise SystemExit("GEMINI_API_KEY .env faylida yo'q (aistudio.google.com -> Get API key).")
        model = os.getenv("GEMINI_MODEL", "").strip()
    else:
        if not os.getenv("ANTHROPIC_API_KEY", "").strip():
            raise SystemExit("ANTHROPIC_API_KEY .env faylida yo'q (LLM_PROVIDER=anthropic uchun kerak).")
        model = os.getenv("CLAUDE_MODEL", "").strip()

    ids = os.getenv("ALLOWED_USER_IDS", "").strip()
    return Settings(
        telegram_token=token,
        # Ixtiyoriy: Telegram'ga proxy orqali ulanish, masalan socks5://127.0.0.1:1080 yoki http://host:port
        telegram_proxy=os.getenv("TELEGRAM_PROXY", "").strip(),
        provider=provider,
        model=model or DEFAULT_MODELS[provider],
        claude_effort=os.getenv("CLAUDE_EFFORT", "medium").strip() or "medium",
        allowed_user_ids=frozenset(int(x) for x in ids.split(",") if x.strip()),
    )
