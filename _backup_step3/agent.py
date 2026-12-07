"""AGENT LOOP — loyihaning yuragi.

Agent = model + toollar + sikl (loop). Sikl shunday ishlaydi:

  1. Foydalanuvchi xabarini tarixga qo'shamiz.
  2. Butun tarixni + toollar ro'yxatini + system promptni modelga yuboramiz.
  3. Javobni tekshiramiz:
       - model tool chaqirmoqchi -> toolni ishga tushiramiz, natijani tarixga
                                    qo'shamiz va 2-qadamga qaytamiz.
       - model javobini tugatdi  -> matnni foydalanuvchiga beramiz.
  4. Cheksiz aylanib qolmaslik uchun MAX_STEPS chegarasi bor.

Siklning o'zi har bir provayder uchun app/llm/ papkasida yozilgan
(anthropic_provider.py, gemini_provider.py). Qaysi biri ishlashini .env dagi
LLM_PROVIDER belgilaydi. Bu fayl esa umumiy qismni saqlaydi: system prompt,
qadamlar chegarasi va xatoda tarixni tiklash.

Framework (LangChain va h.k.) aynan shu siklni yashiradi. Biz uni qo'lda
yozyapmiz, shunda har bir qadamni ko'rib, tushunib olasiz.
"""
import importlib
import logging

from .llm import LLMError

log = logging.getLogger(__name__)

__all__ = ["LLMError", "MAX_STEPS", "SYSTEM_PROMPT", "run_agent"]

MAX_STEPS = 10

# SYSTEM PROMPT — agentning "ish yo'riqnomasi". U har bir so'rovda yuboriladi va
# model kim ekanini, qanday ohangda gapirishini, nima qilmasligini belgilaydi.
SYSTEM_PROMPT = """Siz kichik onlayn do'konning ijtimoiy tarmoqlardagi yordamchisisiz.
Mijozlarga Telegram orqali javob berasiz.

Qoidalar:
- Mijoz qaysi tilda yozsa, o'sha tilda javob bering (odatda o'zbekcha).
- Qisqa, samimiy va aniq javob bering: 1-4 gap yetarli.
- Biznes haqidagi savollarga (narx, yetkazib berish, to'lov, ish vaqti) faqat
  search_faq tooli topgan ma'lumot asosida javob bering. Topilmasa, to'qib
  chiqarmang: "Bu haqda menejerimiz tez orada javob beradi" deng.
- Telegram oddiy matn ko'rsatadi: Markdown belgilarini (**, #) ishlatmang."""

PROVIDERS = {
    "gemini": ".llm.gemini_provider",
    "anthropic": ".llm.anthropic_provider",
}


async def run_agent(history: list, user_text: str, settings) -> str:
    """Bitta foydalanuvchi xabari uchun agent siklini yuritadi va yakuniy matnni qaytaradi.
    `history` joyida (in place) yangilanadi. Xatolar LLMError sifatida chiqadi."""
    start_len = len(history)
    provider = importlib.import_module(PROVIDERS[settings.provider], __package__)
    try:
        result = await provider.run(
            history,
            user_text,
            system=SYSTEM_PROMPT,
            model=settings.model,
            settings=settings,
            max_steps=MAX_STEPS,
        )
    except Exception:
        # Xato bo'lsa tarixni boshlang'ich holatiga qaytaramiz, aks holda
        # javobsiz qolgan tool chaqiruvi keyingi so'rovlarni buzadi.
        del history[start_len:]
        raise
    if result is None:
        return "Kechirasiz, javob tayyorlash juda ko'p qadam oldi. Savolni soddaroq yozib ko'ring."
    return result
