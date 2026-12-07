"""AGENT LOOP — loyihaning yuragi.

Agent = model + toollar + sikl (loop). Sikl shunday ishlaydi:

  1. Foydalanuvchi xabarini tarixga qo'shamiz.
  2. Butun tarixni + toollar ro'yxatini + system promptni Claude'ga yuboramiz.
  3. Javobning stop_reason'ini tekshiramiz:
       - "tool_use"  -> model tool chaqirmoqchi. Toolni ishga tushiramiz,
                        natijani tarixga qo'shamiz va 2-qadamga qaytamiz.
       - "end_turn"  -> model javobini tugatdi. Matnni foydalanuvchiga beramiz.
       - boshqasi    -> (refusal, max_tokens...) alohida ishlaymiz.
  4. Cheksiz aylanib qolmaslik uchun MAX_STEPS chegarasi bor.

Framework (LangChain va h.k.) aynan shu siklni yashiradi. Biz uni qo'lda
yozyapmiz, shunda har bir qadamni ko'rib, tushunib olasiz.
"""
import logging

import anthropic

from .tools import TOOLS, run_tool

log = logging.getLogger(__name__)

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

_client = anthropic.AsyncAnthropic()  # ANTHROPIC_API_KEY ni muhitdan o'qiydi


async def run_agent(history: list, user_text: str, *, model: str, effort: str) -> str:
    """Bitta foydalanuvchi xabari uchun agent siklini yuritadi va yakuniy matnni qaytaradi.
    `history` joyida (in place) yangilanadi."""
    start_len = len(history)
    history.append({"role": "user", "content": user_text})

    try:
        for step in range(1, MAX_STEPS + 1):
            response = await _client.beta.messages.create(
                model=model,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=history,
                output_config={"effort": effort},
                # Xavfsizlik filtri so'rovni rad etsa, server avtomatik boshqa
                # modelda qayta urinadi (server-side fallback).
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            log.info("qadam=%s stop_reason=%s usage=%s", step, response.stop_reason, response.usage)

            # Model javobini tarixga O'ZGARTIRMASDAN qo'shamiz (thinking bloklari ham shu yerda).
            history.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    result, is_error = run_tool(block.name, block.input)
                    log.info("tool %s(%s) -> %s", block.name, block.input, result[:200])
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                        "is_error": is_error,
                    })
                # Barcha tool natijalari BITTA user xabarida qaytariladi.
                history.append({"role": "user", "content": tool_results})
                continue

            if response.stop_reason == "pause_turn":
                continue  # server o'z ishini davom ettirsin

            if response.stop_reason == "refusal":
                return "Kechirasiz, bu so'rovga javob bera olmayman."

            # end_turn, max_tokens va h.k.: matn bloklarini yig'amiz
            text = "".join(b.text for b in response.content if b.type == "text").strip()
            return text or "(bo'sh javob)"

        return "Kechirasiz, javob tayyorlash juda ko'p qadam oldi. Savolni soddaroq yozib ko'ring."

    except Exception:
        # Xato bo'lsa tarixni boshlang'ich holatiga qaytaramiz, aks holda
        # javobsiz qolgan tool_use keyingi so'rovlarni buzadi.
        del history[start_len:]
        raise
