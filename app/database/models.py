"""MODELS — the database tables. Each class = one table, each object = one row.
Read/write functions: app/database/db.py."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, BigInteger, ForeignKey, Numeric
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

LANGS = ("uz", "ru")


class Base(DeclarativeBase):
    pass


class Tr:
    """Bilingual fields are stored as `name_uz` / `name_ru`.
    obj.tr("name", "ru") returns the Uzbek value when the Russian one is empty."""

    def tr(self, field: str, lang: str) -> str:
        return getattr(self, f"{field}_{lang}", None) or getattr(self, f"{field}_uz") or ""


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram user id (needs 64 bits)
    first_name: Mapped[str | None]
    username: Mapped[str | None]
    phone: Mapped[str | None]
    lang: Mapped[str | None]  # None = no language chosen yet
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    last_seen: Mapped[datetime] = mapped_column(default=datetime.now, onupdate=datetime.now)


class Admission(Base, Tr):
    """Admission type: 9th-grade and 11th-grade graduates, transfer from 10th grade."""
    __tablename__ = "admissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    sort: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(default=True)  # False = hidden from the menu
    button_uz: Mapped[str]  # menu button: "9-sinflar uchun"
    button_ru: Mapped[str | None]
    title_uz: Mapped[str]
    title_ru: Mapped[str | None]
    dates_uz: Mapped[str]  # "Har yili 1-iyuldan" — the "admission dates" section is built from this
    dates_ru: Mapped[str | None]
    info_uz: Mapped[str] = mapped_column(default="")  # procedure, documents, etc. (free text)
    info_ru: Mapped[str | None]
    apply_url: Mapped[str | None]  # my.edu.uz, my.gov.uz
    directions: Mapped[list["Direction"]] = relationship(
        back_populates="admission", order_by="Direction.sort", cascade="all, delete-orphan")


class Direction(Base, Tr):
    """Direction (field of study)."""
    __tablename__ = "directions"
    id: Mapped[int] = mapped_column(primary_key=True)
    admission_id: Mapped[int] = mapped_column(ForeignKey("admissions.id"))
    sort: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(default=True)
    name_uz: Mapped[str]
    name_ru: Mapped[str | None]
    description_uz: Mapped[str | None]
    description_ru: Mapped[str | None]
    duration_years: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))  # study length; empty if unknown
    form_uz: Mapped[str | None]  # full-time / evening / dual
    form_ru: Mapped[str | None]
    is_grant: Mapped[bool] = mapped_column(default=True)
    seats: Mapped[int | None]  # number of places; empty if unknown
    admission: Mapped[Admission] = relationship(back_populates="directions")


class Contact(Base, Tr):
    __tablename__ = "contacts"
    id: Mapped[int] = mapped_column(primary_key=True)
    sort: Mapped[int] = mapped_column(default=0)
    label_uz: Mapped[str]  # "Telefon", "Manzil"
    label_ru: Mapped[str | None]
    value: Mapped[str]  # "+998 55 352 28 98"
    url: Mapped[str | None]  # clickable link (optional)


class Page(Base, Tr):
    """Single-text sections: about (about the college), channel, welcome, qabul_yili..."""
    __tablename__ = "pages"
    key: Mapped[str] = mapped_column(primary_key=True)
    text_uz: Mapped[str]
    text_ru: Mapped[str | None]


class Reception(Base, Tr):
    """Management office hours: the director and deputies (filled in via the admin panel)."""
    __tablename__ = "receptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    sort: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(default=True)
    name: Mapped[str]  # full name
    position_uz: Mapped[str]  # "Direktor", "O'quv ishlari bo'yicha direktor o'rinbosari"
    position_ru: Mapped[str | None]
    days_uz: Mapped[str]  # reception days: "Seshanba–Juma"
    days_ru: Mapped[str | None]
    hours: Mapped[str | None]  # hours: "08:00–17:00"
    room: Mapped[str | None]  # room number
    phone: Mapped[str | None]


class Staff(Base):
    """Responsible staff member ("mas'ul xodim"). Gets the appeals whose AI answer the user
    rejected (👎): a Telegram message from the bot + the /staff page on the site.
    Added and edited by the admin in the admin panel."""
    __tablename__ = "staff"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str]
    username: Mapped[str] = mapped_column(unique=True)  # site login
    password_hash: Mapped[str]
    telegram_id: Mapped[int | None] = mapped_column(BigInteger)  # where the bot sends notifications
    is_active: Mapped[bool] = mapped_column(default=True)  # False = gets no new appeals, can't log in
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)

    def __str__(self) -> str:  # shown in the admin panel's drop-down lists
        return self.full_name


class Appeal(Base):
    """Appeal: the AI answers first and the user rates the answer. If "not helpful",
    the contacts are shown, a staff member is assigned and notified, and the appeal
    also goes to the admin chat. The answer (Telegram reply or the site) goes to the user."""
    __tablename__ = "appeals"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    text: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    answered: Mapped[bool] = mapped_column(default=False)  # did the admin answer
    ai_answer: Mapped[str | None]
    helpful: Mapped[bool | None]  # user's rating: None = not rated
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"))  # assigned on 👎
    reply: Mapped[str | None]  # the human answer sent to the user
    user: Mapped[User] = relationship()
    staff: Mapped[Staff | None] = relationship()


CONTENT_MODELS = (Direction, Admission, Contact, Page, Reception)  # filled by seed.py


class KV(Base):
    """Key-value memory (conversation history, drafts, Telegram FSM state) when
    MEMORY_URL=database: keeps it in the same database, e.g. on serverless hosting."""
    __tablename__ = "kv"
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[object] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.now, onupdate=datetime.now)


class Admin(Base):
    """A staff member who logs into the admin panel. Only the password hash is stored."""
    __tablename__ = "admins"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
