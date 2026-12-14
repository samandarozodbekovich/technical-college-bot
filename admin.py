"""Browser admin panel: python admin.py  ->  http://127.0.0.1:8001/admin

Edit directions, admissions, contacts and texts here; view users and appeals.
Login: run python scripts/create_admin.py first.
SQLAdmin builds the forms itself from the models in app/database/models.py.
The panel labels are staff-facing and stay in Uzbek.
"""
import os
import secrets

import uvicorn
from fastapi import FastAPI
from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from starlette.requests import Request

from app.database import db
from app.database.models import Admission, Appeal, Contact, Direction, Page, Reception, User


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
                   Appeal.answered, Appeal.created_at]
    column_default_sort = (Appeal.id, True)


app = FastAPI()
# Without ADMIN_SECRET_KEY a new key is generated on every start (you just have to log in again)
panel = Admin(app, db.engine, title="Texnikum bot admin",
              authentication_backend=Auth(os.getenv("ADMIN_SECRET_KEY") or secrets.token_hex(32)))
for view in (AdmissionView, DirectionView, ContactView, PageView, ReceptionView, UserView, AppealView):
    panel.add_view(view)

if __name__ == "__main__":
    # 127.0.0.1: the panel opens only from this computer (not exposed to the internet)
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("ADMIN_PORT", "8001")))
