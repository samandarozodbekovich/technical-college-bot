# Social Agent — 1-qadam: Telegram + Claude agent

Ijtimoiy tarmoqlarda mijozlarga javob beradigan AI agentning birinchi versiyasi.
Hozircha faqat Telegram. Agent sikli hech qanday framework'siz, qo'lda yozilgan.

## Tuzilma

```
social-agent/
├── main.py          # Telegram botni ishga tushirish
├── cli.py           # Telegram'siz, terminalda sinash
├── app/
│   ├── agent.py     # AGENT LOOP + system prompt  <- eng muhim fayl
│   ├── tools.py     # toollar (get_current_time, search_faq)
│   ├── memory.py    # har bir chat tarixi (hozircha RAM'da)
│   ├── bot.py       # Telegram adapteri (aiogram 3)
│   └── config.py    # .env dan sozlamalar
├── data/faq.json    # namuna FAQ bazasi — o'zingiznikiga almashtiring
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
2. **Claude API kaliti:** https://console.anthropic.com -> API Keys -> Create Key ->
   `.env` dagi `ANTHROPIC_API_KEY=` ga qo'ying. (Hisobga ozgina balans qo'shish kerak.)
   Muqobil: `ant` CLI o'rnatilgan bo'lsa `ant auth login` bilan brauzer orqali kirish
   mumkin — unda kalit kerak emas.
3. **Ixtiyoriy:** `ALLOWED_USER_IDS` ga o'z Telegram ID'ingizni yozing (@userinfobot
   ko'rsatadi), shunda sinov paytida bot faqat sizga javob beradi.

## Ishga tushirish

```bash
python cli.py     # avval terminalda sinab ko'ring — loglarda har bir qadam ko'rinadi
python main.py    # keyin Telegram bot
```

 Botga yozib ko'ring:
- "Salom, ish vaqtingiz qanday?" -> agent `search_faq` toolini chaqiradi
- "Toshkentda hozir soat nechi?" -> `get_current_time`
- "Yetkazib berish bormi va bugun qaysi kun?" -> ikkala tool birga
- "Sizlarda chegirma bormi?" -> FAQ'da yo'q, agent to'qib chiqarmasligi kerak

Loglarda `qadam=1 stop_reason=tool_use`, `tool search_faq(...)`, `qadam=2 stop_reason=end_turn`
kabi qatorlarni ko'rasiz — bu agent siklining o'zi.

## Sozlamalar

| O'zgaruvchi | Standart | Izoh |
|---|---|---|
| `CLAUDE_MODEL` | `claude-opus-5-5` | Arzonroq variant: `claude-sonnet-5-5` yoki `claude-haiku-5-5` |
| `CLAUDE_EFFORT` | `medium` | `low` / `medium` / `high` — qanchalik chuqur o'ylashi (va narxi) |

## O'zingiz sinab ko'ring (mashqlar)

1. `data/faq.json` ga o'z biznesingiz savollarini yozing.
2. `app/tools.py` ga yangi tool qo'shing, masalan `check_order_status(order_id)`
   (hozircha soxta ma'lumot qaytarsin). Uchta joyni o'zgartirish kerak: funksiya,
   `TOOLS` dagi sxema, `HANDLERS`.
3. `SYSTEM_PROMPT` dagi ohangni o'zgartirib, javoblar qanday o'zgarishini kuzating.

## Keyingi qadamlar

2. Umumiy platforma adapteri interfeysi (Telegram'ni shunga o'tkazish) + xotirani Redis/PostgreSQL'ga
3. YouTube izohlari (Data API v3)
4. Instagram / Facebook (Meta Graph API, FastAPI webhook)
5. Javobni yuborishdan oldin inson tasdig'i (human-in-the-loop) + Docker deploy
