"""Copy the local database (data/bot.db) into the server database (e.g. Neon Postgres).

    python scripts/upload_db.py "postgresql://user:password@host/dbname?sslmode=require"
    python scripts/upload_db.py "<url>" --yes                 # skip the confirmation
    python scripts/upload_db.py "<url>" --from sqlite:///other.db

Copies every table: menu data (admissions, directions, contacts, pages, receptions),
users, appeals, admins (admin panel logins) and kv (memory). ALL rows in those tables
on the server are replaced. If the local database is still empty, it is first filled
from data/seed.json (scripts/seed.py).
data/knowledge.md is not copied: it is deployed together with the code.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, inspect, select, text  # noqa: E402

from app.config import sqlalchemy_url  # noqa: E402


def args() -> tuple[str, str, bool]:
    argv = sys.argv[1:]
    source = f"sqlite:///{(ROOT / 'data' / 'bot.db').as_posix()}"
    if "--from" in argv:
        i = argv.index("--from")
        source = argv[i + 1]
        del argv[i:i + 2]
    yes = "--yes" in argv
    urls = [a for a in argv if not a.startswith("--")]
    if len(urls) != 1:
        raise SystemExit(__doc__)
    return sqlalchemy_url(source), sqlalchemy_url(urls[0]), yes


def ensure_seeded(source: str) -> None:
    """Fills an empty source database from seed.json (seed.py reads DATABASE_URL)."""
    os.environ["DATABASE_URL"] = source
    from app.database import db  # creates missing tables in the source
    from app.database.models import Admission

    with db.session() as s:
        if s.scalar(select(Admission).limit(1)) is not None:
            return
    print("The local database is empty: filling it from data/seed.json first.")
    from scripts import seed

    sys.argv = ["seed.py"]
    seed.main()


def copy(source: str, target: str) -> None:
    from app.database.models import Base

    src, dst = create_engine(source), create_engine(target)
    Base.metadata.create_all(dst)
    have = set(inspect(src).get_table_names())
    tables = [t for t in Base.metadata.sorted_tables if t.name in have]  # parents before children
    with src.connect() as s, dst.begin() as d:
        for table in reversed(tables):  # children first, because of foreign keys
            d.execute(table.delete())
        for table in tables:
            src_cols = {c["name"] for c in inspect(src).get_columns(table.name)}
            cols = [c for c in table.columns if c.name in src_cols]
            rows = [dict(r) for r in s.execute(select(*cols)).mappings()]
            if rows:
                d.execute(table.insert(), rows)
            print(f"{table.name:<12} {len(rows):>5} rows")
        if dst.dialect.name == "postgresql":
            # Rows were inserted with their ids, so move each id counter past the largest id.
            for table in tables:
                for col in table.primary_key.columns:
                    if col.type.python_type is int:
                        d.execute(text(
                            f"SELECT setval(pg_get_serial_sequence('{table.name}', '{col.name}'), "
                            f"COALESCE(MAX({col.name}), 0) + 1, false) FROM {table.name}"))


def main() -> None:
    source, target, yes = args()
    if source == target:
        raise SystemExit("The source and the target are the same database.")
    ensure_seeded(source)
    host = target.split("@")[-1].split("/")[0]  # never print the password
    if not yes and input(f"Replace ALL bot data in {host} with {source}? Type yes: ").strip() != "yes":
        raise SystemExit("Cancelled.")
    copy(source, target)
    print(f"Done: {host}")


if __name__ == "__main__":
    main()
