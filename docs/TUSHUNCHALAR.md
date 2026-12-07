# Asosiy tushunchalar

## 1. Oddiy chatbot va agent farqi

**Oddiy chatbot:** savol -> model -> javob. Bitta so'rov, model faqat o'zi bilganini aytadi.

**Agent:** model o'zi qaror qiladi: "javob berish uchun menga qo'shimcha ma'lumot kerak,
shu toolni chaqiraman". Natijani ko'radi, kerak bo'lsa yana tool chaqiradi, va faqat
yetarli ma'lumot yig'gach javob beradi. Ya'ni:

> **Agent = LLM + toollar + sikl (loop)**

## 2. Agent sikli (agent loop) — `app/agent.py`

```
foydalanuvchi xabari
        │
        ▼
┌──► Gemini'ga yuborish (tarix + toollar + system prompt)
│       │
│       ▼
│   response.function_calls bormi?  ── yo'q ──►  yakuniy javob (matn)
│       │ ha
│       ▼
│   toolni BIZ ishga tushiramiz (Python funksiya)
│       │
└── natijani function_response sifatida tarixga qo'shamiz
```

Muhim jihatlar:
- **Model toolni o'zi ishga tushirmaydi.** U faqat "`search_knowledge`ni `{"query": "..."}` bilan
  chaqir" deb so'raydi. Ishga tushirish — bizning kodimiz vazifasi. Shuning uchun biz har doim
  nazoratdamiz (keyin shu yerga "inson tasdig'i"ni qo'shamiz).
- Har bir tool chaqiruvining `id`si bor va natija aynan shu `id` bilan qaytariladi.
- Model bir javobda bir nechta toolni birdan so'rashi mumkin — natijalarning hammasi bitta
  `user` xabarida qaytariladi.
- `MAX_STEPS` — himoya: model cheksiz aylanib qolmasligi uchun.

## 3. Tool (asbob) — `app/tools.py`

Tool uch qismdan iborat:
1. **Nom** — `search_knowledge`
2. **Tavsif** — modelga toolni *qachon* ishlatishni tushuntiradi. Bu aslida prompt'ning bir
   qismi; yaxshi tavsif = to'g'ri ishlatish.
3. **Parametrlar sxemasi** (JSON Schema) — qanday argumentlar kerakligi.

Tool xato bersa, xatoni `{"error": ...}` ko'rinishida modelga qaytaramiz — model ko'pincha
o'zi tuzatib, qayta urinadi.

Kelajakdagi toollar: `get_schedule`, `reply_to_comment`, `escalate_to_human` va h.k.

## 4. System prompt — `SYSTEM_PROMPT`

Har bir so'rov bilan yuboriladigan "ish yo'riqnomasi": agent kim, qanday ohangda gapiradi,
qaysi qoidalarga amal qiladi. Foydalanuvchi uni ko'rmaydi. Masalan, bizda "bilim bazasida
yo'q narsani to'qib chiqarma" qoidasi bor — abituriyent uchun noto'g'ri sana yoki narx
juda qimmatga tushadi.

Maslahat: qoidani shunchaki buyruq qilib emas, *sababi* bilan yozing — model yaxshiroq
tushunadi.

## 5. Xotira — `app/memory.py`

Model API'si hech narsani eslab qolmaydi (stateless). Har safar butun suhbat tarixini
qaytadan yuboramiz. Tarixni biz saqlaymiz: hozircha RAM'da, keyin Redis/PostgreSQL'da.

Qoida: tarixga faqat qo'shamiz, eski xabarlarni o'zgartirmaymiz (Gemini javobidagi
"thought signature" ham o'zgarishsiz qaytarilishi kerak, aks holda keyingi qadam xato beradi).

## 6. Model javobini qanday tekshiramiz

Javobda `response.function_calls` bo'lsa — model tool so'rayapti, siklni davom ettiramiz;
bo'lmasa — `response.text` yakuniy javob. Javob umuman bo'lmasa (masalan, xavfsizlik
filtri), muloyim xabar beramiz.

## 7. Nega framework'siz?

LangChain, LlamaIndex kabi framework'lar shu siklni yashiradi. google-genai SDK'da ham
siklni o'zi bajaradigan "automatic function calling" bor — biz uni ataylab o'chirdik.
Avval qo'lda yozsangiz, keyin har qanday framework ichida nima bo'layotganini aniq
tushunasiz va xatolarni oson topasiz.

## 8. Faqat Gemini

Hozir loyiha faqat Google Gemini bilan ishlaydi (bepul limit o'rganish uchun yetarli).
Agent sikli g'oyasi har qanday model uchun bir xil: "yubor -> tool so'radimi? -> toolni
ishga tushir -> natijani qaytar -> takrorla"; boshqa modelda faqat API nomlari farq qiladi.
Bepul limitda bitta xabar 2-3 ta API so'rovi bo'lishi mumkin; limit oshsa (429) bot
"bir daqiqadan keyin qayta yozing" deydi.

## 9. Bilim bazasi: modelni o'qitish shart emas

Botga texnikum haqidagi ma'lumotni "o'rgatish" uchun modelni qayta o'qitmaymiz
(fine-tuning qilmaymiz). Buning o'rniga savol kelgan paytda kerakli faktlarni
tool orqali topib, modelga beramiz. Bu usul **retrieval** (qidirib topish) deyiladi:

1. Foydalanuvchi: "Qabulga qanday hujjatlar kerak?"
2. Model `search_knowledge("qabul hujjatlar")` toolini chaqiradi.
3. Tool `data/knowledge.md` dan mos bo'limni topib qaytaradi.
4. Model faqat shu matn asosida javob yozadi.

Afzalligi: ma'lumot o'zgarsa, faylni tahrirlash kifoya, model o'zgarmaydi. Model
"o'zidan to'qib" chiqarmasligi uchun system promptda faqat topilgan ma'lumotga
tayanish buyurilgan.

Hozir baza kichik, shuning uchun oddiy so'z bo'yicha qidiruv yetarli (so'zning
boshidagi 5 harfni solishtiramiz, chunki o'zbek tilida qo'shimchalar ko'p).
Baza kattalashsa (yuzlab sahifa, PDF hujjatlar), **RAG** ga o'tamiz: matnlar
embedding (ma'no vektori) ga aylantiriladi va vektor qidiruv (PostgreSQL + pgvector)
bilan ma'nosi yaqin bo'laklar topiladi. Bu keyingi qadamlardan biri.
