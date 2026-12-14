"""Gemini client — one shared instance for the whole project (agent, triage, rag)."""
from google import genai
from google.genai import types

_client = None  # created on first use; reads the key from GEMINI_API_KEY


def client() -> genai.Client:
    global _client
    if _client is None:
        # 503 (model busy) and 429 (too fast) are transient: the SDK retries 3 times
        # with a growing delay (exponential backoff).
        _client = genai.Client(http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(
            attempts=3, initial_delay=2, http_status_codes=[429, 500, 503])))
    return _client
