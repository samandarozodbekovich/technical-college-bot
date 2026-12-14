"""MEMORY (storage) — keeps conversation history and other state.

The model API is "stateless": it does not remember earlier messages, so we resend
the whole conversation every time. That is why we store the history ourselves.

There are three stores, all with the same interface (get/set/delete):
  MEMORY_URL=                       -> RAM (lost when the bot restarts)
  MEMORY_URL=redis://localhost:6379/0  -> Redis (fast key-value store)
  MEMORY_URL=postgresql://user:pass@localhost:5432/db -> PostgreSQL (table: kv)
  MEMORY_URL=database               -> the kv table in DATABASE_URL (one database for everything,
                                       e.g. on Vercel + Neon)

Values are stored as JSON. The `types.Content` objects in the Gemini history are
pydantic models: model_dump() turns them into JSON, model_validate() turns them
back into objects ("thought signature" bytes become base64).
"""
import asyncio
import json

from google.genai import types

MAX_MESSAGES = 60  # tarix shundan oshsa suhbat yangidan boshlanadi


class MemoryStore:
    """A plain dict. For tests and learning."""

    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    async def get(self, key: str):
        raw = self._data.get(key)
        return None if raw is None else json.loads(raw)

    async def set(self, key: str, value) -> None:
        self._data[key] = json.dumps(value)  # JSON, to behave like Redis/Postgres

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)


class RedisStore:
    def __init__(self, url: str) -> None:
        import redis.asyncio as redis  # imported only when needed

        self._r = redis.from_url(url, decode_responses=True)

    async def get(self, key: str):
        raw = await self._r.get(key)
        return None if raw is None else json.loads(raw)

    async def set(self, key: str, value) -> None:
        await self._r.set(key, json.dumps(value))

    async def delete(self, key: str) -> None:
        await self._r.delete(key)


class PostgresStore:
    """One table: kv(key, value jsonb, updated_at). Schema: schema.drawio"""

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
        return None if raw is None else json.loads(raw)  # asyncpg returns jsonb as text

    async def set(self, key: str, value) -> None:
        await (await self._db()).execute(
            "INSERT INTO kv (key, value) VALUES ($1, $2::jsonb) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
            key, json.dumps(value),
        )

    async def delete(self, key: str) -> None:
        await (await self._db()).execute("DELETE FROM kv WHERE key = $1", key)


class SqlStore:
    """The kv table in the bot database (DATABASE_URL), via SQLAlchemy.
    The queries are blocking, so they run in a thread."""

    def __init__(self) -> None:
        from .database import db  # imported only when needed

        self._db = db

    async def get(self, key: str):
        return await asyncio.to_thread(self._db.kv_get, key)

    async def set(self, key: str, value) -> None:
        await asyncio.to_thread(self._db.kv_set, key, json.loads(json.dumps(value)))

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._db.kv_delete, key)


def open_store(url: str):
    if not url:
        return MemoryStore()
    if url == "database":
        return SqlStore()
    if url.startswith(("redis://", "rediss://")):
        return RedisStore(url)
    if url.startswith(("postgres://", "postgresql://")):
        return PostgresStore(url)
    raise SystemExit("Unrecognized MEMORY_URL: use database, redis://... or postgresql://...")


# ---------- Conversation history ----------

async def load_history(store, key: str) -> list[types.Content]:
    data = await store.get(f"history:{key}") or []
    if len(data) > MAX_MESSAGES:
        return []  # too long: start over (cutting in the middle would break tool call/result pairs)
    return [types.Content.model_validate(d) for d in data]


async def save_history(store, key: str, history: list[types.Content]) -> None:
    await store.set(f"history:{key}", [c.model_dump(mode="json", exclude_none=True) for c in history])


async def reset_history(store, key: str) -> None:
    await store.delete(f"history:{key}")
