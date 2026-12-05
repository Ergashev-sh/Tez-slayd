# Tez Slayd — 0-bosqich to‘liq repository auditi

- Sana: 2026-12-05
- Repository: Ergashev-sh/Tez-slayd
- Audit qilingan branch: main
- Audit qilingan HEAD: 7591a5522d304cb2c49ac97eef43e8fc5fae6c72
- Audit turi: GitHub source, branch/PR, runtime, billing, queue, AI, template, export, CI/deploy va hujjatlar
- Audit PR: #70 — squash merge qilingan; merge commit: 245f5e3d7245a5063e8de3ce0de49b6b8ce1eae2
- PR CI: run #47537663803 — success (head 9785639c7f090a6d164644431ec056e3da6f1cc5)
- Keyingi hujjat-only main commitlar: 245f5e3d7245a5063e8de3ce0de49b6b8ce1eae2 va c40164a8018a7accd0fa04959f24ddf0d7af1629; source code o‘zgarmagan
- Natija: **Repository auditi bajarildi; production access/backup/restore dalili yo‘qligi sabab 0-bosqichning production qismi ochiq qoladi.**

## 1. GitHub source-of-truth

| Tekshiruv | Natija |
|---|---|
| Default branch | main |
| HEAD | 7591a5522d304cb2c49ac97eef43e8fc5fae6c72 |
| HEAD commit | docs: refresh final main SHA and completed PR audit (#69) |
| HEAD sanasi | 2026-12-05 07:12:51 UTC |
| Tree | 95 tracked files; recursive tree to‘liq qaytdi |
| Working source | main; eski Gamma branch’lari production source emas |
| Repo | GitHub connector orqali o‘qildi |

Root arxitektura va muhim modullar tasdiqlandi: wsgi.py, webhook_app.py, main_bot.py, miniapp_only_router.py, miniapp_routes.py, src/billing/wallet.py, src/jobs/queue.py, src/bot/storage.py, src/ai, src/templates, src/export, New dizayn, tests va scripts/backup_production.py.

## 2. Branch va PR auditi

Audit vaqtida 50 dan ortiq branch mavjud. Ularning hammasini merge qilish xavfsiz emas: ko‘pi eski prototype, Gamma chain yoki avvalgi integratsiya bosqichlariga tegishli.

Asosiy qarorlar:

- main — yagona canonical source.
- PR #53 Mini App-first/runtime integratsiyasi merge qilingan.
- PR #55 template catalog lifecycle merge qilingan.
- PR #56, #57, #58, #59, #61 AI contract/provider/repair/layout compatibility bosqichlari merge qilingan.
- PR #64 editable native PPTX export merge qilingan.
- PR #65 obsolete PDF/Chromium runtime dependency’larini olib tashlagan.
- PR #67 PowerPoint text auto-fit yaxshilanishi merge qilingan.
- PR #69 joriy main SHA va audit ma’lumotini yangilagan.
- Ochiq PR #62 Gemini provider timeout ishlari; alohida ko‘rib chiqilsin.
- Ochiq PR #19 eski production webhook runtime branch’i; funksiyalari main’da bor-yo‘qligi tekshirilmasdan merge qilinmasin.
- Ochiq Gamma PR #14–18 eski zanjirga bog‘langan; ularni main’ga ko‘r-ko‘rona merge qilish taqiqlanadi.
- Eski Click/card-payment PR #9 va eski balance PR #13 joriy manual wallet modeliga ko‘r-ko‘rona qo‘shilmasin.

## 3. Runtime va Mini App auditi

Tasdiqlangan oqim:

    Alwaysdata WSGI
      wsgi.py
        webhook_app.py
          Telegram webhook + SQLite update queue
          miniapp_only_router.py
          miniapp_routes.py
          SQLite FSM storage
          generation_jobs worker
          wallet ledger

Topilmalar:

- wsgi.py Flask application callable eksport qiladi.
- Production dispatcher faqat miniapp_only_router.router’ni ulaydi.
- Chatdagi eski /create va karta-payment router’lari production dispatcher’ga ulanmagan.
- /health runtime readiness tekshiruvini ataylab ishga tushiradi.
- Webhook secret avval tekshiriladi; noto‘g‘ri webhook request runtime’ni ishga tushirmaydi.
- WEBHOOK_SECRET alohida sozlanishi qo‘llab-quvvatlanadi, lekin u bo‘lmasa BOT_TOKEN’dan deterministik fallback ishlaydi. Bu fallback rotatsiya qilinmaydi va production’da qolmasligi kerak.
- Runtime SQLite-backed SQLiteStorage ishlatadi. main_bot.py ichidagi MemoryStorage importi eski/local kod qoldig‘i; production dispatcher undan foydalanmaydi.
- WSGI runtime startup va Telegram webhook real serverda tekshirilmagan.

## 4. Billing va order auditi

Tasdiqlangan:

- src/billing/wallet.py’da wallet_ledger, idempotency key va wallet posting mavjud.
- Top-up tasdiqlanishi pending_review holatidan conditional update bilan bir marta bajariladi.
- Admin tasdiqlagan top-up ledger credit va user balance update qiladi.
- Buyurtma debit/refund tranzaksion va idempotency kalitlari bilan himoyalangan.
- Mini App server narxni hisoblaydi; browser narxiga ishonmaslik qoidasi mavjud.
- Admin API’larda _is_admin tekshiruvi bor; adminlar ADMIN_ID va admins jadvalidan olinadi.
- Admin dashboard, orders, users, block, balance adjustment, pricing, payments, receipt review va template lifecycle API route’lari mavjud.

Cheklovlar:

- Admin UI’ning barcha sahifalari va tugmalari real Android Telegram Mini App’da bosib tekshirilmagan.
- Parallel approval/debit, concurrent worker, DB crash va real payment receipt ssenariylari production dalili bilan tasdiqlanmagan.
- Support javoblari, to‘liq business analytics, order cancellation va admin audit UX to‘liq mahsulot sifatida isbotlanmagan.

## 5. Queue, FSM va recovery auditi

- Telegram update queue SQLite’da saqlanadi.
- Generation queue generation_jobs jadvalida queued/processing/completed/failed holatlari, attempts, next_run_at, lease va refund_done maydonlariga ega.
- Claim jarayoni BEGIN IMMEDIATE bilan himoyalangan.
- Worker crash’dan qolgan processing job lease muddati tugagach qayta queue’ga qaytadi.
- Retry limiti va backoff mavjud.
- FSM src/bot/storage.py orqali SQLite’da saqlanadi.

Qolgan xavflar:

- Queue worker’ning real Alwaysdata restart/kill/recovery testi yo‘q.
- Dead-letter monitoring, alerting va admin retry UX to‘liq tasdiqlanmagan.
- Bitta server process/worker modeli va SQLite concurrency chegaralari production yuklamasida tekshirilmagan.

## 6. AI, template va export auditi

- src/ai/provider.py: Gemini provider adapter mavjud.
- src/ai/content_contract.py: strukturali presentation output validatsiyasi mavjud.
- main_bot.py: retry va invalid outline uchun bounded repair oqimi mavjud.
- src/templates/catalog.py: manifest validatsiyasi, package hash, publish/unpublish va layout compatibility mavjud.
- New dizayn — dizayn source of truth; undagi fayllar audit davomida o‘zgartirilmadi.
- src/templates/slide_renderer.py HTML/CSS semantic preview/render modelini tuzadi.
- src/export/pptx_native.py native editable PowerPoint text/shapes/tables/chart elementlarini yaratadi.
- src/export/browser.py nomi tarixiy; joriy implementatsiya Chromium/Playwright ishga tushirmaydi. U HTML semantic modelni tekshiradi va native PPTX export’ga uzatadi.
- Yakuniy deliverable — faqat editable 16:9 PPTX. PDF yaratish/yuborish joriy talab emas.

Muhim cheklov:

- HTML/CSS renderer va native PPTX renderer bitta semantic input’dan foydalansa-da, HTML preview bilan PowerPoint ko‘rinishining piksel darajasida parity kafolati yo‘q.
- Image provider/haqiqiy rasm qidirish, source citation va ilmiy faktlarni claim-level tekshirish production order oqimida tasdiqlanmagan. Ayrim image role’lar placeholder bilan chiqishi mumkin.
- Visual scoring, screenshot regression va barcha 10–25 slide count/theme kombinatsiyasi bo‘yicha inson QA hali yakunlanmagan.

## 7. CI va deploy auditi

Workflow:

- Tests: Node slide-preview.js syntax check, Python 3.12 dependency install, compileall, unittest discover -s tests.
- Deploy: faqat muvaffaqiyatli main Tests workflow’dan keyin ishlaydi; target SHA latest main bilan solishtiriladi; backup script chaqiriladi; staging source’da compile, WSGI import va test bajariladi; keyin activation va live /health hamda /miniapp smoke-check.
- GitHub Actions secret nomi SSH_PRIVATE_KEY; deploy target /home/tez-slayd-bot/app.

Dalil:

- Main code commit 8c20886ab1853bfdc8d486895d0e4fec4bbff239 uchun Tests run #47492653227 — **success**.
- Main deploy run #47492693620 — **failure**.
- Keyingi docs-only PR #69 CI run #47492829663 — **success**.
- 0-bosqich audit PR #70 CI run #47537663803 — **success**; PR #70 `main`ga squash merge qilindi (merge commit `245f5e3d7245a5063e8de3ce0de49b6b8ce1eae2`).
- Deploy run #47492693620 job logida SSH host `ssh-tez-slayd-bot.alwaysdata.net`, username `tez-slayd-bot` bilan ulanishdan keyin remote `This account is currently not available` deb chiqargan. Deploy skripti [1/8] qadamiga ham yetib bormagan; demak backup, staging, source activation va live smoke-check bajarilmagan.
- Bu login shell/account access muammosi; deploy logida private key maskalangan va autentifikatsiya xatosi emas, remote account shell javobi qayd etilgan.
- GitHub CI muvaffaqiyati production server ishlayotganini isbotlamaydi.

## 8. Auditda aniqlangan muhim hujjat/code ziddiyatlari

1. Yakuniy texnik MD ichida avvalgi PDF + image-based PPTX talabi va joriy editable PPTX-only qarori birga qolgan. Joriy qaror: editable PPTX only.
2. MD’dagi eski 0.2 audit jadvali billing ledger, durable generation queue, SQLite FSM, webhook secret va admin panel haqida eskirgan xulosalarni saqlab qolgan.
3. New dizayn/README.md ayrim joylarda eski karta rekvizitlari va demo admin panelni tasvirlaydi; root README esa manual wallet va ishlaydigan admin API’ni tasvirlaydi. Root README + current code ustuvor.
4. src/export/browser.py nomi Chromium export bor degan noto‘g‘ri taassurot berishi mumkin; modul native editable PPTX adapter sifatida ishlaydi.
5. Joriy main code’da 10–25 slide range, 6 theme ID va native PPTX yo‘li mavjud; lekin barcha tema/slayd soni kombinatsiyalarining vizual acceptance dalili yo‘q.

## 9. 0-bosqich yakuniy holati

### Bajarilgan

- [x] Joriy main HEAD va tree qayta tekshirildi.
- [x] Root va muhim source modullar inventarizatsiya qilindi.
- [x] Branch va ochiq PR’lar ko‘rib chiqildi; eski Gamma chain’ni ko‘r-ko‘rona merge qilish xavfi qayd etildi.
- [x] Canonical runtime va Mini App-only oqimi tekshirildi.
- [x] Wallet, top-up, order debit/refund va admin authorization kodlari ko‘rib chiqildi.
- [x] Durable generation queue, retry/lease va SQLite FSM tekshirildi.
- [x] AI contract/provider, template catalog va native PPTX export tekshirildi.
- [x] CI/deploy workflow va oxirgi Actions natijalari tekshirildi.
- [x] Dizayn source-of-truth va eski hujjat ziddiyatlari qayd etildi.
- [x] Hech qanday secret qiymati audit hisobotiga yozilmadi; dizayn asset’lariga tegilmadi.

### Production sababli ochiq qolgan majburiy ishlar

- [ ] Alwaysdata SSH/login shell blokatori tuzatilishi.
- [ ] Live server HEAD/deploy SHA olinib GitHub main bilan solishtirilishi.
- [ ] Production .env qiymatlarini oshkor qilmasdan mavjudligi tekshirilishi; mustaqil WEBHOOK_SECRET o‘rnatilganligi tasdiqlanishi.
- [ ] Deploy oldidan real DB, uploads, archive, template asset va config backup olinishi.
- [ ] Backup restore test (DB integrity + ilova fayllari + config) bajarilishi.
- [ ] Deploy workflow muvaffaqiyatli o‘tishi; /health va /miniapp live smoke-test natijasi olinishi.
- [ ] Telegram getWebhookInfo, pending update, webhook secret va worker holati real serverdan tekshirilishi.
- [ ] Real test Telegram user orqali Mini App order, admin top-up approval, generation, PPTX delivery va refund E2E sinovi.

**Qaror:** 0-bosqichning repository/source audit qismi yakunlandi. Lekin bosqichning production source verification + backup/restore qismi SSH blokatori sabab yopilmagan. Shuning uchun butun 0-bosqichni 100% complete deb belgilash mumkin emas. Bu blokator 1–12 bosqich kod ishlarini davom ettirishga to‘sqinlik qilmaydi, lekin production release’ni taqiqlaydi.

## 10. Keyingi aniq ish

Birinchi navbatda Alwaysdata hisobidagi tez-slayd-bot SSH foydalanuvchisining login shell/access holatini tiklash. So‘ng deploy workflow’ni qayta ishga tushirib, yuqoridagi production checklist’ni dalil bilan yopish. Secret yoki token qiymatlarini hech qachon chatga yoki audit log’ga yubormaslik.
