"""EVAL'LAR — agentning sifatini o'lchash: python evals/run.py [--judge] [id ...]

Oddiy unit test kod to'g'riligini tekshiradi. Eval esa haqiqiy model bilan
"agent to'g'ri ish qildimi?" ni tekshiradi. Promptni, modelni yoki bilim bazasini
o'zgartirgandan keyin ishga tushiring va natijani avvalgisi bilan solishtiring.

Ikki xil tekshiruv:
  1. Kod bilan (deterministik): qaysi tool chaqirildi, javobda nima bor/yo'q (regex).
  2. --judge: LLM-hakam (LLM-as-judge). Ikkinchi Gemini chaqiruvi savol, tool
     natijalari va javobni ko'rib, "expect" mezoniga mosligini baholaydi.
     Hakam ham xato qilishi mumkin: shubhali natijalarni o'zingiz o'qib chiqing.

Holatlar: evals/cases.json. Har safar haqiqiy suhbatda xato topsangiz
(data/traces.jsonl), uni shu faylga yangi holat qilib qo'shing.
"""
import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from google.genai import types  # noqa: E402

from app.agent import AgentError, run_agent  # noqa: E402
from app.config import load_settings  # noqa: E402
from app.llm import client  # noqa: E402
from app.traces import tool_calls  # noqa: E402

CASES = Path(__file__).with_name("cases.json")

JUDGE = types.GenerateContentConfig(
    system_instruction=(
        "Siz AI yordamchi javoblarini baholovchi hakamsiz. Sizga savol, yordamchi "
        "toollardan olgan ma'lumot va yordamchining javobi beriladi. Javob MEZON ga "
        "to'liq mos bo'lsa pass=true. Qattiqqo'l bo'ling: shubha bo'lsa pass=false."),
    response_mime_type="application/json",
    response_json_schema={"type": "object", "required": ["pass", "reason"], "properties": {
        "pass": {"type": "boolean"}, "reason": {"type": "string"}}},
    temperature=0,
)


def tool_outputs(history) -> str:
    return "\n".join(
        f"[{p.function_response.name}] {json.dumps(p.function_response.response, ensure_ascii=False)[:1500]}"
        for c in history for p in (c.parts or []) if p.function_response)


def check(case: dict, answer: str, called: list[str]) -> list[str]:
    errors = []
    errors += [f"{t} chaqirilmadi" for t in case.get("must_call", []) if t not in called]
    errors += [f"{t} chaqirilmasligi kerak edi" for t in case.get("must_not_call", []) if t in called]
    if "must_match" in case and not re.search(case["must_match"], answer, re.M):
        errors.append(f"javobda /{case['must_match']}/ yo'q")
    if "must_not_match" in case and re.search(case["must_not_match"], answer, re.M | re.I):
        errors.append(f"javobda /{case['must_not_match']}/ bor")
    return errors


async def judge(case: dict, history, answer: str, model: str) -> str | None:
    prompt = (f"SAVOL: {case['q']}\n\nTOOL MA'LUMOTLARI:\n{tool_outputs(history) or '(yo`q)'}\n\n"
              f"JAVOB: {answer}\n\nMEZON: {case['expect']}")
    r = await client().aio.models.generate_content(model=model, contents=prompt, config=JUDGE)
    verdict = json.loads(r.text)
    return None if verdict["pass"] else f"hakam: {verdict['reason']}"


async def main() -> None:
    args = sys.argv[1:]
    use_judge = "--judge" in args
    only = {a for a in args if not a.startswith("--")}
    model = load_settings().model
    cases = [c for c in json.loads(CASES.read_text(encoding="utf-8")) if not only or c["id"] in only]
    passed = 0
    for case in cases:
        history: list = []
        try:
            answer = await run_agent(history, case["q"], model)
        except AgentError as exc:
            print(f"XATO  {case['id']}: {exc}")
            continue
        called = [t["name"] for t in tool_calls(history)]
        errors = check(case, answer, called)
        if use_judge and "expect" in case and not errors:
            errors += [e for e in [await judge(case, history, answer, model)] if e]
        passed += not errors
        print(f"{'OK  ' if not errors else 'FAIL'}  {case['id']:<12} tools={called}")
        if errors:
            print(f"      savol: {case['q']}\n      javob: {answer[:300]}")
            for e in errors:
                print(f"      - {e}")
    print(f"\nNatija: {passed}/{len(cases)} ({100 * passed // max(len(cases), 1)}%)"
          + ("" if use_judge else "   (LLM-hakam bilan: --judge)"))


if __name__ == "__main__":
    asyncio.run(main())
