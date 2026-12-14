"""One login page for everyone + the staff page.

  GET/POST /login   one form: an admin goes to /admin (SQLAdmin), a staff member to /staff
  GET  /logout
  GET  /staff       all appeals: status, question, AI answer, user, the human answer
  POST /staff/{id}  answer an appeal from the site (sent to the user by the Telegram bot)

The login is kept in the signed session cookie, the same one SQLAdmin reads:
session["admin"] opens /admin, session["staff"] opens /staff.
Pages: app/templates/. Labels are staff-facing, so they stay in Uzbek.
"""
from pathlib import Path

from aiogram import Bot
from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from .database import db
from .platforms.telegram.menu import reply_to_appeal

bot: Bot | None = None  # set by the entry point (web.py / main.py) when Telegram is configured
templates = Jinja2Templates(Path(__file__).parent / "templates")
router = APIRouter()
FILTERS = {"open": "Javob kutilmoqda", "mine": "Menga biriktirilgan", "done": "Javob berilgan",
           "all": "Hammasi"}


def go(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


@router.get("/")
@router.get("/admin/login")  # SQLAdmin's own login page -> the shared one
async def to_login() -> RedirectResponse:
    return go("/login")


@router.get("/login")
async def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": None})


@router.post("/login")
async def login(request: Request, username: str = Form(), password: str = Form()):
    request.session.clear()
    if db.check_admin(username, password):
        request.session["admin"] = username
        return go("/admin")
    if staff := db.check_staff(username, password):
        request.session["staff"], request.session["staff_name"] = staff.id, staff.full_name
        return go("/staff")
    return templates.TemplateResponse(request, "login.html", {"error": "Login yoki parol noto'g'ri"},
                                      status_code=401)


@router.get("/logout")
async def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return go("/login")


@router.get("/staff")
async def staff_page(request: Request, f: str = "open", q: str = "", id: int = 0, sent: int = 0):
    """Inbox layout: the list on the left, the chosen appeal (?id=) on the right."""
    if "staff" not in request.session:
        return go("/login")
    me = request.session["staff"]
    f = f if f in FILTERS else "open"
    items = db.appeals(f, me, q.strip())
    current = next((a for a in items if a.id == id), items[0] if items and not id else None)
    return templates.TemplateResponse(request, "staff.html", {
        "items": items, "current": current, "me": me, "me_name": request.session.get("staff_name", ""),
        "f": f, "q": q, "filters": FILTERS, "counts": db.appeal_counts(me), "sent": sent,
        "can_send": bot is not None})


@router.post("/staff/{appeal_id}")
async def staff_reply(request: Request, appeal_id: int, text: str = Form()):
    if "staff" not in request.session:
        return go("/login")
    if bot is not None and text.strip():
        await reply_to_appeal(bot, appeal_id, text.strip(), request.session["staff"])
    return go(f"/staff?f=all&id={appeal_id}&sent=1")
