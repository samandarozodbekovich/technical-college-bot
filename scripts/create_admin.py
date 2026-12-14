"""Create an admin panel login (or change its password):
    python scripts/create_admin.py
"""
import sys
from getpass import getpass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.database import db  # noqa: E402

username = input("Login: ").strip()
password = getpass("Password (hidden while typing): ")
if not username or len(password) < 8:
    sys.exit("The login must not be empty and the password must be at least 8 characters.")
if password != getpass("Repeat the password: "):
    sys.exit("The passwords do not match.")
print("Admin created." if db.set_admin(username, password) else "Password updated.")
