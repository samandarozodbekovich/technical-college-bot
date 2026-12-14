"""Telegram UI texts: button labels and messages (uz, ru). User-facing, so not translated.
Data (directions, contacts...) lives in the database, not here."""

T = {  # UI texts: uz / ru
    "qabul": ("🎓 {year} — Qabul", "🎓 Приём {year}"),
    "murojaat": ("✍️ Murojaat qilish", "✍️ Обращение"),
    "about": ("🏫 Texnikum haqida", "🏫 О техникуме"),
    "kunlar": ("📅 Qabul", "📅 Приём"),  # contains: admission period + office hours
    "davr": ("🗓 Qabul davri", "🗓 Период приёма"),
    "rahbar": ("🕘 Qabul kunlari", "🕘 Дни приёма"),
    "kontakt": ("📞 Kontaktlar", "📞 Контакты"),
    "kanal": ("📢 Asosiy kanal", "📢 Основной канал"),
    "til": ("🌐 Tilni tanlash", "🌐 Выбрать язык"),
    "back": ("⬅️ Orqaga", "⬅️ Назад"),
    "cancel": ("❌ Bekor qilish", "❌ Отмена"),
    "later": ("⏭ Keyinroq", "⏭ Позже"),
    "send_phone": ("📱 Raqamni yuborish", "📱 Отправить номер"),
    # messages
    "choose_lang": ("Tilni tanlang / Выберите язык:", "Tilni tanlang / Выберите язык:"),
    "lang_set": ("✅ Til: o'zbekcha", "✅ Язык: русский"),
    "ask_phone": ("Siz bilan bog'lanishimiz uchun telefon raqamingizni yuboring (pastdagi tugma).",
                  "Отправьте номер телефона, чтобы мы могли с вами связаться (кнопка ниже)."),
    "phone_saved": ("✅ Raqamingiz saqlandi.", "✅ Номер сохранён."),
    "menu": ("Bo'limni tanlang yoki savolingizni yozing.", "Выберите раздел или напишите вопрос."),
    "choose_adm": ("Kim uchun qabul?", "Для кого приём?"),
    "appeal_ask": ("Savolingizni bitta xabarda yozing. Avval AI yordamchi javob beradi.",
                   "Напишите вопрос одним сообщением. Сначала ответит AI-помощник."),
    "appeal_wait": ("⏳ Murojaatingiz qabul qilindi, javob tayyorlanmoqda...",
                    "⏳ Обращение принято, готовим ответ..."),
    "fb_ok": ("👍 Qoniqarli", "👍 Удовлетворительно"),
    "fb_no": ("👎 Qoniqarsiz", "👎 Неудовлетворительно"),
    "fb_thanks": ("Rahmat! Yana savol bo'lsa, yozing.", "Спасибо! Если будут вопросы, пишите."),
    "fb_contacts": ("Batafsil ma'lumotni quyidagi kontaktlar orqali olishingiz mumkin. "
                    "Murojaatingiz mas'ul xodimga ham yuborildi.",
                    "Подробную информацию можно получить по контактам ниже. "
                    "Ваше обращение также передано ответственному сотруднику."),
    "appeal_phone": ("Avval telefon raqamingizni yuboring, shunda xodim siz bilan bog'lana oladi.",
                     "Сначала отправьте номер телефона, чтобы сотрудник мог с вами связаться."),
    "appeal_reply": ("📩 Murojaatingizga (№{id}) javob:\n\n{text}", "📩 Ответ на обращение (№{id}):\n\n{text}"),
    "choose_kunlar": ("Qaysi ma'lumot kerak?", "Какая информация нужна?"),
    "dates_title": ("🗓 O'qishga qabul davri", "🗓 Период приёма на учёбу"),
    "rahbar_title": ("🕘 Rahbariyat qabul kunlari", "🕘 Дни приёма руководства"),
    "rahbar_empty": ("Qabul kunlari tez orada qo'shiladi.", "Дни приёма скоро будут добавлены."),
    "contacts_title": ("📞 Kontaktlar", "📞 Контакты"),
    "open_channel": ("Kanalga o'tish", "Перейти в канал"),
}
