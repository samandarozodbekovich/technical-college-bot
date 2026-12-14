"""aiogram FSM storage on top of our memory store (app/memory.py).

aiogram keeps conversation state (e.g. "waiting for the appeal text") in RAM by default.
On serverless hosting every request may hit a different instance, and a restart
forgets everything, so the state goes into the same store as the chat history."""
from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StorageKey


class StoreStorage(BaseStorage):
    def __init__(self, store) -> None:
        self.store = store

    @staticmethod
    def _key(key: StorageKey, part: str) -> str:
        return f"fsm:{key.bot_id}:{key.chat_id}:{key.user_id}:{key.thread_id or 0}:{key.destiny}:{part}"

    async def set_state(self, key: StorageKey, state: str | State | None = None) -> None:
        value = state.state if isinstance(state, State) else state
        if value is None:
            await self.store.delete(self._key(key, "state"))
        else:
            await self.store.set(self._key(key, "state"), value)

    async def get_state(self, key: StorageKey) -> str | None:
        return await self.store.get(self._key(key, "state"))

    async def set_data(self, key: StorageKey, data: dict) -> None:
        if data:
            await self.store.set(self._key(key, "data"), data)
        else:
            await self.store.delete(self._key(key, "data"))

    async def get_data(self, key: StorageKey) -> dict:
        return await self.store.get(self._key(key, "data")) or {}

    async def close(self) -> None:
        pass
