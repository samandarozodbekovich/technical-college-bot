"""Telegram'siz, terminalda agentni sinash: python cli.py
Agent siklini o'rganish uchun eng qulay joy — loglarda har bir qadam ko'rinadi."""
import asyncio
import logging

from app.agent import run_agent
from app.config import load_settings


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = load_settings(require_telegram=False)
    history: list = []
    print("Chiqish uchun: exit")
    while True:
        text = input("\nSiz: ").strip()
        if text.lower() in {"exit", "quit"}:
            break
        if text:
            print("Agent:", await run_agent(history, text, model=settings.model, effort=settings.effort))


if __name__ == "__main__":
    asyncio.run(main())
