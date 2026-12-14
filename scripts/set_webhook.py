"""Point Telegram at the deployed bot (webhook mode), or back to polling.

    python scripts/set_webhook.py https://<your-project>.vercel.app   # set the webhook
    python scripts/set_webhook.py --delete                              # back to python main.py

Reads TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET from .env. Use the same
TELEGRAM_WEBHOOK_SECRET value in the Vercel project settings.
While a webhook is set, polling (python main.py) gets a "Conflict" error.
"""
import asyncio
import os
import sys

from aiogram import Bot
from dotenv import load_dotenv


async def main() -> None:
    load_dotenv()
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token or len(sys.argv) != 2:
        raise SystemExit(__doc__)
    async with Bot(token) as bot:
        if sys.argv[1] == "--delete":
            await bot.delete_webhook()
            print("Webhook deleted: polling mode (python main.py) works again.")
            return
        secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
        if not secret:
            raise SystemExit("Set TELEGRAM_WEBHOOK_SECRET in .env (letters, digits, _ and -; up to 256 characters).")
        url = sys.argv[1].rstrip("/") + "/telegram"
        await bot.set_webhook(url, secret_token=secret, drop_pending_updates=True)
        info = await bot.get_webhook_info()
        print(f"Webhook set: {info.url} (pending updates: {info.pending_update_count})")


if __name__ == "__main__":
    asyncio.run(main())
