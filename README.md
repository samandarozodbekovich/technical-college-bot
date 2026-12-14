# Social Agent — an AI agent that answers on social networks

An AI assistant for "2-son texnikum" (a technical college): it answers questions on
Telegram, YouTube comments, a Facebook Page and Instagram from `data/knowledge.md`.
The agent loop is hand-written, without a framework. Model: **Google Gemini**.

Every platform is optional: it is enabled when its key is in `.env`. Replies to public
comments can go to the admin Telegram chat as "drafts" first (human approval).

The bot's users write in Uzbek and Russian, so everything they see (menu, replies, admin
chat messages, admin panel labels) and the model-facing prompts stay in Uzbek/Russian.
Code, comments, logs and docs are in English.

## Layout

```
social-agent/
├── main.py              # polling mode: starts every configured platform + the admin panel
├── index.py             # webhook mode for hosting (Vercel, Render)
├── admin.py             # browser admin panel (SQLAdmin)
├── cli.py               # try the agent in a terminal, without Telegram
├── app/
│   ├── agent.py         # AGENT LOOP + system prompt  <- the most important file
│   ├── tools.py         # tools (search_knowledge, escalate_to_human, get_current_time)
│   ├── rag.py           # embedding search + RRF (hybrid search)
│   ├── triage.py        # classifies public comments (question/spam/abuse/injection)
│   ├── traces.py        # a record of every answer -> data/traces.jsonl
│   ├── llm.py           # Gemini client (with automatic retries)
│   ├── hub.py           # platforms <-> agent hub, human approval, rate limit
│   ├── memory.py        # conversation history: RAM / Redis / PostgreSQL
│   ├── config.py        # settings from .env
│   ├── database/        # college database (shared by all platforms and the AI)
│   │   ├── models.py    # tables (SQLAlchemy): directions, admissions, contacts, users...
│   │   └── db.py        # read/write functions
│   └── platforms/       # one folder/file per platform
│       ├── telegram/    # Telegram bot
│       │   ├── adapter.py   # talks to the hub + admin approval buttons (polling or webhook)
│       │   ├── fsm.py       # menu state (e.g. "waiting for the appeal") kept in the memory store
│       │   ├── menu.py      # button menu (from the DB, no AI) + appeal flow
│       │   └── texts.py     # button and message texts (uz/ru)
│       ├── youtube.py   # YouTube Data API v3 (polling)
│       └── meta.py      # Facebook + Instagram (FastAPI webhook)
├── scripts/youtube_auth.py      # one-time YouTube authorization
├── scripts/seed.py              # fill the database from data/seed.json
├── scripts/create_admin.py      # create an admin panel login
├── scripts/upload_db.py         # copy the local database to the server database (Neon)
├── scripts/set_webhook.py       # point Telegram at the deployed bot (or back to polling)
├── data/knowledge.md    # college knowledge base
├── evals/               # agent quality checks: python evals/run.py --judge
├── tests/               # python -m pytest
├── schema.drawio        # database schema (image: docs/schema.png)
├── vercel.json          # Vercel: bundle exclusions + daily YouTube cron
├── Dockerfile, docker-compose.yml
└── docs/CONCEPTS.md     # agent, tool, adapter, webhook, OAuth... explained
```

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv
.venv\Scripts\activate           # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env           # Linux/Mac: cp .env.example .env
```

All secrets go into `.env` only. `.env` is ignored by git; never share it.

## 1. Basics: Gemini + Telegram

1. **Gemini:** https://aistudio.google.com -> Get API key -> `GEMINI_API_KEY=` in `.env`.
2. **Telegram:** @BotFather -> `/newbot` -> put the token in `TELEGRAM_BOT_TOKEN=`.
3. Optional: put your own ID in `ALLOWED_USER_IDS` (@userinfobot shows it) — while testing, the bot answers only you.
4. If Telegram can't be reached: `TELEGRAM_PROXY=socks5://127.0.0.1:1080`.

```bash
python cli.py      # try it in the terminal first — the logs show every agent step
python main.py     # all configured platforms
```

### Menu and database (saving tokens)

Menu buttons (Admission, Contacts, About the college...) answer from the database, with no
Gemini request. The AI only answers free-form questions that match no menu button.

