# Social Agent — 1-qadam: Telegram + Gemini agent

Ijtimoiy tarmoqlarda mijozlarga javob beradigan AI agentning birinchi versiyasi.
Hozircha faqat Telegram. Agent sikli hech qanday framework'siz, qo'lda yozilgan.
Model: **Google Gemini** (bepul limit bilan).

## Tuzilma

```
social-agent/
├── main.py          # Telegram botni ishga tushirish
├── cli.py           # Telegram'siz, terminalda sinash
├── app/
│   ├── agent.py     # AGENT LOOP + system prompt  <- eng muhim fayl
│   ├── tools.py     # toollar (get_current_time, search_knowledge)
│   ├── memory.py    # har bir chat tarixi (hozircha RAM'da)
│   ├── bot.py       # Telegram adapteri (aiogram 3)
│   └── config.py    # .env dan sozlamalar
├── data/knowledge.md # texnikum bilim bazasi — o'z ma'lumotingiz bilan to'ldiring
└── docs/TUSHUNCHALAR.md  # agent, tool, system prompt tushuntirishlari
```

## O'rnatish

Python 3.11+ kerak.

```bash
cd social-agent
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
```

### Tokenlar (faqat .env fayliga yozing, hech kimga yubormang)

1. **Telegram token:** Telegram'da @BotFather -> `/newbot` -> nom bering -> berilgan tokenni
   `.env` dagi `TELEGRAM_BOT_TOKEN=` ga qo'ying.
2. **Gemini API kaliti (bepul):** https://aistudio.google.com -> Get API key -> Create API key ->
   `.env` dagi `GEMINI_API_KEY=` ga qo'ying. Bepul limit o'rganish uchun yetarli.
3. **Ixtiyoriy:** `ALLOWED_USER_IDS` ga o'z Telegram ID'ingizni yozing (@userinfobot
   ko'rsatadi), shunda sinov paytida bot faqat sizga javob beradi.

## Ishga tushirish

```bash
python cli.py     # avval terminalda sinab ko'ring — loglarda har bir qadam ko'rinadi
python main.py    # keyin Telegram bot
```

 Botga yozib ko'ring:
- "Salom, ish vaqtingiz qanday?" -> agent `search_knowledge` toolini chaqiradi
- "Toshkentda hozir soat nechi?" -> `get_current_time`
- "Qabul qachon boshlanadi va bugun qaysi kun?" -> ikkala tool birga
- "Yotoqxona bormi?" -> bilim bazasida bo'lmasa, agent to'qib chiqarmasligi kerak

Loglarda `qadam=1 function_calls=['search_knowledge', ...]`, `tool search_knowledge(...)`, `qadam=2 function_calls=[]`
kabi qatorlarni ko'rasiz — bu agent siklining o'zi.

## Sozlamalar

| O'zgaruvchi | Standart | Izoh |
|---|---|---|
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini modeli. Kuchliroq: `gemini-3.5-flash` (band bo'lsa 503 beradi) |

`TELEGRAM_PROXY` (ixtiyoriy): api.telegram.org ga ulanib bo'lmasa, proxy manzili, masalan `socks5://127.0.0.1:1080` yoki `http://host:port`.

## Bilim bazasini to'ldirish

Bot texnikum haqidagi savollarga faqat `data/knowledge.md` dagi ma'lumot asosida javob beradi.
Faylni oddiy matn muharririda oching va `[kvadrat qavs]` ichidagi joylarni to'ldiring.
Har bir mavzu alohida `## Sarlavha` bo'limi bo'lsin. Saqlagandan keyin botni qayta ishga
tushirish shart emas: fayl har bir so'rovda qaytadan o'qiladi.

## O'zingiz sinab ko'ring (mashqlar)

1. `data/knowledge.md` ga texnikumingiz ma'lumotlarini yozing.
2. `app/tools.py` ga yangi tool qo'shing, masalan `get_schedule(group)` — guruh dars jadvalini qaytarsin.
   Uchta joyni o'zgartirish kerak: funksiya, `TOOLS` dagi sxema, `HANDLERS`.
3. `SYSTEM_PROMPT` dagi ohangni o'zgartirib, javoblar qanday o'zgarishini kuzating.

## Keyingi qadamlar

2. Umumiy platforma adapteri interfeysi (Telegram'ni shunga o'tkazish) + xotirani Redis/PostgreSQL'ga
3. YouTube izohlari (Data API v3)
4. Instagram / Facebook (Meta Graph API, FastAPI webhook)
5. Javobni yuborishdan oldin inson tasdig'i (human-in-the-loop) + Docker deploy
