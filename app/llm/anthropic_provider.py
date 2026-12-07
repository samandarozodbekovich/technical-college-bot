"""Claude (Anthropic) uchun agent sikli.

Sikl:
  1. Foydalanuvchi xabarini tarixga qo'shamiz.
  2. Butun tarixni + toollar ro'yxatini + system promptni Claude'ga yuboramiz.
  3. Javobning stop_reason'ini tekshiramiz:
       - "tool_use"  -> model tool chaqirmoqchi. Toolni ishga tushiramiz,
                        natijani tarixga qo'shamiz va 2-qadamga qaytamiz.
       - "end_turn"  -> model javobini tugatdi. Matnni foydalanuvchiga beramiz.
       - boshqasi    -> (refusal, max_tokens...) alohida ishlaymiz.

anthropic kutubxonasi funksiya ichida import qilinadi: Gemini ishlatayotganlarga
Anthropic kaliti kerak bo'lmasin.
"""
import logging

from ..tools import TOOLS, run_tool
from . import LLMError

log = logging.getLogger(__name__)

_client = None


def _get_client():
    global _client
    if _client is None:
        import anthropic

        _client = anthropic.AsyncAnthropic()  # ANTHROPIC_API_KEY ni muhitdan o'qiydi
    return _client


def _claude_tools() -> list[dict]:
    """Provayderga bog'liq bo'lmagan TOOLS -> Claude formati."""
    return [
        {
            "name": t["name"],
            "description": t["description"],
            "input_schema": t["parameters"],
            "strict": True,
        }
        for t in TOOLS
    ]


async def run(history: list, user_text: str, *, system: str, model: str, settings, max_steps: int) -> str | None:
    import anthropic

    client = _get_client()
    tools = _claude_tools()
    history.append({"role": "user", "content": user_text})

    try:
        for step in range(1, max_steps + 1):
            response = await client.beta.messages.create(
                model=model,
                max_tokens=16000,
                system=system,
                tools=tools,
                messages=history,
                output_config={"effort": settings.claude_effort},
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

        return None

    except anthropic.APIConnectionError as exc:
        log.exception("Claude API'ga ulanib bo'lmadi")
        raise LLMError("Hozir ulanishda muammo bor, birozdan keyin qayta yozing.") from exc
    except anthropic.RateLimitError as exc:
        log.exception("Claude API limiti")
        raise LLMError("Hozir so'rovlar ko'p, bir daqiqadan keyin qayta yozing.") from exc
    except anthropic.APIStatusError as exc:
        log.exception("Claude API xatosi: %s", exc.status_code)
        raise LLMError("Texnik xatolik yuz berdi, birozdan keyin qayta yozing.") from exc
