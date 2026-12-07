"""Google Gemini uchun agent sikli (google-genai SDK).

Sikl Claude'dagi bilan bir xil, faqat nomlar boshqacha:

| Claude (Anthropic)                    | Gemini (google-genai)                                |
|---------------------------------------|------------------------------------------------------|
| messages=[...]                        | contents=[...]                                       |
| role "assistant"                      | role "model"                                         |
| system="..."                          | config.system_instruction="..."                      |
| tool: input_schema                    | FunctionDeclaration(parameters_json_schema=...)      |
| stop_reason == "tool_use"             | response.function_calls bo'sh emas                   |
| tool_result bloki                     | types.Part.from_function_response(...)               |

SDK'da "automatic function calling" (AFC) bor — u siklni o'zi yuritadi.
Biz uni ATAYLAB o'chirdik: siklni o'z qo'limiz bilan yozib, har bir qadamni ko'ramiz.
"""
import logging

from ..tools import TOOLS, run_tool
from . import LLMError

log = logging.getLogger(__name__)

_client = None


def _get_client():
    global _client
    if _client is None:
        from google import genai

        _client = genai.Client()  # GEMINI_API_KEY (yoki GOOGLE_API_KEY) ni muhitdan o'qiydi
    return _client


async def run(history: list, user_text: str, *, system: str, model: str, settings, max_steps: int) -> str | None:
    from google.genai import errors, types

    client = _get_client()
    config = types.GenerateContentConfig(
        system_instruction=system,
        tools=[
            types.Tool(
                function_declarations=[
                    types.FunctionDeclaration(
                        name=t["name"],
                        description=t["description"],
                        parameters_json_schema=t["parameters"],
                    )
                    for t in TOOLS
                ]
            )
        ],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    history.append(types.Content(role="user", parts=[types.Part.from_text(text=user_text)]))

    try:
        for step in range(1, max_steps + 1):
            response = await client.aio.models.generate_content(model=model, contents=history, config=config)
            usage = getattr(response, "usage_metadata", None)
            log.info(
                "qadam=%s function_calls=%s tokens(in=%s, out=%s)",
                step,
                [fc.name for fc in (response.function_calls or [])],
                getattr(usage, "prompt_token_count", None),
                getattr(usage, "candidates_token_count", None),
            )

            if not response.candidates or response.candidates[0].content is None:
                log.warning("Gemini bo'sh javob qaytardi: %s", getattr(response, "prompt_feedback", None))
                return "Kechirasiz, bu so'rovga javob bera olmayman."

            # Model javobini tarixga O'ZGARTIRMASDAN qo'shamiz
            # (Gemini 3 "thought signature"lari shu yerda saqlanadi).
            history.append(response.candidates[0].content)

            if response.function_calls:
                parts = []
                for fc in response.function_calls:
                    args = dict(fc.args or {})
                    result, is_error = run_tool(fc.name, args)
                    log.info("tool %s(%s) -> %s", fc.name, args, result[:200])
                    parts.append(
                        types.Part.from_function_response(
                            name=fc.name,
                            id=fc.id,
                            response={"error": result} if is_error else {"result": result},
                        )
                    )
                # Barcha tool natijalari BITTA user xabarida qaytariladi.
                history.append(types.Content(role="user", parts=parts))
                continue

            return (response.text or "").strip() or "(bo'sh javob)"

        return None

    except errors.ClientError as exc:
        log.exception("Gemini API xatosi: %s", exc.code)
        if exc.code == 429:
            raise LLMError("Bepul limit tugadi yoki so'rovlar juda tez. Bir daqiqadan keyin qayta yozing.") from exc
        if "API_KEY_INVALID" in str(exc) or exc.code == 403:
            raise LLMError("Gemini API kaliti noto'g'ri yoki ruxsat yo'q. .env dagi GEMINI_API_KEY ni tekshiring.") from exc
        raise LLMError("Texnik xatolik yuz berdi, birozdan keyin qayta yozing.") from exc
    except errors.ServerError as exc:
        log.exception("Gemini server xatosi: %s", exc.code)
        raise LLMError("Gemini serverida muammo, birozdan keyin qayta yozing.") from exc
    except errors.APIError as exc:
        log.exception("Gemini API xatosi")
        raise LLMError("Texnik xatolik yuz berdi, birozdan keyin qayta yozing.") from exc
    except Exception as exc:
        # Tarmoq xatolari (google-genai ichida httpx ishlatiladi).
        log.exception("Gemini'ga ulanib bo'lmadi")
        raise LLMError("Hozir ulanishda muammo bor, birozdan keyin qayta yozing.") from exc
