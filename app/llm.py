"""Gemini klienti — bitta nusxa, butun loyiha uchun (agent, triage, rag)."""
from google import genai
from google.genai import types

_client = None  # birinchi so'rovda yaratiladi; kalitni GEMINI_API_KEY dan o'qiydi


def client() -> genai.Client:
    global _client
    if _client is None:
        # 503 (model band) va 429 (juda tez) vaqtinchalik xatolar: SDK o'zi 3 marta,
        # kutish vaqtini oshirib (exponential backoff) qayta urinadi.
        _client = genai.Client(http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(
            attempts=3, initial_delay=2, http_status_codes=[429, 500, 503])))
    return _client