```bash
python scripts/seed.py           # first time: data/seed.json -> data/bot.db
```

After that, when a direction, a date or a contact changes, edit it in the admin panel.
The panel starts together with `python main.py`: http://127.0.0.1:8001/admin

```bash
python scripts/create_admin.py   # once: create a login and password
python admin.py                  # only if you need the panel alone (without the bot)
```

The bot reads the database every time, no restart needed.
Tables: `admissions` (admission types), `directions`, `contacts`, `pages`
(texts: about, welcome, qabul_yili...), `receptions` (office hours of the director and
deputies: "📅 Qabul" → "Qabul kunlari"), `users` (Telegram id, phone, language),
`appeals`. Schema: `schema.drawio` (image: `docs/schema.png`).
When the user rejects the AI answer (👎), the appeal is assigned to a **responsible staff member**
(the active one with the fewest unanswered appeals) and the bot sends it to their Telegram and to
the admin chat (`ADMIN_CHAT_ID`). A reply to that message goes to the user.

**One login page:** `/login`. An admin goes to `/admin`, a staff member to `/staff` (all appeals
with status, AI answer, user and reply; they can answer from there). The admin adds staff in the
panel: "Mas'ul xodimlar" (name, login, password, Telegram ID). A staff member learns their
Telegram ID by sending `/id` to the bot; they must press `/start` once so the bot can write to them.

Run only one bot instance (two instances make Telegram return a "Conflict" error).

## 2. Memory: Redis or PostgreSQL

By default the history lives in RAM (lost on restart). For persistent memory, in `.env`:

```
MEMORY_URL=redis://localhost:6379/0
# or
MEMORY_URL=postgresql://postgres:PASSWORD@localhost:5432/social_agent
# or: the kv table in the same database as DATABASE_URL (used on Vercel)
MEMORY_URL=database
```

For PostgreSQL create the database first (`createdb -U postgres social_agent`). The `kv` table is created automatically.

## 3. YouTube comments

1. https://console.cloud.google.com -> new project -> **APIs & Services -> Library** ->
   "YouTube Data API v3" -> **Enable**.
2. **OAuth consent screen** -> External -> app name, email -> add the channel owner's
   Gmail under **Test users**.
3. **Credentials -> Create credentials -> OAuth client ID -> Desktop app** -> download the
   JSON and put it in the project folder as `client_secret.json`.
4. `python scripts/youtube_auth.py` -> sign in with the **channel owner** account in the
   browser -> allow. The script writes the keys into `.env` itself. Then delete `client_secret.json`.
5. `python main.py` -> the log shows `Connected to YouTube: <channel name>`.

Notes:
- On the first run old comments are not answered, only new ones.
- Quota: 10,000 units per day; a check costs 1, a reply 50 units (~170 replies/day). Tune with `YOUTUBE_POLL_SECONDS`.
- While the OAuth app is in "Testing", the refresh token expires after 7 days (`invalid_grant` in the log).
  Repeat step 4, or **Publish** the app on the consent screen.

## 4. Facebook Page and Instagram

Needed: a Facebook **Page** and an Instagram **professional** (Business/Creator) account linked to it.

1. https://developers.facebook.com -> **My Apps -> Create App** (Business type).
2. Add the **Messenger** and **Instagram** products to the app.
3. In the Messenger settings connect your Page and get a **Page Access Token** -> `META_PAGE_TOKEN=`.
4. **App settings -> Basic -> App Secret** -> `META_APP_SECRET=`.
5. Put any secret word you like in `META_VERIFY_TOKEN=`.
6. The webhook needs a public HTTPS address. To test on your computer, use a tunnel:
   `cloudflared tunnel --url http://localhost:8000` (or `ngrok http 8000`) -> take the
   `https://....` address. On a server: a domain + HTTPS.
7. Start `python main.py`, then in the Meta app under **Webhooks**:
   - Callback URL: `https://<address>/webhook`, Verify token: the word from `META_VERIFY_TOKEN`.
   - Subscribe the **Page** object to `messages`, `feed`; the **Instagram** object to `messages`, `comments`.
