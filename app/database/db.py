"""DATABASE — mostly static data (directions, admissions, contacts...)
and the bot's users.

Why: when a menu button is pressed, the answer comes from the database and no
Gemini request is made (tokens = money). The AI only answers free-form questions.

ORM (SQLAlchemy): each table is a Python class (model), each row an object.
We work like `session.get(User, 123)` without writing SQL. The database type is
switched with DATABASE_URL: sqlite:///data/bot.db (default, no server needed) or
postgresql+psycopg://... (no code changes).

Editing data: use the admin panel, or open the file in "DB Browser for SQLite".
The bot reads the database every time, no restart needed.
Initial data: python scripts/seed.py (from data/seed.json). Tables: app/database/models.py
"""
import hashlib
import hmac
import os
from datetime import datetime

from sqlalchemy import create_engine, func, inspect, or_, select, text
from sqlalchemy.orm import Session, selectinload

from ..config import database_url
from .models import KV, Admin, Admission, Appeal, Base, Contact, Direction, Page, Reception, Staff, User

# pool_pre_ping: a hosted Postgres (e.g. Neon) closes idle connections; check before use.
engine = create_engine(database_url(), pool_pre_ping=True)
Base.metadata.create_all(engine)  # creates missing tables (leaves existing ones alone)


def _add_missing_columns() -> None:
    """create_all does not add new columns to an existing table. When a model gets
    a new column, it is added here (a minimal "migration"; for a bigger project: Alembic)."""
    existing = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            have = {c["name"] for c in existing.get_columns(table.name)}
            for col in table.columns:
                if col.name not in have:
                    conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} "
                                      f"{col.type.compile(engine.dialect)}"))


_add_missing_columns()


def session() -> Session:
    # expire_on_commit=False: object fields stay readable after commit
    return Session(engine, expire_on_commit=False)


# ---------- Queries ----------
# An SQLite query takes microseconds, so async is not needed.

def touch_user(tg_id: int, first_name: str | None, username: str | None) -> User:
    """Finds or creates the user and updates their last-seen time."""
    with session() as s:
        user = s.get(User, tg_id) or User(id=tg_id)
        user.first_name, user.username, user.last_seen = first_name, username, datetime.now()
        s.add(user)
        s.commit()
        return user


def get_user(tg_id: int) -> User | None:
    with session() as s:
        return s.get(User, tg_id)


def update_user(tg_id: int, **fields) -> None:
    with session() as s:
        user = s.get(User, tg_id)
        for k, v in fields.items():
            setattr(user, k, v)
        s.commit()


def page(key: str, lang: str, default: str = "") -> str:
    with session() as s:
        p = s.get(Page, key)
        return p.tr("text", lang) if p else default


def admissions() -> list[Admission]:
    with session() as s:
        q = select(Admission).where(Admission.is_active).order_by(Admission.sort)
        return list(s.scalars(q))


def admission(admission_id: int) -> tuple[Admission, list[Direction]] | None:
    with session() as s:
        a = s.get(Admission, admission_id)
        return (a, [d for d in a.directions if d.is_active]) if a else None


def contacts() -> list[Contact]:
    with session() as s:
        return list(s.scalars(select(Contact).order_by(Contact.sort)))


def receptions() -> list[Reception]:
    with session() as s:
        return list(s.scalars(select(Reception).where(Reception.is_active).order_by(Reception.sort)))


def add_appeal(user_id: int, text: str) -> int:
    with session() as s:
        appeal = Appeal(user_id=user_id, text=text)
        s.add(appeal)
        s.commit()
        return appeal.id


def update_appeal(appeal_id: int, **fields) -> Appeal | None:
    with session() as s:
        appeal = s.get(Appeal, appeal_id)
        if appeal is not None:
            for k, v in fields.items():
                setattr(appeal, k, v)
            s.commit()
        return appeal


