# Tez Slayd — 1-bosqich yakuniy audit va yopish dalolatnomasi

Sana: 2026-12-04  
Repo: `Ergashev-sh/Tez-slayd`  
Asosiy branch: `main`  
Ish branchi: `stage-1/close-audit`

## Maqsad

1-bosqichning maqsadi — mavjud kodni yagona Mini App-first arxitekturaga keltirish, wallet va deploy oqimining chegaralarini tasdiqlash, hujjatlarni amaldagi kodga moslash va keyingi AI/template bosqichlari uchun barqaror asos yaratish.

## Tekshiruv natijalari

### 1. Canonical runtime

Production kirish nuqtasi:

```text
wsgi.py
  └── webhook_app.py
      ├── Telegram webhook + durable update queue
      ├── miniapp_only_router.py
      ├── miniapp_routes.py
      ├── src/billing/wallet.py
      └── src/jobs/queue.py
```

- `wsgi.py` Flask application'ni `application` callable sifatida eksport qiladi.
- `webhook_app.py` production dispatcher'ga faqat `miniapp_only_router.router`ni ulaydi.
- `miniapp_only_router.py` chatda Mini App start/help va to‘lovga bog‘langan chek qabul qilishni bajaradi.
- `main_bot.py` umumiy DB/config/AI yordamchi modullarini beradi; lokal polling entrypoint endi faqat Mini App routerini ulaydi.
- Production polling guard saqlangan; ikkinchi bot instansiyasi production'da odatiy holatda ishga tushmaydi.

### 2. Mini App va wallet

- Mini App API `miniapp_routes.py`da joylashgan.
- Manual top-up `src/billing/wallet.py` orqali yaratiladi.
- Balans faqat admin tasdiqlagan top-up'dan keyin ledger orqali to‘ldiriladi.
- Buyurtma yaratish jarayonida debit `BEGIN IMMEDIATE` tranzaksiyasi ichida bajariladi.
- Debit uchun `order-debit:{order_id}` idempotency key ishlatiladi.
- Generation yakuniy xatoda refund ham idempotent ledger yozuvi bilan qaytariladi.
- Wallet unit-testlari top-up, admin approval, receipt takrorlanishi, rad etish, opening balance migration va debit idempotency holatlarini qamrab oladi.

### 3. Hujjatlar

- README eski `/create` wizard va karta-to‘lov ko‘rsatmalaridan tozalandi; Mini App-first/manual wallet oqimi bilan yangilandi.
- PPTtoHTML Template Importer texnik qo‘shimchasi hujjat branchidan ushbu branchga olib kelindi.
- `.env.example`dan eskirgan karta/provider maydonlari olib tashlandi.
- Yakuniy texnik topshiriq `YAKUNIY_TEXNIK_TOPSHIRIQ.md` repository'da saqlanadi.

### 4. Test va deploy

- Joriy `main` baseline commit `f529dd35a981a7370094fdf07723752a6a1602f4` uchun GitHub Actions run `47186456237` muvaffaqiyatli tugagan.
- Ushbu branch yangi regression test qo‘shadi: `main_bot.py` lokal polling entrypoint legacy `/create` yoki karta routerlarini mount qilmasligi.
- PR branchining CI natijasi merge'dan oldin muvaffaqiyatli bo‘lishi shart.
- Deploy workflow test workflow muvaffaqiyatidan keyin ishlaydi; SSH secret nomi `SSH_PRIVATE_KEY`.
- Deploy script yangilandi: source aktivatsiyasidan keyin `/health` va `/miniapp` uchun live HTTP smoke-check bajaradi. `/health` JSON javobida `ok=true` va `runtime=ready` bo‘lishi shart; tekshiruv muvaffaqiyatsiz bo‘lsa deploy rollback qiladi.

## Ushbu branchdagi o‘zgarishlar

1. `main_bot.py` yuqori qismidagi eski karta va `/create` ishga tushirish yo‘riqnomasi olib tashlandi.
2. Eski karta sozlamalari `Settings`dan olib tashlandi.
3. `main_bot.py` polling entrypoint faqat `miniapp_only_router.router`ni ulaydi.
4. README Mini App-first/manual wallet modeliga moslandi.
5. PPTtoHTML importer hujjati `docs/TEMPLATE_IMPORTER_PPTTOHTML.md` mainline'ga olib kelindi.
6. `.env.example` yangilandi.
7. `tests/test_miniapp_only_entrypoint.py` regression guard qo‘shildi.

## Yopish mezonlari

- [x] Production WSGI/webhook arxitekturasi va Mini App-only router kodda mavjud.
- [x] Manual wallet va order debit/refund mexanizmlari kodda mavjud.
- [x] Wallet uchun avtomatik testlar mavjud.
- [x] README va environment namunasi yangi arxitekturaga moslandi.
- [x] PPTtoHTML importer texnik qo‘shimchasi branchga qo‘shildi.
- [x] Lokal polling entrypoint Mini App-only qilib cheklangan.
- [x] Main baseline CI muvaffaqiyatli.
- [x] Ushbu PR commitida CI muvaffaqiyatli: run `47370269593`, Python compile passed, `110` unit-test passed (commit `b636abe2cd8bfb7f8c7389142bf7a311ab1b26dc`).
- [ ] Alwaysdata SSH foydalanuvchisining login shell holati tiklandi va GitHub Deploy workflow SSH bosqichidan o‘tdi.
- [ ] PR merge/deploy'dan keyin avtomatik `/health` va `/miniapp` live smoke-check muvaffaqiyatli tugadi; Telegram webhook, worker queue va DB/backup loglari ko‘rib chiqildi.

## Muhim cheklov va hozirgi deploy blokatori

GitHub Actions testlari production serverning ishlayotganini isbotlamaydi. Joriy `main` commit uchun Tests run `47186456237` muvaffaqiyatli, ammo unga bog‘langan Deploy run `47186652954` SSH bosqichida muvaffaqiyatsiz tugagan. Remote javobi: `This account is currently not available.`

Bu javob koddagi Python xatosi emas; SSH sessiyasi ochilgach remote login shell ishga tushmayotganini bildiradi. Alwaysdata boshqaruv panelidagi `Remote access → SSH/SFTP` bo‘limida GitHub Actions ishlatayotgan SSH foydalanuvchisining shell turi/holati tekshirilishi kerak. Ushbu muhitdan Alwaysdata hisob sozlamasini o‘zgartirish imkoniyati yo‘q. Mustaqil DNS/HTTP tekshiruvi ham ushbu ish muhitida bajarilmadi.

Deploy workflow'ga `/health` va `/miniapp` live smoke-check qo‘shildi; u SSH kirishi tiklangandan keyin ishlaydi. Shuning uchun hozircha production release yakunlandi deb belgilash mumkin emas.

## Yakuniy qaror

**1-bosqichning repository/code/documentation ishlari tayyorlanmoqda, lekin 1-bosqich hozircha yopilmagan.** PR CI, Alwaysdata SSH deploy, production smoke-test va server holati tasdiqlanmaguncha PR merge qilinmaydi. Deploy blokatori tuzatilgach, test va live tekshiruv qayta bajariladi.
