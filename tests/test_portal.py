import asyncio
from types import SimpleNamespace

from aiogram import Bot, Dispatcher
from fastapi.testclient import TestClient

import admin
from app import portal
from app.database import db
from app.platforms.telegram.menu import menu_router

sent = []  # (chat_id, text) of every message the fake bot "sent"


class FakeBot(Bot):
    async def __call__(self, method, request_timeout=None):
        if type(method).__name__ == "SendMessage":
            sent.append((method.chat_id, method.text))


def login(client, username, password):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=False)


def test_one_login_page_for_admin_and_staff():
    db.set_admin("boss", "admin-parol-1")
    client = TestClient(admin.app)
    # The admin creates a staff member in the panel; the password is stored as a hash.
    assert login(client, "boss", "admin-parol-1").headers["location"] == "/admin"
    r = client.post("/admin/staff/create", data={"full_name": "Vali Karimov", "username": "vali",
                                                 "password_hash": "xodim-parol", "telegram_id": "501",
                                                 "is_active": "y"}, follow_redirects=False)
    assert r.status_code == 302
    vali = db.check_staff("vali", "xodim-parol")
    assert vali.telegram_id == 501
    client.post(f"/admin/staff/edit/{vali.id}", data={"full_name": "Vali K.", "username": "vali",
                                                      "password_hash": "", "telegram_id": "501", "is_active": "y"})
    assert db.check_staff("vali", "xodim-parol").full_name == "Vali K."  # empty password = unchanged

    staff = TestClient(admin.app)
    assert login(staff, "vali", "noto'g'ri").status_code == 401
    assert login(staff, "vali", "xodim-parol").headers["location"] == "/staff"
    assert staff.get("/staff").status_code == 200
    assert staff.get("/admin/", follow_redirects=False).headers["location"].endswith("/admin/login")
    assert TestClient(admin.app).get("/staff", follow_redirects=False).headers["location"] == "/login"


def test_dislike_assigns_notifies_and_site_reply():
    for name, tg in (("a1", 601), ("a2", 602)):
        with db.session() as s:
            s.add(db.Staff(full_name=name, username=name, password_hash=db.hash_password("parol-123"),
                           telegram_id=tg))
            s.commit()
    with db.session() as s:  # only these two are active for this test
        for st in s.scalars(db.select(db.Staff).where(db.Staff.username.not_in(["a1", "a2"]))):
            st.is_active = False
        s.commit()

    async def run():
        bot = FakeBot("1:test")
        portal.bot = bot
        dp = Dispatcher()
        dp.include_router(menu_router(SimpleNamespace(bot=bot, settings=SimpleNamespace(admin_chat_id=-100)), None))
        db.touch_user(77, "Ali", "ali")
        db.update_user(77, lang="uz")
        ids = [db.add_appeal(77, f"Savol {i}") for i in range(3)]
        for n, appeal_id in enumerate(ids):  # the user presses 👎 under three AI answers
            cb = {"id": str(n), "chat_instance": "x", "data": f"fb:no:{appeal_id}",
                  "from": {"id": 77, "is_bot": False, "first_name": "Ali"},
                  "message": {"message_id": 5, "date": 1, "chat": {"id": 77, "type": "private"}, "text": "AI"}}
            await dp.feed_raw_update(bot, {"update_id": n, "callback_query": cb})
        # The staff member answers in Telegram by replying to the bot's message.
        reply = {"message_id": 9, "date": 1, "text": "Javob telegramdan", "chat": {"id": 601, "type": "private"},
                 "from": {"id": 601, "is_bot": False, "first_name": "a1"},
                 "reply_to_message": {"message_id": 8, "date": 1, "chat": {"id": 601, "type": "private"},
                                      "text": f"#m{ids[2]} · 👎 AI JAVOBI QONIQARSIZ"}}
        await dp.feed_raw_update(bot, {"update_id": 10, "message": reply})
        return ids

    ids = asyncio.run(run())
    assigned = [a.staff.full_name for a in sorted(db.appeals(), key=lambda a: a.id) if a.id in ids]
    assert assigned == ["a1", "a2", "a1"]  # evenly shared
    notified = [chat for chat, text in sent if text and text.startswith(f"#m{ids[0]} ")]
    assert sorted(notified) == [-100, 601]  # admin chat + the assigned staff member

    client = TestClient(admin.app)
    login(client, "a2", "parol-123")
    page = client.get("/staff?f=open").text
    assert "Savol 0" in page and "Savol 2" not in page
    client.post(f"/staff/{ids[1]}", data={"text": "Ha, bor."})
    assert (77, f"📩 Murojaatingizga (№{ids[1]}) javob:\n\nHa, bor.") in sent
    appeal = db.update_appeal(ids[1])
    assert appeal.answered and appeal.reply == "Ha, bor."
    assert "Savol 1" not in client.get("/staff?f=open").text  # answered -> not in "waiting"
    assert (77, f"📩 Murojaatingizga (№{ids[2]}) javob:\n\nJavob telegramdan") in sent
