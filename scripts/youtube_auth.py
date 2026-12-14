"""One-time authorization for the YouTube channel: python scripts/youtube_auth.py

1. In Google Cloud Console create an OAuth client (type: Desktop app) and save the
   JSON file in the project folder as client_secret.json (see README).
2. Run this script: a browser opens; sign in with the CHANNEL OWNER's account
   and grant access.
3. The script writes the client id, secret and refresh token straight into .env
   (never prints them). After that you can delete client_secret.json.
"""
import json
from pathlib import Path

from dotenv import set_key
from google_auth_oauthlib.flow import InstalledAppFlow

ROOT = Path(__file__).resolve().parent.parent
SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]  # read and write comments

secret_file = ROOT / "client_secret.json"
if not secret_file.exists():
    raise SystemExit(f"{secret_file} not found. See the YouTube section of the README.")

flow = InstalledAppFlow.from_client_secrets_file(str(secret_file), SCOPES)
creds = flow.run_local_server(port=0, prompt="consent")  # prompt=consent -> a refresh token is always returned
client = json.loads(secret_file.read_text())["installed"]

env = str(ROOT / ".env")
set_key(env, "YOUTUBE_CLIENT_ID", client["client_id"])
set_key(env, "YOUTUBE_CLIENT_SECRET", client["client_secret"])
set_key(env, "YOUTUBE_REFRESH_TOKEN", creds.refresh_token)
print("Done: the YouTube keys were written to .env. Next: python main.py")
