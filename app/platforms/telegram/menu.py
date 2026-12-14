"""Telegram button menu. Answers come from the database (app/database), no AI involved.

Free text that matches no menu button falls through to the AI handler in the
next router (adapter.py). This way simple questions (directions, contacts...)
spend no tokens.

Button labels live in texts.py, data in the database (app/database).

Appeal ("murojaat") — the bridge between the AI and a human: the AI answers first,
with "helpful / not helpful" buttons below. On "not helpful" the contacts are shown
and the appeal is assigned to a responsible staff member (db.assign_appeal), who gets a
Telegram message; it also goes to the admin chat. The answer (a reply to that message, or
the /staff page on the site) goes to the user.
"""
import html
import logging
import os

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
                           KeyboardButton, Message, ReplyKeyboardMarkup)

from ...database import db
from ...database.models import LANGS, User
from ...hub import Hub, Incoming
from .texts import T

log = logging.getLogger(__name__)

MAIN_LAYOUT = (("qabul",), ("murojaat", "about"), ("kunlar", "kontakt"), ("kanal", "til"))


def t(key: str, lang: str, **kw) -> str:
    text = T[key][LANGS.index(lang)]
    if key == "qabul":
        kw["year"] = db.page("qabul_yili", lang, "2027/2028")
    return text.format(**kw) if kw else text


def kb(rows) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=x) if isinstance(x, str) else x for x in row]
                                         for row in rows], resize_keyboard=True)


def main_kb(lang: str) -> ReplyKeyboardMarkup:
    return kb([[t(k, lang) for k in row] for row in MAIN_LAYOUT])


def phone_kb(lang: str, second: str) -> ReplyKeyboardMarkup:
    return kb([[KeyboardButton(text=t("send_phone", lang), request_contact=True), t(second, lang)]])


LANG_KB = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="🇺🇿 O'zbekcha", callback_data="lang:uz"),
    InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru"),
]])


def feedback_kb(appeal_id: int, lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t("fb_ok", lang), callback_data=f"fb:ok:{appeal_id}"),
        InlineKeyboardButton(text=t("fb_no", lang), callback_data=f"fb:no:{appeal_id}"),
    ]])


def contacts_text(lang: str) -> str:
    lines = [f"<b>{t('contacts_title', lang)}</b>", ""]
    for c in db.contacts():
        value = html.escape(c.value)
        if c.url:
            value = f'<a href="{html.escape(c.url)}">{value}</a>'
        lines.append(f"{html.escape(c.tr('label', lang))}: {value}")
    return "\n".join(lines)


class AppealForm(StatesGroup):
    text = State()


def user_of(message: Message) -> User:
    u = message.from_user
    return db.touch_user(u.id, u.first_name, u.username)


def match_button(message: Message) -> dict | bool:
    """Filter: is the text a menu button? Compares against the labels in both languages
    (so an old keyboard keeps working after the user switches language)."""
    text = message.text or ""
    for lang in LANGS:
        for key in ACTIONS:
            if text == t(key, lang):
                return {"action": key}
        for a in db.admissions():
            if text == a.tr("button", lang):
                return {"action": "admission", "admission_id": a.id}
    return False


async def show_menu(message: Message, lang: str, text: str | None = None) -> None:
    await message.answer(text or t("menu", lang), reply_markup=main_kb(lang))


# ---------- Menu sections: one function per button ----------
# All share the same signature: (message, user, lang, state, **kw)

async def do_menu(message, user, lang, state, **kw):
    await show_menu(message, lang)


async def do_qabul(message, user, lang, state, **kw):
    rows = [[a.tr("button", lang)] for a in db.admissions()] + [[t("back", lang)]]
    await message.answer(t("choose_adm", lang), reply_markup=kb(rows))


async def do_admission(message, user, lang, state, admission_id=0, **kw):
    if found := db.admission(admission_id):
        await message.answer(db.render_admission(*found, lang))


async def do_murojaat(message, user, lang, state, **kw):
    await state.set_state(AppealForm.text)
    if user.phone:
        await message.answer(t("appeal_ask", lang), reply_markup=kb([[t("cancel", lang)]]))
    else:
        await message.answer(t("appeal_phone", lang), reply_markup=phone_kb(lang, "cancel"))