def answer_appeal(appeal_id: int, reply: str, staff_id: int | None = None) -> int | None:
    """Saves the human answer and returns who to send it to (user id).
    staff_id: who answered (None = from the admin chat); kept if someone was already assigned."""
    with session() as s:
        appeal = s.get(Appeal, appeal_id)
        if appeal is None:
            return None
        appeal.answered, appeal.reply = True, reply
        appeal.staff_id = appeal.staff_id or staff_id
        s.commit()
        return appeal.user_id


def assign_appeal(appeal_id: int) -> Staff | None:
    """Assigns the appeal to the active staff member with the fewest unanswered appeals
    (on a tie: the one added first). So the work is shared out evenly, like round-robin."""
    with session() as s:
        open_count = func.count(Appeal.id)
        q = (select(Staff).outerjoin(Appeal, (Appeal.staff_id == Staff.id) & ~Appeal.answered)
             .where(Staff.is_active).group_by(Staff.id).order_by(open_count, Staff.id))
        staff = s.scalars(q).first()
        appeal = s.get(Appeal, appeal_id)
        if staff and appeal and appeal.staff_id is None:
            appeal.staff_id = staff.id
            s.commit()
        return staff


APPEAL_FILTERS = {  # filter name -> WHERE conditions
    "open": lambda staff_id: (Appeal.helpful.is_(False), ~Appeal.answered),
    "mine": lambda staff_id: (Appeal.staff_id == staff_id,),
    "done": lambda staff_id: (Appeal.answered,),
    "all": lambda staff_id: (),
}


def appeals(only: str = "all", staff_id: int | None = None, search: str = "") -> list[Appeal]:
    """For the staff page. only: all | mine | open (rejected by the user, not answered yet) | done."""
    q = select(Appeal).options(selectinload(Appeal.user), selectinload(Appeal.staff))
    q = q.where(*APPEAL_FILTERS[only](staff_id))
    if search:
        q = q.where(or_(Appeal.text.ilike(f"%{search}%"), Appeal.ai_answer.ilike(f"%{search}%")))
    with session() as s:
        return list(s.scalars(q.order_by(Appeal.id.desc()).limit(200)))


def appeal_counts(staff_id: int) -> dict[str, int]:
    """Numbers next to each filter on the staff page."""
    with session() as s:
        return {name: s.scalar(select(func.count(Appeal.id)).where(*where(staff_id)))
                for name, where in APPEAL_FILTERS.items()}


def dashboard_stats() -> dict:
    """Numbers on the admin panel's home page."""
    with session() as s:
        n = lambda model, *where: s.scalar(select(func.count()).select_from(model).where(*where))
        rated, satisfied = n(Appeal, Appeal.helpful.is_not(None)), n(Appeal, Appeal.helpful.is_(True))
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        return {"open": n(Appeal, *APPEAL_FILTERS["open"](None)), "today": n(Appeal, Appeal.created_at >= today),
                "appeals": n(Appeal), "users": n(User), "staff": n(Staff, Staff.is_active),
                "satisfied": round(100 * satisfied / rated) if rated else 0}


def staff_by_telegram(tg_id: int) -> Staff | None:
    with session() as s:
        return s.scalar(select(Staff).where(Staff.telegram_id == tg_id, Staff.is_active))


# ---------- Key-value memory (MEMORY_URL=database) ----------

def kv_get(key: str):
    with session() as s:
        row = s.get(KV, key)
        return None if row is None else row.value


def kv_set(key: str, value) -> None:
    with session() as s:
        s.merge(KV(key=key, value=value, updated_at=datetime.now()))
        s.commit()


def kv_delete(key: str) -> None:
    with session() as s:
        if row := s.get(KV, key):
            s.delete(row)
            s.commit()


# ---------- Admin and staff logins (password hash: scrypt, built into Python) ----------

