"""XOTIRA (storage) — suhbat tarixini va boshqa holatlarni saqlash.

Model API "stateless": u oldingi xabarlarni eslab qolmaydi, har safar butun
suhbatni qaytadan yuboramiz. Shuning uchun tarixni o'zimiz saqlaymiz.

Uchta "ombor" (store) bor, hammasining interfeysi bir xil (get/set/delete):
  MEMORY_URL=                       -> RAM (bot qayta ishga tushsa o'chadi)
  MEMORY_URL=redis://localhost:6379/0  -> Redis (tez, kalit-qiymat ombori)
  MEMORY_URL=postgresql://user:pass@localhost:5432/db -> PostgreSQL (jadval: kv)

Qiymatlar JSON ko'rinishida saqlanadi. Gemini tarixidagi `types.Content`
obyektlari pydantic modellar: model_dump() bilan JSON'ga, model_validate()
bilan qaytadan obyektga aylanadi ("thought signature" baytlari base64 bo'ladi).
"""
import json

from google.genai import types

MAX_MESSAGES = 60  # tarix shundan oshsa suhbat yangidan boshlanadi


class MemoryStore:
    """Oddiy lug'at (dict). Sinov va o'rganish uchun."""

    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    async def get(self, key: str):
        raw = self._data.get(key)
        return None if raw is None else json.loads(raw)

    async def set(self, key: str, value) -> None:
        self._data[key] = json.dumps(value)  # Redis/Postgres bilan bir xil bo'lsin deb JSON

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)


class RedisStore:
    def __init__(self, url: str) -> None:
        import redis.asyncio as redis  # faqat kerak bo'lganda import qilamiz

        self._r = redis.from_url(url, decode_responses=True)

    async def get(self, key: str):
        raw = await self._r.get(key)
        return None if raw is None else json.loads(raw)

    async def set(self, key: str, value) -> None:
        await self._r.set(key, json.dumps(value))

    async def delete(self, key: str) -> None:
        await self._r.delete(key)


class PostgresStore:
    """Bitta jadval: kv(key, value jsonb, updated_at). Sxema: schema.drawio"""

    def __init__(self, url: str) -> None:
        self._url = url
        self._pool = None

    async def _db(self):
        if self._pool is None:
            import asyncpg

            self._pool = await asyncpg.create_pool(self._url)
            await self._pool.execute(
                "CREATE TABLE IF NOT EXISTS kv ("
                " key text PRIMARY KEY,"
                " value jsonb NOT NULL,"
                " updated_at timestamptz NOT NULL DEFAULT now())"
            )
        return self._pool

    async def get(self, key: str):
        raw = await (await self._db()).fetchval("SELECT value FROM kv WHERE key = $1", key)
        return None if raw is None else json.loads(raw)  # asyncpg jsonb'ni matn qilib beradi

    async def set(self, key: str, value) -> None:
        await (await self._db()).execute(
            "INSERT INTO kv (key, value) VALUES ($1, $2::jsonb) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
            key, json.dumps(value),
        )

    async def delete(self, key: str) -> None:
        await (await self._db()).execute("DELETE FROM kv WHERE key = $1", key)


def open_store(url: str):
    if not url:
        return MemoryStore()
    if url.startswith(("redis://", "rediss://")):
        return RedisStore(url)
    if url.startswith(("postgres://", "postgresql://")):
        return PostgresStore(url)
    raise SystemExit("MEMORY_URL tushunarsiz: redis:// yoki postgresql:// bilan boshlansin")


# ---------- Suhbat tarixi ----------

async def load_history(store, key: str) -> list[types.Content]:
    data = await store.get(f"history:{key}") or []
    if len(data) > MAX_MESSAGES:
        return []  # juda uzun: yangidan boshlaymiz (o'rtasidan kesish tool juftlarini buzadi)
    return [types.Content.model_validate(d) for d in data]


async def save_history(store, key: str, history: list[types.Content]) -> None:
    await store.set(f"history:{key}", [c.model_dump(mode="json", exclude_none=True) for c in history])


async def reset_history(store, key: str) -> None:
    await store.delete(f"history:{key}")
