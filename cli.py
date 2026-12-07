"""Telegram'siz, terminalda agentni sinash: python cli.py
Agent siklini o'rganish uchun eng qulay joy — loglarda har bir qadam ko'rinadi."""
import asyncio
import logging

from app.agent import LLMError, run_agent
from app.config import load_settings


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = load_settings(require_telegram=False)
    history: list = []
    print(f"Provayder: {settings.provider}, model: {settings.model}. Chiqish uchun: exit")
    while True:
        try:
            text = input("\nSiz: ").strip()
        except EOFError:
            break
        if text.lower() in {"exit", "quit"}:
            break
        if not text:
            continue
        try:
            print("Agent:", await run_agent(history, text, settings))
        except LLMError as exc:
            print("Xato:", exc.user_message)


if __name__ == "__main__":
    asyncio.run(main())