def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    return salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def _password_ok(stored: str, password: str) -> bool:
    salt = bytes.fromhex(stored.split(":", 1)[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


def set_admin(username: str, password: str) -> bool:
    """Creates an admin or updates their password. True if newly created."""
    with session() as s:
        admin = s.scalar(select(Admin).where(Admin.username == username))
        created = admin is None
        if created:
            admin = Admin(username=username)
            s.add(admin)
        admin.password_hash = hash_password(password)
        s.commit()
        return created


def check_admin(username: str, password: str) -> bool:
    with session() as s:
        admin = s.scalar(select(Admin).where(Admin.username == username))
    return admin is not None and _password_ok(admin.password_hash, password)


def check_staff(username: str, password: str) -> Staff | None:
    with session() as s:
        staff = s.scalar(select(Staff).where(Staff.username == username, Staff.is_active))
    return staff if staff and _password_ok(staff.password_hash, password) else None


# ---------- Rendering to text (used by both the menu and the AI) ----------
# Labels and headings below are user-facing (uz/ru) or model-facing, so they stay in Uzbek/Russian.

L = {  # labels
    "years": {"uz": "yil", "ru": "г."},
    "grant": {"uz": "grant", "ru": "грант"},
    "seats": {"uz": "o'rin", "ru": "мест"},
    "dirs": {"uz": "Yo'nalishlar", "ru": "Направления"},
    "dates": {"uz": "Muddat", "ru": "Сроки"},
    "apply": {"uz": "Ariza", "ru": "Заявка"},
    "room": {"uz": "Xona", "ru": "Кабинет"},
    "position": {"uz": "Lavozimi", "ru": "Должность"},
    "day": {"uz": "Qabul kuni", "ru": "День приёма"},
    "hours": {"uz": "Vaqti", "ru": "Время"},
}


def render_receptions(lang: str) -> str:
    """Management office hours as text. Empty string if nobody is entered."""
    blocks = []
    for r in receptions():
        lines = [f"👤 {r.name}", f"💼 {L['position'][lang]}: {r.tr('position', lang)}",
                 f"📅 {L['day'][lang]}: {r.tr('days', lang)}"]
        if r.hours:
            lines.append(f"🕘 {L['hours'][lang]}: {r.hours}")
        if r.room:
            lines.append(f"🚪 {L['room'][lang]}: {r.room}")
        if r.phone:
            lines.append(f"📞 {r.phone}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def render_admission(a: Admission, dirs: list[Direction], lang: str) -> str:
    lines = [f"🎓 {a.tr('title', lang)}", ""]
    if dirs:
        lines.append(f"{L['dirs'][lang]}:")
        for i, d in enumerate(dirs, 1):
            meta = [f"{float(d.duration_years):g} {L['years'][lang]}"] if d.duration_years else []
            if form := d.tr("form", lang):
                meta.append(form)
            if d.is_grant:
                meta.append(L["grant"][lang])
            if d.seats:
                meta.append(f"{d.seats} {L['seats'][lang]}")
            lines.append(f"{i}. {d.tr('name', lang)}" + (f" ({', '.join(meta)})" if meta else ""))
            if desc := d.tr("description", lang):
                lines.append(f"   {desc}")
        lines.append("")
    lines.append(f"📅 {L['dates'][lang]}: {a.tr('dates', lang)}")
    if a.apply_url:
        lines.append(f"🌐 {L['apply'][lang]}: {a.apply_url}")
    if info := a.tr("info", lang):
        lines += ["", info]
    return "\n".join(lines)


def knowledge_sections() -> list[tuple[str, str]]:
    """For the AI's search_knowledge tool: the admission data from the database is
    searchable too, so the menu and the AI say the same thing."""
    out = []
    for a in admissions():
        a, dirs = admission(a.id)
        out.append((f"Qabul va yo'nalishlar: {a.title_uz}", render_admission(a, dirs, "uz")))
    if text := render_receptions("uz"):
        out.append(("Rahbariyat (direktor, o'rinbosarlar) qabul kunlari", text))
    return out
