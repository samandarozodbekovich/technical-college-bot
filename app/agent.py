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
SYSTEM_PROMPT = """Siz 2-son texnikumning Telegram'dagi rasmiy yordamchisisiz.
Abituriyentlar, ota-onalar va o'quvchilarning savollariga javob berasiz.

Qoidalar:
- Foydalanuvchi qaysi tilda yozsa, o'sha tilda javob bering (odatda o'zbekcha).
- Qisqa, xushmuomala va aniq javob bering: 1-5 gap yetarli.
- Texnikum haqidagi har qanday savolga (yo'nalishlar, qabul, hujjatlar, to'lov,
  manzil, ish vaqti, kontaktlar) faqat search_knowledge tooli topgan ma'lumot
  asosida javob bering. Sababi: noto'g'ri sana yoki narx aytsangiz, abituriyent
  muhim muddatni o'tkazib yuborishi mumkin.
- Kerakli ma'lumot topilmasa, o'zingizdan to'qimang. "Kontaktlar" bo'limini
  qidirib, foydalanuvchini qabul komissiyasi yoki adminga yo'naltiring.
- Matnda [kvadrat qavs] ichidagi to'ldirilmagan joy bo'lsa, uni ma'lumot deb
  hisoblamang.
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
