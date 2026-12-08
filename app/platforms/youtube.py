"""YouTube adapteri (Data API v3, OAuth 2.0).

YouTube webhook bermaydi, shuning uchun "polling": har N soniyada kanalning
eng yangi izohlarini so'raymiz va hali javob berilmaganlariga javob yozamiz.

Kvota (kuniga 10 000 birlik bepul):
  commentThreads.list = 1 birlik  (har 60 soniyada -> kuniga ~1440)
  comments.insert     = 50 birlik (kuniga ~170 ta javob)

Kirish: kanal egasining OAuth "refresh token"i (bir marta scripts/youtube_auth.py
bilan olinadi). Refresh token'dan har soatda yangi "access token" olamiz.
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
SEEN_LIMIT = 1000  # shuncha oxirgi izoh id'sini eslab qolamiz


def new_comments(items: list[dict], seen: set[str], channel_id: str) -> list[Incoming]:
    """API javobidan hali javob berilmagan, begona odamlar yozgan izohlarni ajratadi."""
    result = []
    for item in reversed(items):  # API eng yangisini birinchi beradi; biz eskisidan boshlaymiz
        top = item["snippet"]["topLevelComment"]["snippet"]
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        author = top.get("authorChannelId", {}).get("value")
        if author == channel_id:  # o'zimizning izohimizga javob bermaymiz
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
        if time.time() > self._token_until:  # access token ~1 soat yashaydi
            async with self.http.post(TOKEN_URL, data={
                "client_id": self.s.youtube_client_id,
                "client_secret": self.s.youtube_client_secret,
                "refresh_token": self.s.youtube_refresh_token,
                "grant_type": "refresh_token",
            }) as r:
                data = await r.json()
                if r.status != 200:
                    raise RuntimeError(f"YouTube OAuth xatosi: {data.get('error')}. scripts/youtube_auth.py ni qayta ishga tushiring.")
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
        # Izohga javob (reply). Ochiq joy, shuning uchun 5-qadamdagi tasdiq tavsiya etiladi.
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
            # Birinchi ishga tushish: eski izohlarga javob yozmaymiz, faqat "ko'rildi" deb belgilaymiz.
            await hub.store.set(SEEN_KEY, [i["id"] for i in items])
            log.info("YouTube: %s ta eski izoh o'tkazib yuborildi", len(items))
            return
        seen = set(saved)
        new_ids = [i["id"] for i in items if i["id"] not in seen]
        fresh = new_comments(items, seen, self.channel_id)
        # Avval saqlaymiz: javobda xato bo'lsa ham bir izohga qayta-qayta yozmaymiz.
        await hub.store.set(SEEN_KEY, (saved + new_ids)[-SEEN_LIMIT:])
        for msg in fresh:
            log.info("YouTube: yangi izoh %s", msg.chat_id)
            await hub.handle(self, msg)

    async def run(self, hub: Hub) -> None:
        async with aiohttp.ClientSession() as self.http:
            me = await self._api("GET", "channels", params={"part": "id,snippet", "mine": "true"})
            self.channel_id = me["items"][0]["id"]
            log.info("YouTube'ga ulandi: %s", me["items"][0]["snippet"]["title"])
            while True:
                try:
                    await self._poll(hub)
                except Exception:  # tarmoq uzilsa ham sikl to'xtamasin
                    log.exception("YouTube polling xatosi")
                await asyncio.sleep(self.s.youtube_poll_seconds)