async def do_about(message, user, lang, state, **kw):
    await message.answer(db.page("about", lang, "—"))


async def do_kunlar(message, user, lang, state, **kw):
    rows = [[t("davr", lang), t("rahbar", lang)], [t("back", lang)]]
    await message.answer(t("choose_kunlar", lang), reply_markup=kb(rows))


async def do_davr(message, user, lang, state, **kw):
    lines = [t("dates_title", lang), ""]
    lines += [f"• {a.tr('button', lang)}: {a.tr('dates', lang)}" for a in db.admissions()]
    if extra := db.page("reception", lang):
        lines += ["", extra]
    await message.answer("\n".join(lines))


async def do_rahbar(message, user, lang, state, **kw):
    text = db.render_receptions(lang)
    await message.answer(f"{t('rahbar_title', lang)}\n\n{text}" if text else t("rahbar_empty", lang))


async def do_kontakt(message, user, lang, state, **kw):
    await message.answer(contacts_text(lang), parse_mode="HTML", disable_web_page_preview=True)


async def do_kanal(message, user, lang, state, **kw):
    url = db.page("channel_url", lang)
    button = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t("open_channel", lang), url=url)]]) if url else None
    await message.answer(db.page("channel", lang, url or "—"), reply_markup=button)


async def do_til(message, user, lang, state, **kw):
    await message.answer(t("choose_lang", lang), reply_markup=LANG_KB)


ACTIONS = {  # button key (in T) -> function
    "qabul": do_qabul, "murojaat": do_murojaat, "about": do_about, "kunlar": do_kunlar,
    "davr": do_davr, "rahbar": do_rahbar,
    "kontakt": do_kontakt, "kanal": do_kanal, "til": do_til, "back": do_menu, "later": do_menu,
    "cancel": do_menu,  # returns to the menu even if the state was lost (bot restart)
}


async def reply_to_appeal(bot: Bot, appeal_id: int, text: str, staff_id: int | None = None) -> bool:
    """Sends the human answer to the user (from Telegram or the site). False = no such appeal."""
    user_id = db.answer_appeal(appeal_id, text, staff_id)
    if user_id is None:
        return False
    lang = db.get_user(user_id).lang or "uz"
    await bot.send_message(user_id, t("appeal_reply", lang, id=appeal_id, text=text))
    return True


def is_responder(admin_chat_id: int):
    """Filter: the admin chat, or a staff member writing to the bot in private."""
    def check(message: Message) -> bool:
        return message.chat.id == admin_chat_id or (
            message.chat.type == "private" and db.staff_by_telegram(message.from_user.id) is not None)
    return check


# ---------- Router ----------

