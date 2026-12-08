"""YouTube kanaliga bir martalik ruxsat olish: python scripts/youtube_auth.py

1. Google Cloud Console'da OAuth client (turi: Desktop app) yarating va JSON
   faylini loyiha papkasiga client_secret.json nomi bilan saqlang (README).
2. Shu skriptni ishga tushiring: brauzer ochiladi, KANAL EGASI akkaunti bilan kiring
   va ruxsat bering.
3. Skript client id, secret va refresh token'ni to'g'ridan-to'g'ri .env ga yozadi
   (ekranga chiqarmaydi). Shundan keyin client_secret.json ni o'chirsangiz bo'ladi.
"""
import json
from pathlib import Path

from dotenv import set_key
from google_auth_oauthlib.flow import InstalledAppFlow

ROOT = Path(__file__).resolve().parent.parent
SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]  # izoh o'qish va yozish

secret_file = ROOT / "client_secret.json"
if not secret_file.exists():
    raise SystemExit(f"{secret_file} topilmadi. README'dagi YouTube bo'limini o'qing.")

flow = InstalledAppFlow.from_client_secrets_file(str(secret_file), SCOPES)
creds = flow.run_local_server(port=0, prompt="consent")  # prompt=consent -> refresh token aniq beriladi
client = json.loads(secret_file.read_text())["installed"]

env = str(ROOT / ".env")
set_key(env, "YOUTUBE_CLIENT_ID", client["client_id"])
set_key(env, "YOUTUBE_CLIENT_SECRET", client["client_secret"])
set_key(env, "YOUTUBE_REFRESH_TOKEN", creds.refresh_token)
print("Tayyor: YouTube kalitlari .env ga yozildi. Endi: python main.py")
