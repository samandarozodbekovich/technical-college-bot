"""Try the agent in a terminal, without Telegram: python cli.py
The best place to study the agent loop — every step shows up in the logs."""
import asyncio
import logging

from app.agent import AgentError, run_agent
from app.config import load_settings


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = load_settings()
    history: list = []
    print(f"Model: {settings.model}. Type exit to quit")
    while True:
        try:
            text = input("\nYou: ").strip()
        except EOFError:
            break
        if text.lower() in {"exit", "quit"}:
            break
        if not text:
            continue
        try:
            print("Agent:", await run_agent(history, text, settings.model))
        except AgentError as exc:
            print("Error:", exc)


if __name__ == "__main__":
    asyncio.run(main())