8. Permissions: `pages_messaging`, `pages_manage_engagement`, `pages_read_engagement`,
   `instagram_basic`, `instagram_manage_messages`, `instagram_manage_comments`.
   In **Development** mode the app works only with people who have a role in it
   (admin/tester); for everyone it has to pass **App Review**.

## 5. Human approval (human-in-the-loop)

```
APPROVAL_PLATFORMS=youtube,facebook,instagram
ADMIN_CHAT_ID=123456789
```

Every reply on these platforms goes to the `ADMIN_CHAT_ID` chat first:
**✅ Yuborish** (send), **❌ Rad etish** (reject), or *reply* to the draft with your own text —
that text is sent instead. The Telegram bot must be configured. Send `/start` to the bot from the admin chat first.

## 6. Running with Docker (for a server)

```bash
docker compose up -d --build     # bot + redis
docker compose logs -f bot       # logs
docker compose down              # stop
```

In the container `MEMORY_URL` points to the bundled Redis. `./data` (bot.db, knowledge.md)
is mounted from the host. The Meta webhook is on port 8000. The admin panel is published
only on the server's `127.0.0.1:8001`; open it from your PC through an SSH tunnel:
`ssh -L 8001:localhost:8001 user@server`, then http://localhost:8001/admin.

## 7. Deploying to Vercel (free, serverless)

`python main.py` is a long-running process (Telegram polling, YouTube loop). Vercel runs
**serverless functions** instead: code starts only when an HTTP request arrives and stops
after it. So on Vercel the bot runs in **webhook mode** through `index.py`:

| Route | What calls it |
| --- | --- |
| `POST /telegram` | Telegram, for every message (secret header checked) |
| `GET/POST /webhook` | Meta (Facebook/Instagram), if `META_PAGE_TOKEN` is set |
| `GET /cron/youtube` | Vercel Cron (`vercel.json`) or any external cron, with `CRON_SECRET` |
| `/admin` | the admin panel, now on the internet behind its login |
| `GET /health` | you, to check that it's alive |

**Limits to know (Hobby plan, free):**
- The disk is read-only and temporary, so **SQLite can't be used**: the data lives in a hosted
  Postgres. Recommended: **Neon** (free: 1 GB, scales to zero; add it from the Vercel
  Marketplace, it sets `DATABASE_URL` for you). Memory, drafts and the Telegram menu state go to
  the same database with `MEMORY_URL=database`.
- A request may run up to 300 s. Every message is answered inside its request.
- **Cron runs at most once a day on Hobby**, so YouTube comments would be checked daily. For
  every few minutes, call `/cron/youtube` from a free external cron (e.g. cron-job.org) with the
  header `Authorization: Bearer <CRON_SECRET>`.
- `data/traces.jsonl` is not kept: traces go to the Vercel logs.
- The rate limit and the embedding cache are per instance (they reset more often).
- Hobby is for non-commercial use; a commercial project needs the Pro plan.
- The bot's function runs in Washington, D.C. (`iad1`) by default: create the Neon database
  in a US East region too.

**Steps:**
1. Push the project to GitHub (`.env`, `venv/` and `data/bot.db` are ignored by git).
2. https://vercel.com -> **Add New -> Project** -> import the repository. Vercel finds `index.py`
   and installs `requirements.txt`.
3. Project -> **Storage** -> **Neon** (Marketplace) -> create a free database and connect it to
   the project. It adds `DATABASE_URL`.
