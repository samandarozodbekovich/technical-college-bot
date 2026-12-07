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
┌──► Claude'ga yuborish (tarix + toollar + system prompt)
│       │
│       ▼
│   stop_reason == "tool_use"?  ── yo'q ──►  yakuniy javob (end_turn)
│       │ ha
│       ▼
│   toolni BIZ ishga tushiramiz (Python funksiya)
│       │
└── natijani tool_result sifatida tarixga qo'shamiz
```

Muhim jihatlar:
- **Model toolni o'zi ishga tushirmaydi.** U faqat "`search_faq`ni `{"query": "..."}` bilan
  chaqir" deb so'raydi. Ishga tushirish — bizning kodimiz vazifasi. Shuning uchun biz har doim
  nazoratdamiz (keyin shu yerga "inson tasdig'i"ni qo'shamiz).
- Har bir `tool_use` blokining `id`si bor va `tool_result` aynan shu `id` bilan qaytarilishi shart.
- Model bir javobda bir nechta toolni birdan so'rashi mumkin — natijalarning hammasi bitta
  `user` xabarida qaytariladi.
- `MAX_STEPS` — himoya: model cheksiz aylanib qolmasligi uchun.

## 3. Tool (asbob) — `app/tools.py`

Tool uch qismdan iborat:
1. **Nom** — `search_faq`
2. **Tavsif** — modelga toolni *qachon* ishlatishni tushuntiradi. Bu aslida prompt'ning bir
   qismi; yaxshi tavsif = to'g'ri ishlatish.
3. **Parametrlar sxemasi** (JSON Schema) — qanday argumentlar kerakligi. `strict: true`
   model aynan shu sxemaga mos argument yuborishini kafolatlaydi.

Tool xato bersa, xatoni `is_error: true` bilan modelga qaytaramiz — model ko'pincha o'zi
tuzatib, qayta urinadi.

Ijtimoiy tarmoq agentimiz uchun kelajakdagi toollar: `reply_to_comment`, `get_post_info`,
`check_order_status`, `escalate_to_human` va h.k.

## 4. System prompt — `SYSTEM_PROMPT`

Har bir so'rov bilan yuboriladigan "ish yo'riqnomasi": agent kim, qanday ohangda gapiradi,
qaysi qoidalarga amal qiladi. Foydalanuvchi uni ko'rmaydi. Masalan, bizda "FAQ'da yo'q
narsani to'qib chiqarma" qoidasi bor — biznes uchun bu juda muhim.

Maslahat: qoidani shunchaki buyruq qilib emas, *sababi* bilan yozing — model yaxshiroq
tushunadi.

## 5. Xotira — `app/memory.py`

Claude API hech narsani eslab qolmaydi (stateless). Har safar butun suhbat tarixini qaytadan
yuboramiz. Tarixni biz saqlaymiz: hozircha RAM'da, keyin Redis/PostgreSQL'da.

Qoida: tarixga faqat qo'shamiz, eski xabarlarni o'zgartirmaymiz (model javobidagi
"thinking" bloklari ham o'zgarishsiz qaytarilishi kerak).

## 6. stop_reason qiymatlari

| Qiymat | Ma'nosi | Biz nima qilamiz |
|---|---|---|
| `end_turn` | Model javobini tugatdi | Matnni foydalanuvchiga yuboramiz |
| `tool_use` | Tool chaqirmoqchi | Toolni ishga tushirib, siklni davom ettiramiz |
| `max_tokens` | Javob limitga yetib kesildi | Bor matnni yuboramiz |
| `refusal` | Xavfsizlik sababli rad etildi | Muloyim xabar beramiz |

## 7. Nega framework'siz?

LangChain, LlamaIndex kabi framework'lar shu siklni yashiradi. Avval qo'lda yozsangiz,
keyin har qanday framework yoki Anthropic'ning tayyor "Tool Runner"/"Managed Agents"
yechimlari ichida nima bo'layotganini aniq tushunasiz va xatolarni oson topasiz.

## 8. Bir xil agent, ikki xil model: Claude va Gemini

Agent sikli modelga bog'liq emas: "yubor -> tool so'radimi? -> toolni ishga tushir ->
natijani qaytar -> takrorla". Faqat API'dagi nomlar farq qiladi:

| Tushuncha | Claude (Anthropic) | Gemini (google-genai) |
|---|---|---|
| Suhbat tarixi | `messages=[...]` | `contents=[...]` |
| Modelning roli | `"assistant"` | `"model"` |
| System prompt | `system="..."` | `config.system_instruction="..."` |
| Tool tavsifi | `input_schema` | `FunctionDeclaration(parameters_json_schema=...)` |
| Model tool so'radi | `stop_reason == "tool_use"` | `response.function_calls` bo'sh emas |
| Tool natijasi | `tool_result` bloki | `types.Part.from_function_response(...)` |

Shuning uchun `app/tools.py` dagi `TOOLS` ro'yxati neytral (`name`, `description`,
`parameters`), har bir provayder (`app/llm/...`) uni o'z formatiga o'giradi.

Muhim qoidalar (ikkala modelda ham):

- Model javobini tarixga **o'zgartirmasdan** qo'shing. Gemini 3 javobida
  "thought signature" bor — uni yo'qotsangiz, keyingi qadam xato beradi.
- Model bir nechta tool so'rasa, **barcha** natijalarni **bitta** user xabarida qaytaring.
- google-genai SDK'da "automatic function calling" bor — siklni o'zi yuritadi.
  Biz uni **ataylab o'chirdik**, chunki maqsad siklni ko'rish va tushunish.
- Tarix formati har xil, shuning uchun provayderni almashtirgandan keyin `/reset` qiling.

Bepul limit haqida: Gemini'ning bepul darajasida daqiqasiga va kuniga so'rovlar soni
cheklangan. Bitta foydalanuvchi xabari 2-3 ta API so'rovi bo'lishi mumkin (tool
chaqiruvi + yakuniy javob). Limit oshsa API 429 xatosini qaytaradi — bot buni
ushlab, "bir daqiqadan keyin qayta yozing" deb javob beradi.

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
