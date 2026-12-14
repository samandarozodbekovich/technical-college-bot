import asyncio
import sys
from types import SimpleNamespace

from aiogram import Bot, Dispatcher
from aiogram.dispatcher.event.bases import UNHANDLED

from app.database import db
from app.platforms.telegram.menu import main_kb, match_button, menu_router

sys.argv = ["seed.py", "--reset"]
from scripts import seed  # noqa: E402

seed.main()  # conftest: temporary database


def test_seed_and_render():
    nine, _, ten = db.admissions()
    a, dirs = db.admission(nine.id)
    assert len(dirs) == 9
    text = db.render_admission(a, dirs, "ru")
    assert "Электромонтёр (2 г., дневное, грант)" in text and "my.edu.uz" in text
    assert "28-dekabrdan" in db.render_admission(*db.admission(ten.id), "uz")


def test_buttons_match_both_languages():
    assert match_button(SimpleNamespace(text="📞 Kontaktlar")) == {"action": "kontakt"}
    assert match_button(SimpleNamespace(text="🎓 Приём 2027/2028")) == {"action": "qabul"}
    assert match_button(SimpleNamespace(text="Для 10-классов"))["action"] == "admission"
    assert match_button(SimpleNamespace(text="Yotoqxona bormi?")) is False  # -> AI


def test_qabul_submenu_and_receptions():
    assert match_button(SimpleNamespace(text="📅 Qabul")) == {"action": "kunlar"}
    assert match_button(SimpleNamespace(text="🕘 Дни приёма")) == {"action": "rahbar"}
    assert len(db.receptions()) == 4  # from seed.json
    text = db.render_receptions("uz")
    assert text.startswith("👤 Bozorov Sadriddin Nematovich\n💼 Lavozimi: Direktor\n"
                           "📅 Qabul kuni: Seshanba–Juma\n🕘 Vaqti: 08:00–17:00")
    assert "День приёма: Вторник–Пятница" in db.render_receptions("ru")


def test_ai_sees_db_sections():
    titles = [t for t, _ in db.knowledge_sections()]
    assert len(titles) == 4 and titles[-1].startswith("Rahbariyat")


def test_admin_password():
    assert db.set_admin("admin", "parol12345") is True
    assert db.set_admin("admin", "yangi-parol") is False  # second time: the password is updated
    assert db.check_admin("admin", "yangi-parol") and not db.check_admin("admin", "parol12345")
    assert not db.check_admin("boshqa", "yangi-parol")


def test_appeal_feedback():
    db.touch_user(7, "Ali", None)
    appeal_id = db.add_appeal(7, "Stipendiya bormi?")
    db.update_appeal(appeal_id, ai_answer="Ha", helpful=False)
    with db.session() as s:
        appeal = s.get(db.Appeal, appeal_id)
    assert (appeal.ai_answer, appeal.helpful) == ("Ha", False)


def test_cancel_returns_to_menu_with_and_without_state():
    """After a bot restart the FSM state is lost, but the user still has the "Cancel" button."""
    sent = []

    class FakeBot(Bot):
        async def __call__(self, method, request_timeout=None):
            sent.append(method)

    async def run():
        bot = FakeBot("1:test")
        dp = Dispatcher()
        dp.include_router(menu_router(SimpleNamespace(bot=bot, settings=SimpleNamespace(admin_chat_id=0)), None))

        async def press(text):
            message = {"message_id": 1, "date": 0, "text": text, "chat": {"id": 55, "type": "private"},
                       "from": {"id": 55, "is_bot": False, "first_name": "Ali"}}
            return await dp.feed_raw_update(bot, {"update_id": 1, "message": message})

        await press("❌ Bekor qilish")  # no state (after a restart)
        await press("✍️ Murojaat qilish")
        await press("❌ Bekor qilish")  # with state
        assert await press("Yotoqxona bormi?") is UNHANDLED  # state cleared -> AI

    asyncio.run(run())
    assert [m.reply_markup == main_kb("uz") for m in sent] == [True, False, True]