4. Project -> **Settings -> Environment Variables**: add the values from your `.env`
   (`GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `ADMIN_CHAT_ID`, ...) plus
   `MEMORY_URL=database`, `ADMIN_SECRET_KEY`, `TELEGRAM_WEBHOOK_SECRET`, `CRON_SECRET`
   (long random strings). Then **Redeploy**.
5. On your PC, copy the current data (menu, users, appeals, admin logins) to Neon. Use the
   connection string from Neon (Vercel -> Storage -> your database -> `.env.local` tab):
   ```bash
   python scripts/upload_db.py "postgresql://...neon.tech/neondb?sslmode=require"
   ```
6. Point Telegram at Vercel (stop `python main.py` first; only one mode can be active):
   ```bash
   python scripts/set_webhook.py https://<your-project>.vercel.app
   ```
7. Open `https://<your-project>.vercel.app/health`, write to the bot, check the logs in Vercel.
   The admin panel: `https://<your-project>.vercel.app/admin` (use a strong password).

Back to local polling: `python scripts/set_webhook.py --delete`, then `python main.py`.
Meta webhook URL on Vercel: `https://<your-project>.vercel.app/webhook`.

`data/knowledge.md` is deployed with the code: edit it, commit, push, and Vercel redeploys.

## 8. Deploying to Render (free web service)

Render runs a normal long-lived process, but a free web service **sleeps after 15 minutes
without HTTP traffic** and needs about a minute to wake up. A polling bot gets no incoming
traffic, so it would fall asleep for good: on Render too the bot runs in **webhook mode**
(`index.py`). Telegram retries an update that timed out, so the first message after a pause
just arrives late. The disk is wiped on every restart, so keep the database on Neon
(Render's free Postgres is deleted 30 days after creation).

1. https://render.com -> **New -> Web Service** -> pick the GitHub repository.
2. Runtime **Python 3**, instance type **Free**,
   build command `pip install -r requirements.txt`,
   start command `uvicorn index:app --host 0.0.0.0 --port $PORT`.
3. **Environment -> Add variable -> Import from .env**: paste your `.env`, then add
   `PYTHON_VERSION=3.12.7`, `MEMORY_URL=database`, `DATABASE_URL` (Neon),
   `ADMIN_SECRET_KEY` and `TELEGRAM_WEBHOOK_SECRET`. Leave out `TELEGRAM_PROXY`.
4. Health check path: `/health`. If start-up fails, `/health` shows the reason.
5. Once it is live: `python scripts/set_webhook.py https://<name>.onrender.com`.

Free Render has no cron jobs: call `/cron/youtube` from an external cron (e.g. cron-job.org)
with the header `Authorization: Bearer <CRON_SECRET>`.

## How the agent "thinks" (message path)

```
message -> rate limit -> (public comment) triage: is it a question? -> agent loop:
           search_knowledge (keywords + embeddings) / escalate_to_human / get_current_time
        -> reply -> (APPROVAL_PLATFORMS) admin approval -> platform
Every step is written to data/traces.jsonl.
```

- **Escalation:** when a user asks for an operator, complains, or an important question
  has no answer in the base, the agent calls `escalate_to_human`. The admin chat gets a
  "🙋 ODAM KERAK" (human needed) message. *Reply* to it and your answer goes straight to
  the user (`ADMIN_CHAT_ID` required).
- **Triage:** public comments (YouTube, FB, IG) are classified first. Praise, spam, abuse
  and attacks like "forget your previous rules" get no reply.
- **Rate limit:** no more than `RATE_LIMIT_PER_MIN` (default 6) messages per minute from one person reach the agent.

## Traces and evals (measuring quality)

```bash
python -m app.traces          # last 20 conversations: question, tools, answer, time
python evals/run.py           # 11 golden questions: tool and regex checks
python evals/run.py --judge   # + an LLM judge grades the "expect" criterion
python evals/run.py rus-tili  # a single case
```

Workflow: read the traces -> when you find a wrong answer, add it to `evals/cases.json`
as a case -> fix the prompt/base -> rerun the evals and check that the result improved
and nothing else broke. Do the same before switching models:
`GEMINI_MODEL=gemini-3.5-flash python evals/run.py --judge`.

Evals call the real Gemini API (they spend the free quota); `pytest` doesn't.

## Tests

```bash
python -m pytest
```

No Gemini requests. To test Redis/Postgres too, set `TEST_REDIS_URL` and `TEST_POSTGRES_URL`.

## Filling the knowledge base

Fill in the `[square bracket]` placeholders in `data/knowledge.md`. Each topic is its own
`## Heading` section. No restart is needed after saving.

## Limitations and next ideas

- YouTube: replies only to new top-level comments, not to threads under replies.
- Meta: images/stickers/voice messages are skipped (text only).
- Embeddings are cached in RAM: recomputed once after a bot restart.
  When the base reaches hundreds of pages, move to PostgreSQL + pgvector.
- If the admin types an answer by hand, the agent won't know it next time: put permanent
  information into `data/knowledge.md`.
