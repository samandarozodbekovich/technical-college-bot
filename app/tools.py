"""TOOLS — the agent's "hands".

The model cannot do anything by itself: it only writes text. A tool is an ordinary
Python function we wrote. We give the model each tool's NAME, DESCRIPTION and the
PARAMETERS it accepts (JSON Schema). When the model decides it needs one, it asks
"call this tool with these arguments" (a function call); we run the function and
send back the result (a function response).

To add a tool: write the function, add its schema to TOOLS and register it in
the HANDLERS dict.

search_knowledge — searches the college information in data/knowledge.md.

Tool descriptions and results are model-facing text and are kept in Uzbek on purpose.
"""
import inspect
import logging
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import rag
from .database import db

log = logging.getLogger(__name__)

KNOWLEDGE_PATH = Path(__file__).resolve().parent.parent / "data" / "knowledge.md"


# ---------- 1) The tools themselves (plain Python functions) ----------

def get_current_time(timezone: str) -> str:
    try:
        now = datetime.now(ZoneInfo(timezone))
    except ZoneInfoNotFoundError:
        raise ValueError(f"Noma'lum vaqt mintaqasi: {timezone}")
    return now.strftime("%Y-%m-%d %H:%M:%S (%A), ") + timezone


def _load_sections() -> list[tuple[str, str]]:
    """Splits knowledge.md into sections by "## Heading".
    The file is re-read EVERY time: edit it and the new data works without
    restarting the bot."""
    text = KNOWLEDGE_PATH.read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)  # strip HTML comments (the editing guide)
    # [square brackets] mark an unfilled placeholder. We never show it to the model: removing
    # it in code is more reliable than a "don't treat this as data" rule in the prompt
    # (the evals showed the model stating placeholders as facts).
    text = re.sub(r"\[[^\]\n]*\]", "(ma'lumot kiritilmagan)", text)
    sections, title, lines = [], None, []
    for line in text.splitlines():
        if line.startswith("## "):
            if title:
                sections.append((title, "\n".join(lines).strip()))
            title, lines = line[3:].strip(), []
        elif title is not None:
            lines.append(line)
    if title:
        sections.append((title, "\n".join(lines).strip()))
    return [(t, body) for t, body in sections if body]


def _stems(text: str) -> set[str]:
    """Uzbek has many suffixes: "yo'nalishlarimiz", "yo'nalishga"...
    So we compare only the start of each word (5 letters), a simple "stemming".
    Questions phrased in other words are found by embedding search (app/rag.py)."""
    words = re.findall(r"[\w'ʻʼ`]+", text.lower())
    return {w[:5] for w in words if len(w) > 2}


def keyword_rank(query: str, sections: list[tuple[str, str]]) -> list[int]:
    """Keyword ranking: only sections sharing a word, best matches first."""
    query_stems = _stems(query)
    scores = []
    for title, body in sections:
        title_stems, body_stems = _stems(title), _stems(body)
        # A match in the heading matters more, so it scores 3.
        scores.append(sum(3 if s in title_stems else 1 if s in body_stems else 0 for s in query_stems))
    return sorted((i for i, sc in enumerate(scores) if sc), key=lambda i: scores[i], reverse=True)


async def search_knowledge(query: str) -> str:
    sections = _load_sections() + db.knowledge_sections()  # plus the admission data from the menu DB
    if not sections:
        return "Bilim bazasi hali to'ldirilmagan."
    try:
        semantic = await rag.semantic_rank(query, [f"{t}\n{b}" for t, b in sections])
    except Exception:  # if the embedding API fails, keyword search is enough
        log.exception("Embedding search failed")
        semantic = []
    best = rag.rrf(keyword_rank(query, sections), semantic)[:3]
    if not best:
        titles = ", ".join(t for t, _ in sections)
        return f"Mos bo'lim topilmadi. Mavjud bo'limlar: {titles}. Boshqa so'z bilan qidirib ko'ring."
    found = "\n\n".join(f"## {sections[i][0]}\n{sections[i][1]}" for i in best)
    # The knowledge base is Uzbek; the evals showed Uzbek answers to Russian questions.
    # The reminder goes at the end of the result: the model pays more attention to what it read last.
    return found + "\n\n(Javobni foydalanuvchi yozgan tilda yozing, kerak bo'lsa tarjima qiling.)"


def escalate_to_human(summary: str) -> str:
    """The tool itself sends nothing: the hub sees this call in the history and
    notifies the admin (the agent must not know about platforms)."""
    return ("Admin xabardor qilindi. Foydalanuvchiga mas'ul xodim tez orada "
            "javob berishini ayting.")


# ---------- 2) Descriptions given to the model (JSON Schema) ----------
# The description matters a lot: it is how the model knows WHEN to use the tool.

TOOLS = [
    {
        "name": "get_current_time",
        "description": (
            "Berilgan IANA vaqt mintaqasidagi hozirgi sana va vaqtni qaytaradi. "
            "Foydalanuvchi vaqt, sana yoki hafta kuni haqida so'raganda ishlating."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "timezone": {
                    "type": "string",
                    "description": "IANA nomi, masalan 'Asia/Tashkent' yoki 'Europe/London'.",
                }
            },
            "required": ["timezone"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_knowledge",
        "description": (
            "Texnikumning bilim bazasidan (data/knowledge.md) qidiradi: yo'nalishlar, "
            "qabul, hujjatlar, to'lov-kontrakt, manzil, ish vaqti, kontaktlar (admin, "
            "qabul komissiyasi) va h.k. Texnikum haqidagi HAR QANDAY savolga javob "
            "berishdan OLDIN shu toolni ishlating va faqat topilgan ma'lumotga tayaning. "
            "Topilmasa, boshqa so'zlar bilan yana bir marta qidirib ko'ring."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Qidiruv so'zlari, masalan 'qabul hujjatlar' yoki 'admin telefon'."}
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "escalate_to_human",
        "description": (
            "Savolni texnikumning mas'ul xodimiga (adminga) uzatadi. Quyidagi hollarda "
            "ishlating: foydalanuvchi aniq odam/operator bilan gaplashmoqchi; bilim "
            "bazasida javob yo'q va savol muhim (hujjat, to'lov, shikoyat); foydalanuvchi "
            "norozi yoki asabiy. Oddiy savollar uchun ISHLATMANG."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "Admin uchun 1-2 gaplik xulosa: kim, nima so'radi, nima kerak."}
            },
            "required": ["summary"],
            "additionalProperties": False,
        },
    },
]

HANDLERS = {
    "get_current_time": get_current_time,
    "search_knowledge": search_knowledge,
    "escalate_to_human": escalate_to_human,
}


async def run_tool(name: str, tool_input: dict) -> tuple[str, bool]:
    """Runs a tool. Returns (result_text, is_error).
    Errors are reported to the model too — it can learn from them and retry."""
    handler = HANDLERS.get(name)
    if handler is None:
        return f"Bunday tool yo'q: {name}", True
    try:
        result = handler(**tool_input)
        if inspect.isawaitable(result):  # tools that call the network are async
            result = await result
        return result, False
    except Exception as exc:  # noqa: BLE001 — return the error to the model as text
        return f"Xato: {exc}", True
