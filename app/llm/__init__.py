"""LLM provayderlari — agent siklining modelga bog'liq qismi.

Har bir provayder moduli (anthropic_provider.py, gemini_provider.py) bir xil
funksiyani beradi:

    async def run(history, user_text, *, system, model, settings, max_steps) -> str | None

- Yakuniy javob matnini qaytaradi.
- None qaytarsa: max_steps qadamda javob tayyor bo'lmadi.
- Xatolarni LLMError ga o'giradi (foydalanuvchiga ko'rsatiladigan matn bilan).

`history` — provayderning O'Z formatidagi xabarlar ro'yxati (Claude uchun dict'lar,
Gemini uchun types.Content). Shuning uchun suhbat o'rtasida provayderni
almashtirsangiz, avval /reset qiling.
"""


class LLMError(Exception):
    """Model bilan bog'liq xato. user_message — foydalanuvchiga ko'rsatiladigan matn."""

    def __init__(self, user_message: str):
        super().__init__(user_message)
        self.user_message = user_message
