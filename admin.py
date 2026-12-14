"""Browser admin panel: python admin.py  ->  http://127.0.0.1:8001/admin

Edit directions, admissions, contacts and texts here; view users and appeals; add
responsible staff. Everyone logs in at /login (app/portal.py): admins land here,
staff on their own /staff page. Admin login: run python scripts/create_admin.py first.
SQLAdmin builds the forms itself from the models in app/database/models.py.
The panel labels are staff-facing and stay in Uzbek.
"""
import os
import secrets
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request
from wtforms import PasswordField
from wtforms.validators import Optional

from app import portal
from app.database import db
from app.database.models import Admission, Appeal, Contact, Direction, Page, Reception, Staff, User


class Auth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        if db.check_admin(str(form.get("username", "")), str(form.get("password", ""))):
            request.session["admin"] = form["username"]
            return True
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        return "admin" in request.session


class AdmissionView(ModelView, model=Admission):
    name, name_plural, icon = "Qabul turi", "Qabul turlari", "fa-solid fa-graduation-cap"
    column_list = [Admission.sort, Admission.button_uz, Admission.dates_uz, Admission.is_active]
    form_excluded_columns = [Admission.directions]


class DirectionView(ModelView, model=Direction):
    name, name_plural, icon = "Yo'nalish", "Yo'nalishlar", "fa-solid fa-list"
    column_list = [Direction.admission, Direction.sort, Direction.name_uz, Direction.form_uz,
                   Direction.duration_years, Direction.is_grant, Direction.is_active]
    column_searchable_list = [Direction.name_uz]


class ContactView(ModelView, model=Contact):
    name, name_plural, icon = "Kontakt", "Kontaktlar", "fa-solid fa-phone"
    column_list = [Contact.sort, Contact.label_uz, Contact.value]


class PageView(ModelView, model=Page):
    name, name_plural, icon = "Matn", "Matnlar", "fa-solid fa-file-lines"
    column_list = [Page.key, Page.text_uz]


class ReceptionView(ModelView, model=Reception):
    name, name_plural, icon = "Qabul kuni", "Qabul kunlari (rahbariyat)", "fa-solid fa-user-tie"
    column_list = [Reception.sort, Reception.name, Reception.position_uz, Reception.days_uz,
                   Reception.hours, Reception.is_active]


class UserView(ModelView, model=User):
    name, name_plural, icon = "Foydalanuvchi", "Foydalanuvchilar", "fa-solid fa-users"
    can_create = False
    column_list = [User.id, User.first_name, User.username, User.phone, User.lang, User.created_at]
    column_searchable_list = [User.phone, User.username]


class AppealView(ModelView, model=Appeal):
    name, name_plural, icon = "Murojaat", "Murojaatlar", "fa-solid fa-envelope"
    can_create = False
    column_list = [Appeal.id, Appeal.user_id, Appeal.text, Appeal.ai_answer, Appeal.helpful,
                   Appeal.staff, Appeal.answered, Appeal.created_at]
    column_labels = {Appeal.user_id: "Foydalanuvchi", Appeal.text: "Savol", Appeal.ai_answer: "AI javobi",
                     Appeal.helpful: "Qoniqarli", Appeal.staff: "Mas'ul", Appeal.answered: "Javob berilgan",
                     Appeal.created_at: "Sana"}
    form_columns = [Appeal.staff]  # the admin can re-assign an appeal to another staff member
    column_default_sort = (Appeal.id, True)


class StaffView(ModelView, model=Staff):
    name, name_plural, icon = "Mas'ul xodim", "Mas'ul xodimlar", "fa-solid fa-user-check"
    column_list = [Staff.full_name, Staff.username, Staff.telegram_id, Staff.is_active, Staff.created_at]
    form_columns = [Staff.full_name, Staff.username, Staff.password_hash, Staff.telegram_id, Staff.is_active]
    column_labels = {Staff.full_name: "F.I.Sh.", Staff.username: "Login", Staff.password_hash: "Parol",
                     Staff.telegram_id: "Telegram ID (botga /id yozsa ko'rsatadi)", Staff.is_active: "Faol"}
    # The password box is empty when editing (the hash is never shown); empty = keep the old password.
    form_overrides = {"password_hash": PasswordField}
    # Optional() first: an empty box skips the "required" check that SQLAdmin adds after it.
    form_args = {"password_hash": {"validators": [Optional()], "description": "Tahrirlashda bo'sh qoldirsangiz, eski parol qoladi"}}

    async def on_model_change(self, data: dict, model: Staff, is_created: bool, request: Request) -> None:
        password = data.pop("password_hash", "")
        if password:
            data["password_hash"] = db.hash_password(password)
        elif is_created:
            raise ValueError("Yangi xodim uchun parol kiriting")


# Without ADMIN_SECRET_KEY a new key is generated on every start (you just have to log in again)
SECRET = os.getenv("ADMIN_SECRET_KEY") or secrets.token_hex(32)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
# Same key and cookie as SQLAdmin's own session: a login on /login is seen by /admin too.
app.add_middleware(SessionMiddleware, secret_key=SECRET)
app.include_router(portal.router)  # before the panel: its /admin/login must win over SQLAdmin's
# templates_dir: our look (app/templates/sqladmin/: base.html = style + dark mode, index.html = dashboard)
panel = Admin(app, db.engine, title="Texnikum bot", authentication_backend=Auth(SECRET),
              templates_dir=str(Path(__file__).parent / "app" / "templates"))
panel.templates.env.globals["stats"] = db.dashboard_stats
for view in (AppealView, StaffView, AdmissionView, DirectionView, ContactView, PageView, ReceptionView,
             UserView):
    panel.add_view(view)

if __name__ == "__main__":
    # 127.0.0.1: the panel opens only from this computer (not exposed to the internet)
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("ADMIN_PORT", "8001")))
