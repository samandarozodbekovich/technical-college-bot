# Social Agent — ijtimoiy tarmoqlarda javob beradigan AI agent

2-son texnikum uchun AI yordamchi: Telegram, YouTube izohlari, Facebook sahifasi va
Instagram'dagi savollarga `data/knowledge.md` asosida javob beradi. Agent sikli
framework'siz, qo'lda yozilgan. Model: **Google Gemini**.

Har bir platforma ixtiyoriy: `.env` da kaliti bo'lsa yoqiladi. Ochiq izohlarga javoblar
avval admin Telegram chatiga "loyiha" bo'lib borishi mumkin (inson tasdig'i).

## Tuzilma

```
social-agent/
├── main.py              # sozlangan hamma platformalarni ishga tushiradi
├── cli.py               # Telegram'siz, terminalda agentni sinash
├── app/
│   ├── agent.py         # AGENT LOOP + system prompt  <- eng muhim fayl
│   ├── tools.py         # toollar (get_current_time, search_knowledge)
│   ├── hub.py           # platformalar <-> agent markazi, inson tasdig'i
│   ├── memory.py        # suhbat tarixi: RAM / Redis / PostgreSQL
│   ├── config.py        # .env dan sozlamalar
│   └── platforms/
│       ├── telegram.py  # aiogram 3 + admin tasdiq tugmalari
│       ├── youtube.py   # YouTube Data API v3 (polling)
│       └── meta.py      # Facebook + Instagram (FastAPI webhook)
├── scripts/youtube_auth.py  # YouTube'ga bir martalik ruxsat
├── data/knowledge.md    # texnikum bilim bazasi
├── tests/               # python -m pytest
├── schema.drawio        # PostgreSQL sxemasi (docs/schema.png)
├── Dockerfile, docker-compose.yml
└── docs/TUSHUNCHALAR.md # agent, tool, adapter, webhook, OAuth... tushuntirishlari
```

## O'rnatish

Python 3.11+ kerak.

```bash
python -m venv .venv
.venv\Scripts\activate           # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env           # Linux/Mac: cp .env.example .env
```

Hamma kalitlar faqat `.env` ga yoziladi. `.env` git'ga tushmaydi, uni hech kimga yubormang.

## 1. Asosiy: Gemini + Telegram

