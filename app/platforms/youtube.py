"""YouTube adapter (Data API v3, OAuth 2.0).

YouTube has no webhooks, so we "poll": every N seconds we fetch the channel's
newest comments and reply to the ones not answered yet.

Quota (10,000 units per day for free):
  commentThreads.list = 1 unit   (every 60 seconds -> ~1440 per day)
  comments.insert     = 50 units (~170 replies per day)

Auth: the channel owner's OAuth "refresh token" (obtained once with
scripts/youtube_auth.py). We exchange it for a new "access token" every hour.
"""
import asyncio
import logging
import time

import aiohttp

from ..config import Settings
from ..hub import Hub, Incoming

log = logging.getLogger(__name__)
API = "https://www.googleapis.com/youtube/v3"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SEEN_KEY = "youtube:seen"
SEEN_LIMIT = 1000  # how many recent comment ids we remember


def new_comments(items: list[dict], seen: set[str], channel_id: str) -> list[Incoming]:
    """Picks comments from the API response that are unanswered and written by other people."""
    result = []
    for item in reversed(items):  # the API returns newest first; we start from the oldest
        top = item["snippet"]["topLevelComment"]["snippet"]
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        author = top.get("authorChannelId", {}).get("value")
        if author == channel_id:  # never reply to our own comments
            continue
        result.append(Incoming("youtube", chat_id=item["id"], text=top["textOriginal"],
                               reply_to=item["id"], kind="comment", user=author or ""))
    return result


class YouTube:
    name = "youtube"

    def __init__(self, settings: Settings) -> None:
        self.s = settings
        self.http: aiohttp.ClientSession | None = None
        self._token, self._token_until = "", 0.0
        self.channel_id = ""

    async def _auth(self) -> dict:
        if time.time() > self._token_until:  # an access token lives ~1 hour
            async with self.http.post(TOKEN_URL, data={
                "client_id": self.s.youtube_client_id,
                "client_secret": self.s.youtube_client_secret,
                "refresh_token": self.s.youtube_refresh_token,
                "grant_type": "refresh_token",
            }) as r:
                data = await r.json()
                if r.status != 200:
                    raise RuntimeError(f"YouTube OAuth error: {data.get('error')}. Run scripts/youtube_auth.py again.")
            self._token = data["access_token"]
            self._token_until = time.time() + data["expires_in"] - 60
        return {"Authorization": f"Bearer {self._token}"}

    async def _api(self, method: str, path: str, **kwargs) -> dict:
        async with self.http.request(method, f"{API}/{path}", headers=await self._auth(), **kwargs) as r:
            data = await r.json()
            if r.status >= 400:
                raise RuntimeError(f"YouTube API {r.status}: {data.get('error', {}).get('message')}")
            return data

    async def send(self, msg: Incoming, text: str) -> None:
        # Reply to a comment. It is public, so human approval (APPROVAL_PLATFORMS) is recommended.
        await self._api("POST", "comments", params={"part": "snippet"},
                        json={"snippet": {"parentId": msg.reply_to, "textOriginal": text}})

    async def _poll(self, hub: Hub) -> None:
        data = await self._api("GET", "commentThreads", params={
            "part": "snippet", "allThreadsRelatedToChannelId": self.channel_id,
            "order": "time", "maxResults": 50, "textFormat": "plainText",
        })
        items = data.get("items", [])
        saved = await hub.store.get(SEEN_KEY)
        if saved is None:
            # First run: don't reply to old comments, just mark them as "seen".
            await hub.store.set(SEEN_KEY, [i["id"] for i in items])
            log.info("YouTube: skipped %s old comments", len(items))
            return
        seen = set(saved)
        new_ids = [i["id"] for i in items if i["id"] not in seen]
        fresh = new_comments(items, seen, self.channel_id)
        # Save first: even if replying fails, we never answer one comment over and over.
        await hub.store.set(SEEN_KEY, (saved + new_ids)[-SEEN_LIMIT:])
        for msg in fresh:
            log.info("YouTube: new comment %s", msg.chat_id)
            await hub.handle(self, msg)

    async def _connect(self) -> None:
        me = await self._api("GET", "channels", params={"part": "id,snippet", "mine": "true"})
        self.channel_id = me["items"][0]["id"]
        log.info("Connected to YouTube: %s", me["items"][0]["snippet"]["title"])

    async def poll_once(self, hub: Hub) -> None:
        """One check, for a scheduled call (webhook.py /cron/youtube) instead of the run() loop."""
        if self.http is None:
            self.http = aiohttp.ClientSession()
        if not self.channel_id:
            await self._connect()
        await self._poll(hub)

    async def run(self, hub: Hub) -> None:
        async with aiohttp.ClientSession() as self.http:
            await self._connect()
            while True:
                try:
                    await self._poll(hub)
                except Exception:  # keep looping even if the network drops
                    log.exception("YouTube polling error")
                await asyncio.sleep(self.s.youtube_poll_seconds)
