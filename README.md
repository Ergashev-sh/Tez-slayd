# Tez Slayd 🇺🇿

**Talabalar uchun AI yordamida o‘zbek tilida PowerPoint taqdimotlari tayyorlash platformasi.**

Tez Slayd Telegram bot va Telegram Mini App orqali ishlaydi. Taqdimot yaratish, shablon tanlash, balans, to‘lov va buyurtmalar Mini App ichida boshqariladi. Telegram chat esa Mini App’ni ochish, yordam va foydalanuvchi boshlagan to‘lovga chek biriktirish uchun xizmat qiladi.

> **Muhim arxitektura qarori:** taqdimot yaratish uchun `/create` buyrug‘i yoki chatdagi eski karta-chek-to‘lov ustasi ishlatilmaydi. Asosiy interfeys — Telegram Mini App. Production’da yagona bot runtime — webhook/WSGI.

---

## Hozirgi arxitektura

```text
Alwaysdata (Python WSGI)
└── wsgi.py
    └── webhook_app.py
        ├── Telegram webhook + durable update queue
        ├── miniapp_only_router.py   (Telegram chat: /start, /help, receipt deep-link)
        ├── miniapp_routes.py        (Mini App API va admin API)
        ├── src/billing/wallet.py   (UZS wallet, manual top-up, ledger)
        └── src/jobs/queue.py       (taqdimot generation queue)
```

- `wsgi.py` — Alwaysdata WSGI callable: `application`.
- `webhook_app.py` — yagona production Telegram webhook runtime.
- `miniapp_only_router.py` — chatda faqat Mini App kirish nuqtalari va to‘lov chekini qabul qilish.
- `miniapp_routes.py` — Mini App, buyurtma, balans, manual to‘lov va admin API.
- `src/billing/wallet.py` — tranzaksion wallet va idempotent ledger.
- `src/jobs/queue.py` — bardoshli generation navbati.

`main_bot.py` umumiy konfiguratsiya, DB va AI yordamchi funksiyalarini beradi. Uning ixtiyoriy lokal polling entrypoint’i ham faqat `miniapp_only_router`ni ulaydi. Production’da polling ishga tushirilmaydi.

## Foydalanuvchi oqimi

1. Foydalanuvchi Telegram botda `/start` bosadi va Mini App’ni ochadi.
2. Mavzu, slayd soni (10–25) va mavjud dizayn/shablon variantlarini Mini App’da tanlaydi.
3. Narx va balans Mini App’da ko‘rsatiladi.
4. Balans yetarli bo‘lsa, buyurtma yaratiladi va summa wallet’dan bitta tranzaksiya bilan yechiladi.
5. Balans yetarli bo‘lmasa, foydalanuvchi Mini App’da kamida 5 000 so‘mlik manual to‘ldirish so‘rovini yaratadi.
6. Foydalanuvchi to‘lov chekini faqat shu so‘rovga tegishli Telegram deep-link orqali yuboradi.
7. Admin Mini App’da chekni tasdiqlasa balans ledger orqali bir marta to‘ldiriladi; rad etsa sabab saqlanadi.
8. Taqdimot generation navbatiga yuboriladi. Muvaffaqiyatsiz yakunlangan buyurtma uchun refund idempotent tarzda qaytariladi.

## Mahsulot chegaralari

- Yakuniy fayl: native PowerPoint matn, shakl, jadval va diagrammalaridan tuzilgan tahrirlash mumkin bo‘lgan `.pptx`; foydalanuvchiga faqat shu fayl yuboriladi.
- Slaydlar: 10–25.
- Asosiy til: o‘zbek (lotin).
- PDF yaratish/yuborish yo‘q; PDF mahsulot deliverable’i emas.
- Template importer uchun qat’iy texnik oqim: tashqi PPTX/POTX → `ppttohtml.app` → HTML → Tez Slayd Template Importer → normallashtirilgan template package. Batafsil hujjat: [PPTtoHTML Template Importer](docs/TEMPLATE_IMPORTER_PPTTOHTML.md).
- `New dizayn/` ichidagi dizayn fayllari vizual source of truth hisoblanadi; ularni sababsiz almashtirmaslik kerak.

## Muhit sozlamalari

`.env.example` namunasi asosida maxfiy qiymatlarni server yoki lokal muhitda sozlang.

| O‘zgaruvchi | Vazifasi |
|---|---|
| `BOT_TOKEN` | Telegram bot tokeni |
| `ADMIN_ID` | Asosiy administrator Telegram ID |
| `GEMINI_API_KEY` | Google Gemini API kaliti |
| `APP_ENV` | `production` yoki `development` |
| `APP_SECRET_KEY` | Ilova uchun maxfiy kalit |
| `DATABASE_PATH` | SQLite bazasi yo‘li |
| `LOG_LEVEL` | Log darajasi |
| `WEBHOOK_SECRET` | Telegram webhook uchun mustaqil secret |
| `WEBHOOK_URL` | Production webhook URL |
| `ALLOW_POLLING` | Faqat lokal testda polling’ga ongli ruxsat |

**Karta raqami yoki karta egasi sozlamalari ishlatilmaydi.** To‘lov modeli — admin tasdiqlaydigan manual UZS wallet top-up. Haqiqiy token, API key yoki secret’larni GitHub’ga joylamang.

## Test va deploy

GitHub Actions `.github/workflows/tests.yml` quyidagilarni bajaradi:

- Python dependency o‘rnatish;
- `compileall`;
- `unittest discover -s tests -v`.

Deploy workflow faqat test workflow muvaffaqiyatli tugagach ishga tushishi kerak. Deploy uchun GitHub secret nomi `SSH_PRIVATE_KEY`; production application path:

`/home/tez-slayd-bot/app`

Production deploy’dan keyin quyidagilar alohida tekshiriladi: `/health`, `/miniapp`, Telegram webhook holati, worker/queue, SQLite va backup. GitHub CI muvaffaqiyati o‘z-o‘zidan production server sog‘lomligini isbotlamaydi.

## Xavfsizlik va ma’lumotlar

- `.env`, token, API key va SSH private key repozitoriyga qo‘shilmaydi.
- Wallet harakati `wallet_ledger`da yoziladi; idempotency kalitlari takroriy yechish/to‘ldirishni cheklaydi.
- Top-up faqat admin tasdiqlagandan keyin balansga qo‘shiladi.
- Buyurtma summasi order bilan bir DB transaction ichida yechiladi.
- Telegram’dagi “TEZ SLAYD — OMBORXONA” katta fayllar uchun arxiv manbasi; serverdagi vaqtinchalik fayllar doimiy saqlash ombori emas.
- Production’da yagona runtime webhook/WSGI; parallel polling instansiyasini ishga tushirmang.

## Rivojlantirish qoidalari

1. Avval mavjud arxitekturani tekshiring.
2. Har bir bosqichni alohida branch va PR’da bajaring.
3. Testdan o‘tmagan o‘zgarishni `main`ga birlashtirmang.
4. `main` — deploy manbasi.
5. Deploy’dan oldin CI; deploy’dan keyin production smoke-test.
6. Dizayn va foydalanuvchi oqimini texnik qulaylik uchun o‘zboshimchalik bilan o‘zgartirmang.

## Litsenziya

[MIT](LICENSE).
