"""TOOLLAR — agentning "qo'llari".

Model o'zi hech narsa qila olmaydi: u faqat matn yozadi. Tool — bu biz yozgan
oddiy Python funksiya. Biz modelga har bir toolning NOMI, TAVSIFI va qabul
qiladigan PARAMETRLARI (JSON Schema) ni beramiz. Model kerak deb topsa,
"shu toolni shu parametrlar bilan chaqir" deb so'raydi (tool_use bloki),
biz funksiyani ishga tushiramiz va natijani qaytaramiz (tool_result bloki).

Yangi tool qo'shish uchun: funksiya yozing, TOOLS ro'yxatiga sxemasini
qo'shing va HANDLERS lug'atiga ro'yxatdan o'tkazing.
"""
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

FAQ_PATH = Path(__file__).resolve().parent.parent / "data" / "faq.json"


# ---------- 1) Toollarning o'zi (oddiy Python funksiyalar) ----------

def get_current_time(timezone: str) -> str:
    try:
        now = datetime.now(ZoneInfo(timezone))
    except ZoneInfoNotFoundError:
        raise ValueError(f"Noma'lum vaqt mintaqasi: {timezone}")
    return now.strftime("%Y-%m-%d %H:%M:%S (%A), ") + timezone


def search_faq(query: str) -> str:
    """Juda oddiy qidiruv: so'zlar mos kelishiga qarab. Keyin buni
    PostgreSQL yoki vektor qidiruv bilan almashtiramiz."""
    items = json.loads(FAQ_PATH.read_text(encoding="utf-8"))
    words = {w for w in query.lower().split() if len(w) > 2}
    scored = []
    for item in items:
        text = (item["question"] + " " + item["answer"]).lower()
        score = sum(1 for w in words if w in text)
        if score:
            scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored:
        return "FAQ'da mos javob topilmadi."
    return json.dumps([item for _, item in scored[:3]], ensure_ascii=False)


# ---------- 2) Modelga beriladigan tavsiflar (JSON Schema) ----------
# Tavsif (description) juda muhim: model toolni QACHON ishlatishni shundan biladi.
# Bu ro'yxat PROVAYDERGA BOG'LIQ EMAS: {name, description, parameters}. Har bir
# provayder (app/llm/...) uni o'z formatiga o'giradi: Claude -> input_schema,
# Gemini -> FunctionDeclaration(parameters_json_schema)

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
        "name": "search_faq",
        "description": (
            "Biznesning tez-tez beriladigan savollar (FAQ) bazasidan qidiradi: ish vaqti, "
            "yetkazib berish, to'lov, qaytarish va h.k. Mijoz biznes haqida so'raganda "
            "javob berishdan OLDIN albatta shu toolni ishlating va faqat topilgan "
            "ma'lumotga tayaning."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Qidiruv so'zlari."}
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
]

HANDLERS = {
    "get_current_time": get_current_time,
    "search_faq": search_faq,
}


def run_tool(name: str, tool_input: dict) -> tuple[str, bool]:
    """Toolni ishga tushiradi. (natija_matni, xatomi) qaytaradi.
    Xato bo'lsa ham modelga xabar beramiz — u xatodan o'rganib qayta urinishi mumkin."""
    handler = HANDLERS.get(name)
    if handler is None:
        return f"Bunday tool yo'q: {name}", True
    try:
        return handler(**tool_input), False
    except Exception as exc:  # noqa: BLE001 — xatoni modelga matn sifatida qaytaramiz
        return f"Xato: {exc}", True
