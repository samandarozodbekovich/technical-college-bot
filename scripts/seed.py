"""Fills the database with the initial data from data/seed.json.

  python scripts/seed.py          — fills only if the database is empty
  python scripts/seed.py --reset  — deletes the menu data and rewrites it from seed.json

Users and appeals are not touched. Make later changes directly in the database
(admin panel, or open data/bot.db in "DB Browser for SQLite").
--reset replaces manual changes in the database with what is in seed.json.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlalchemy import delete, select  # noqa: E402

from app.database import db  # noqa: E402
from app.database.models import CONTENT_MODELS, Admission, Contact, Direction, Page, Reception  # noqa: E402

SEED = Path(__file__).resolve().parent.parent / "data" / "seed.json"


def fields(item: dict) -> dict:
    """{"name": {"uz": .., "ru": ..}} -> {"name_uz": .., "name_ru": ..}"""
    out = {}
    for key, value in item.items():
        if isinstance(value, dict):
            out.update({f"{key}_{lang}": text for lang, text in value.items()})
        else:
            out[key] = value
    return out


def main() -> None:
    data = json.loads(SEED.read_text(encoding="utf-8"))
    with db.session() as s:
        if s.scalar(select(Admission).limit(1)) and "--reset" not in sys.argv:
            print("The database already has data. To overwrite it: python scripts/seed.py --reset")
            return
        for model in CONTENT_MODELS:
            s.execute(delete(model))
        for key, texts in data["pages"].items():
            s.add(Page(key=key, **fields({"text": texts})))
        for i, c in enumerate(data["contacts"]):
            s.add(Contact(sort=i, **fields(c)))
        for i, a in enumerate(data["admissions"]):
            defaults = a.pop("direction_defaults", {})
            dirs = [Direction(sort=j, **fields({**defaults, **d})) for j, d in enumerate(a.pop("directions"))]
            s.add(Admission(sort=i, directions=dirs, **fields(a)))
        for i, r in enumerate(data.get("receptions", [])):
            s.add(Reception(sort=i, **fields(r)))
        s.commit()
    print(f"Done: {db.engine.url}")


if __name__ == "__main__":
    main()