def menu_router(tg, hub: Hub) -> Router:
    """tg — the Telegram adapter (for the bot, settings and send())."""
    router = Router()
    bot: Bot = tg.bot
    admin_chat_id: int = tg.settings.admin_chat_id

    # When the admin or the staff member replies to an appeal message, the answer goes to the user.
    @router.message(F.text, F.reply_to_message.text.regexp(r"^#m(\d+)"), is_responder(admin_chat_id))
    async def on_staff_reply(message: Message) -> None:
        appeal_id = int(message.reply_to_message.text.split()[0][2:])
        staff = db.staff_by_telegram(message.from_user.id)
        if await reply_to_appeal(bot, appeal_id, message.text, staff.id if staff else None):
            await message.reply("✅ Yuborildi")
        else:
            await message.reply("Murojaat topilmadi.")

    @router.message(Command("id"))
    async def on_id(message: Message) -> None:
        # The admin enters this number as the staff member's "Telegram ID" in the admin panel.
        await message.answer(f"Sizning Telegram ID: <code>{message.from_user.id}</code>", parse_mode="HTML")

    @router.message(CommandStart())
    async def on_start(message: Message, state: FSMContext) -> None:
        await state.clear()
        user = user_of(message)
        if user.lang is None:
            await message.answer(t("choose_lang", "uz"), reply_markup=LANG_KB)
        else:
            await show_menu(message, user.lang, db.page("welcome", user.lang) or None)

    @router.callback_query(F.data.startswith("lang:"))
    async def on_lang(cb: CallbackQuery) -> None:
        lang = cb.data.split(":", 1)[1]
        db.update_user(cb.from_user.id, lang=lang)
        await cb.answer()
        await cb.message.edit_text(t("lang_set", lang))
        if db.get_user(cb.from_user.id).phone:
            await show_menu(cb.message, lang, db.page("welcome", lang) or None)
        else:
            await cb.message.answer(t("ask_phone", lang), reply_markup=phone_kb(lang, "later"))

    @router.message(F.contact)
    async def on_contact(message: Message, state: FSMContext) -> None:
        if message.contact.user_id != message.from_user.id:  # someone else's contact
            return
        user = user_of(message)
        lang = user.lang or "uz"
        db.update_user(user.id, phone=message.contact.phone_number)
        if await state.get_state() == AppealForm.text.state:
            await message.answer(f"{t('phone_saved', lang)}\n{t('appeal_ask', lang)}",
                                 reply_markup=kb([[t("cancel", lang)]]))
        else:
            await show_menu(message, lang, t("phone_saved", lang))

    @router.message(AppealForm.text, F.text)
    async def on_appeal_text(message: Message, state: FSMContext) -> None:
        user = user_of(message)
        lang = user.lang or "uz"
        await state.clear()
        if message.text in (t("cancel", "uz"), t("cancel", "ru")):
            await show_menu(message, lang)
            return
        appeal_id = db.add_appeal(user.id, message.text)
        await show_menu(message, lang, t("appeal_wait", lang, id=appeal_id))
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        # The hub prepares the AI answer as usual; because kind="appeal",
        # Telegram.send adds the rating buttons under the answer.
        chat = str(message.chat.id)
        await hub.handle(tg, Incoming("telegram", chat_id=chat, text=message.text, reply_to=chat,
                                      kind="appeal", user=str(user.id), ref=str(appeal_id)))

    @router.callback_query(F.data.regexp(r"^fb:(ok|no):\d+$"))
    async def on_feedback(cb: CallbackQuery) -> None:
        _, verdict, appeal_id = cb.data.split(":")
        appeal = db.update_appeal(int(appeal_id), helpful=(verdict == "ok"))
        user = db.get_user(cb.from_user.id)
        lang = user.lang or "uz"
        await cb.answer()
        await cb.message.edit_reply_markup(reply_markup=None)  # buttons can be pressed only once
        if verdict == "ok":
            await cb.message.answer(t("fb_thanks", lang))
            return
        await cb.message.answer(f"{t('fb_contacts', lang)}\n\n{contacts_text(lang)}",
                                parse_mode="HTML", disable_web_page_preview=True)
        if appeal is None:
            return
        staff = db.assign_appeal(appeal.id)
        who = f"{user.first_name or ''} @{user.username or '—'} (id {user.id})"
        site = os.getenv("RENDER_EXTERNAL_URL", "")  # Render sets it: https://<name>.onrender.com
        text = (f"#m{appeal.id} · 👎 AI JAVOBI QONIQARSIZ\nKimdan: {who}\n"
                f"Tel: {user.phone or '—'}\nMas'ul: {staff.full_name if staff else '—'}\n\n"
                f"Savol:\n{appeal.text[:1200]}\n\nAI javobi:\n{(appeal.ai_answer or '—')[:1500]}\n\n"
                "Javob berish: shu xabarga reply qiling" + (f" yoki saytda: {site}/staff" if site else "."))
        for chat_id in {admin_chat_id, staff.telegram_id if staff else 0} - {0, None}:
            try:
                await bot.send_message(chat_id, text)
            except Exception:  # e.g. the staff member never pressed /start: the bot can't write first
                log.exception("Could not notify %s about appeal #%s", chat_id, appeal.id)

    @router.message(F.text, match_button)
    async def on_button(message: Message, state: FSMContext, action: str, admission_id: int = 0) -> None:
        user = user_of(message)
        handler = do_admission if action == "admission" else ACTIONS[action]
        await handler(message, user, user.lang or "uz", state, admission_id=admission_id)

    return router
