"""Suhbat xotirasi — har bir chat uchun xabarlar ro'yxati.

Claude API "stateless": u oldingi xabarlarni eslab qolmaydi. Har safar
butun suhbatni (messages ro'yxatini) qaytadan yuboramiz. Shuning uchun
tarixni o'zimiz saqlaymiz. Hozircha xotirada (RAM) — bot qayta ishga
tushsa o'chadi. 2-3 qadamda buni Redis/PostgreSQL ga ko'chiramiz.

Muhim qoida: tarixga faqat QO'SHAMIZ (append), eski xabarlarni
o'zgartirmaymiz. Tarix juda uzun bo'lsa, butunlay tozalaymiz.
"""
from collections import defaultdict

MAX_MESSAGES = 60  # shundan oshsa suhbat yangidan boshlanadi

_histories: dict[int, list] = defaultdict(list)


def get_history(chat_id: int) -> list:
    history = _histories[chat_id]
    if len(history) > MAX_MESSAGES:
        history.clear()
    return history


def reset(chat_id: int) -> None:
    _histories.pop(chat_id, None)
