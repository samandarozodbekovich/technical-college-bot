"""TOOLLAR — agentning "qo'llari".

Model o'zi hech narsa qila olmaydi: u faqat matn yozadi. Tool — bu biz yozgan
oddiy Python funksiya. Biz modelga har bir toolning NOMI, TAVSIFI va qabul
qiladigan PARAMETRLARI (JSON Schema) ni beramiz. Model kerak deb topsa,
"shu toolni shu parametrlar bilan chaqir" deb so'raydi (tool_use bloki),
biz funksiyani ishga tushiramiz va natijani qaytaramiz (tool_result bloki).

Yangi tool qo'shish uchun: funksiya yozing, TOOLS ro'yxatiga sxemasini
qo'shing va HANDLERS lug'atiga ro'yxatdan o'tkazing.

search_knowledge — texnikum ma'lumotlari data/knowledge.md faylidan qidiriladi.
"""
import inspect
import logging
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import rag

log = logging.getLogger(__name__)

KNOWLEDGE_PATH = Path(__file__).resolve().parent.parent / "data" / "knowledge.md"


# ---------- 1) Toollarning o'zi (oddiy Python funksiyalar) ----------

def get_current_time(timezone: str) -> str:
    try:
        now = datetime.now(ZoneInfo(timezone))
    except ZoneInfoNotFoundError:
        raise ValueError(f"Noma'lum vaqt mintaqasi: {timezone}")
    return now.strftime("%Y-%m-%d %H:%M:%S (%A), ") + timezone


def _load_sections() -> list[tuple[str, str]]:
    """knowledge.md ni "## Sarlavha" bo'yicha bo'laklarga ajratadi.
    Fayl HAR SAFAR qaytadan o'qiladi: uni tahrirlasangiz, botni qayta
    ishga tushirmasdan yangi ma'lumot ishlaydi."""
    text = KNOWLEDGE_PATH.read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)  # izohlarni (yo'riqnomani) olib tashlaymiz
    # [kvadrat qavs] — to'ldirilmagan namuna. Modelga umuman ko'rsatmaymiz: promptdagi
    # "buni ma'lumot deb hisoblama" qoidasiga qaraganda kod bilan olib tashlash ishonchliroq
    # (eval'lar modelning namunani haqiqat deb aytib yuborganini ko'rsatdi).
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
    """O'zbek tilida qo'shimchalar ko'p: "yo'nalishlarimiz", "yo'nalishga"...
    Shuning uchun so'zning faqat boshini (5 harf) solishtiramiz (oddiy "stemming").
    Boshqa so'zlar bilan berilgan savollarni embedding qidiruvi topadi (app/rag.py)."""
    words = re.findall(r"[\w'ʻʼ`]+", text.lower())
    return {w[:5] for w in words if len(w) > 2}


def keyword_rank(query: str, sections: list[tuple[str, str]]) -> list[int]:
    """Kalit so'z bo'yicha: faqat mos so'zi bor bo'limlar, eng moslari birinchi."""
    query_stems = _stems(query)
    scores = []
    for title, body in sections:
        title_stems, body_stems = _stems(title), _stems(body)
        # Sarlavhadagi moslik muhimroq, shuning uchun 3 ball.
        scores.append(sum(3 if s in title_stems else 1 if s in body_stems else 0 for s in query_stems))
    return sorted((i for i, sc in enumerate(scores) if sc), key=lambda i: scores[i], reverse=True)


async def search_knowledge(query: str) -> str:
    sections = _load_sections()
    if not sections:
        return "Bilim bazasi hali to'ldirilmagan."
    try:
        semantic = await rag.semantic_rank(query, [f"{t}\n{b}" for t, b in sections])
    except Exception:  # embedding API ishlamasa, kalit so'z qidiruvi yetarli
        log.exception("Embedding qidiruvi ishlamadi")
        semantic = []
    best = rag.rrf(keyword_rank(query, sections), semantic)[:3]
    if not best:
        titles = ", ".join(t for t, _ in sections)
        return f"Mos bo'lim topilmadi. Mavjud bo'limlar: {titles}. Boshqa so'z bilan qidirib ko'ring."
    found = "\n\n".join(f"## {sections[i][0]}\n{sections[i][1]}" for i in best)
    # Baza o'zbekcha; eval'lar ruscha savolga o'zbekcha javob qaytganini ko'rsatdi.
    # Eslatmani natijaning oxiriga qo'yamiz: model eng so'nggi o'qigan matnga ko'proq e'tibor beradi.
    return found + "\n\n(Javobni foydalanuvchi yozgan tilda yozing, kerak bo'lsa tarjima qiling.)"


def escalate_to_human(summary: str) -> str:
    """Tool o'zi hech narsa yubormaydi: hub tarixdagi shu chaqiruvni ko'rib,
    adminga xabar beradi (agent platformalarni bilmasligi kerak)."""
    return ("Admin xabardor qilindi. Foydalanuvchiga mas'ul xodim tez orada "
            "javob berishini ayting.")


# ---------- 2) Modelga beriladigan tavsiflar (JSON Schema) ----------
# Tavsif (description) juda muhim: model toolni QACHON ishlatishni shundan biladi.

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
    """Toolni ishga tushiradi. (natija_matni, xatomi) qaytaradi.
    Xato bo'lsa ham modelga xabar beramiz — u xatodan o'rganib qayta urinishi mumkin."""
    handler = HANDLERS.get(name)
    if handler is None:
        return f"Bunday tool yo'q: {name}", True
    try:
        result = handler(**tool_input)
        if inspect.isawaitable(result):  # tarmoqqa murojaat qiladigan toollar async bo'ladi
            result = await result
        return result, False
    except Exception as exc:  # noqa: BLE001 — xatoni modelga matn sifatida qaytaramiz
        return f"Xato: {exc}", True