1. **Gemini:** https://aistudio.google.com -> Get API key -> `.env` dagi `GEMINI_API_KEY=`.
2. **Telegram:** @BotFather -> `/newbot` -> tokenni `TELEGRAM_BOT_TOKEN=` ga.
3. Ixtiyoriy: `ALLOWED_USER_IDS` ga o'z ID'ingiz (@userinfobot ko'rsatadi) — sinovda bot faqat sizga javob beradi.
4. Telegram ulanmasa: `TELEGRAM_PROXY=socks5://127.0.0.1:1080`.

```bash
python cli.py      # avval terminalda sinang — loglarda agentning har bir qadami ko'rinadi
python main.py     # hamma sozlangan platformalar
```

Botni faqat bitta nusxada ishga tushiring (ikkitasi bo'lsa Telegram "Conflict" xatosini beradi).

## 2. Xotira: Redis yoki PostgreSQL

Standart holatda tarix RAM'da (bot qayta ishga tushsa o'chadi). Doimiy xotira uchun `.env` ga:

```
MEMORY_URL=redis://localhost:6379/0
# yoki
MEMORY_URL=postgresql://postgres:PAROL@localhost:5432/social_agent
```

PostgreSQL'da avval bazani yarating (`createdb -U postgres social_agent`). `kv` jadvali o'zi yaratiladi.

## 3. YouTube izohlari

1. https://console.cloud.google.com -> yangi loyiha -> **APIs & Services -> Library** ->
   "YouTube Data API v3" -> **Enable**.
2. **OAuth consent screen** -> External -> ilova nomi, email -> **Test users** ga kanal
   egasining Gmail'ini qo'shing.
3. **Credentials -> Create credentials -> OAuth client ID -> Desktop app** -> JSON'ni
   yuklab oling va loyiha papkasiga `client_secret.json` nomi bilan qo'ying.
4. `python scripts/youtube_auth.py` -> brauzerda **kanal egasi** akkaunti bilan kiring ->
   ruxsat bering. Skript kalitlarni o'zi `.env` ga yozadi. Keyin `client_secret.json` ni o'chiring.
5. `python main.py` -> logda `YouTube'ga ulandi: <kanal nomi>`.

Eslatmalar:
- Birinchi ishga tushishda eski izohlarga javob yozilmaydi, faqat yangilariga.
- Kvota: kuniga 10 000 birlik; tekshiruv 1, javob 50 birlik (~170 javob/kun). `YOUTUBE_POLL_SECONDS` bilan o'zgartiring.
- OAuth ilova "Testing" holatida bo'lsa, refresh token 7 kunda eskiradi (logda `invalid_grant`).
  Unda 4-qadamni qayta bajaring yoki consent screen'da ilovani **Publish** qiling.

## 4. Facebook sahifasi va Instagram

Kerak: Facebook **sahifa** (Page) va unga ulangan Instagram **professional** (Business/Creator) akkaunt.

1. https://developers.facebook.com -> **My Apps -> Create App** (Business turi).
2. Ilovaga **Messenger** va **Instagram** mahsulotlarini qo'shing.
3. Messenger sozlamalarida sahifangizni ulang va **Page Access Token** oling -> `META_PAGE_TOKEN=`.
4. **App settings -> Basic -> App Secret** -> `META_APP_SECRET=`.
5. `META_VERIFY_TOKEN=` ga o'zingiz istalgan maxfiy so'z yozing.
6. Webhook uchun internetdan ochiq HTTPS manzil kerak. Kompyuterda sinash uchun tunnel:
   `cloudflared tunnel --url http://localhost:8000` (yoki `ngrok http 8000`) -> berilgan
   `https://....` manzilni oling. Serverda esa domen + HTTPS.
7. `python main.py` ni ishga tushiring, keyin Meta ilovasida **Webhooks**:
   - Callback URL: `https://<manzil>/webhook`, Verify token: `META_VERIFY_TOKEN` dagi so'z.
   - **Page** obyektiga obuna: `messages`, `feed`. **Instagram** obyektiga: `messages`, `comments`.
8. Ruxsatlar (permissions): `pages_messaging`, `pages_manage_engagement`, `pages_read_engagement`,
   `instagram_basic`, `instagram_manage_messages`, `instagram_manage_comments`.
   Ilova **Development** rejimida faqat ilovaga qo'shilgan rollardagi (admin/tester) odamlar
   bilan ishlaydi; hamma uchun **App Review** dan o'tish kerak.

## 5. Inson tasdig'i (human-in-the-loop)

```
APPROVAL_PLATFORMS=youtube,facebook,instagram
ADMIN_CHAT_ID=123456789
```

Shu platformalardagi har bir javob avval `ADMIN_CHAT_ID` chatiga boradi:
**✅ Yuborish**, **❌ Rad etish**, yoki loyiha xabariga *reply* qilib o'z matningizni yozsangiz —
o'sha matn yuboriladi. Telegram bot sozlangan bo'lishi shart. Botga admin chatdan avval `/start` yozing.

## 6. Docker bilan ishga tushirish (server uchun)

```bash
docker compose up -d --build     # bot + redis
docker compose logs -f bot       # loglar
docker compose down              # to'xtatish
```

Konteynerda `MEMORY_URL` avtomatik ichki Redis'ga ulanadi. Meta webhook 8000-portda.

## Testlar

```bash
python -m pytest
```

Gemini'ga so'rov yubormaydi. Redis/Postgres'ni ham sinash uchun `TEST_REDIS_URL` va
`TEST_POSTGRES_URL` o'zgaruvchilarini bering.

## Bilim bazasini to'ldirish

`data/knowledge.md` dagi `[kvadrat qavs]` joylarni to'ldiring. Har bir mavzu alohida
`## Sarlavha` bo'limi. Saqlagandan keyin qayta ishga tushirish shart emas.

## Cheklovlar va keyingi g'oyalar

- YouTube: faqat yangi izohlarning o'ziga javob beradi, javob ostidagi yozishmalarga emas.
- Admin javobni tahrirlasa, agent tarixida asl loyiha qoladi.
- Meta: rasm/stiker/ovozli xabarlar o'tkazib yuboriladi (faqat matn).
- Bilim bazasi kattalashsa: RAG (embedding + PostgreSQL pgvector).
