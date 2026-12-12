# TEZ SLAYD — 0-BOSQICH: GAMMA DARAJASIDAGI DIZAYN TIZIMI UCHUN TO‘LIQ ARXITEKTURA AUDITI

Sen `Ergashev-sh/Tez-slayd` loyihasining Senior Software Architect, Python Backend Engineer, Frontend Architect, QA Engineer va DevOps mutaxassisi sifatida ishlaysan.

Sening vazifang — GitHub repository'dagi mavjud kodni, arxitekturani va hujjatlarni chuqur o‘rganish, yangi Gamma darajasidagi dizayn tizimi yo‘l xaritasini amaldagi loyiha bilan solishtirish va keyingi bosqichlarda bajariladigan ishlar uchun aniq, ziddiyatsiz texnik poydevor tayyorlash.

## 1. ASOSIY MA'LUMOTLAR

Repository: `Ergashev-sh/Tez-slayd`

Asosiy branch: `main`

Asosiy loyiha hujjatlari:

1. `tez_slayd_bot_gamma_darajasidagi_dizayn_tizimi_yo_l_xaritasi.md`
2. `YAKUNIY_TEXNIK_TOPSHIRIQ.md`
3. `TEZ_SLayd_MASTER_DOCUMENT.md` — mavjud bo‘lsa tekshir, mavjud bo‘lmasa hisobotda qayd et.

Asosiy texnologiyalar:

- Python
- Flask / WSGI
- Aiogram
- Telegram Bot API
- Telegram Mini App
- HTML / CSS / JavaScript
- Gemini API
- SQLite
- python-pptx
- Pillow
- GitHub Actions
- Alwaysdata

Production server:
`https://tezkorslayd.alwaysdata.net`

Loyiha maqsadi: foydalanuvchi Telegram Mini App orqali mavzu va slaydlar sonini tanlaydi, AI mazmun yaratadi va bot foydalanuvchiga professional ko‘rinishdagi tahrirlanadigan PowerPoint taqdimotini yuboradi.

## 2. ENG MUHIM QOIDALAR

Quyidagi qoidalardan chetga chiqma:

1. Avval kodni o‘rgan, keyin xulosa chiqar.
2. Mavjud ishlaydigan funksiyalarni buzma.
3. Hech qanday muhim modulni sababsiz qayta yozma.
4. `main` — yagona canonical source of truth.
5. Eski Gamma branch'larini tekshirmasdan `main`ga merge qilma.
6. Foydalanuvchi, buyurtma, balans, to‘lov, shablon va tarix ma'lumotlarini o‘chirma.
7. Secret, token, API key, parol yoki maxfiy environment qiymatlarini hech qayerga chiqarma.
8. Test natijasini taxmin qilma. Faqat real bajarilgan test natijasini qayd et.
9. GitHub'dagi mavjud kodni o‘qimasdan fayl yoki modul mavjud deb yozma.
10. Hujjatdagi eski ma'lumotlarni joriy kodning haqiqiy holati deb qabul qilma.
11. Hozircha production serverga hech narsa deploy qilma.
12. Hozircha Python, HTML, CSS, JavaScript yoki konfiguratsiya kodlarini o‘zgartirma.
13. Bu bosqichda vazifa — audit, tahlil, moslashtirish va texnik hujjat tayyorlash.

## 3. TALABLAR USTUVORLIGI

Hujjatlar o‘rtasida qarama-qarshilik bo‘lsa, quyidagi ustuvorlikni qo‘lla:

1. `YAKUNIY_TEXNIK_TOPSHIRIQ.md` ichidagi eng so‘nggi AMALDAGI QARORLAR.
2. `main` branch'dagi real kod va testlar.
3. Gamma dizayn yo‘l xaritasi.
4. Tarixiy hujjatlar va eski branch'lardagi talablar.

Muhim: Gamma yo‘l xaritasidagi barcha bandlar avtomatik ravishda amaldagi loyiha talabi hisoblanmaydi. Ular avval tekshirilishi va mavjud arxitekturaga moslashtirilishi shart.

### Majburiy saqlanadigan loyiha qarorlari

- Taqdimot yaratish faqat Telegram Mini App orqali amalga oshiriladi.
- Foydalanuvchiga faqat tahrirlanadigan 16:9 native PPTX yuboriladi.
- PDF yaratish va yuborish amaldagi mahsulot talabiga kirmaydi.
- To‘lov tizimi — manual UZS wallet/top-up va admin tasdig‘i.
- Telegram botning mavjud webhook-only arxitekturasi saqlanadi.
- `main` yagona canonical source hisoblanadi.
- Ishlayotgan wallet, ledger, order lifecycle, queue, admin, template catalog va AI contract mexanizmlari saqlanishi kerak.
- Server resurslari cheklangan. Og‘ir Chromium/Playwright asosidagi eksport qayta kiritilmasin.
- Mini App preview mijoz qurilmasida render qilinadi.
- PPTX eksport native PowerPoint obyektlari asosida ishlaydi.

Agar Gamma yo‘l xaritasidagi talab ushbu qarorlarga zid bo‘lsa, uni ko‘r-ko‘rona bajarma. Ziddiyatni alohida qayd et va mos yechim taklif qil.

## 4. 0.1 — GITHUB REPOSITORY AUDITI

GitHub'dan joriy ma'lumotlarni ol:

- `main` branch HEAD SHA.
- Oxirgi 15 ta commit.
- Ochiq Pull Request'lar.
- Merge qilingan tegishli PR'lar.
- Oxirgi 15 ta GitHub Actions workflow.
- Tests va Deploy workflow holati.
- Repository fayllarining to‘liq tree ro‘yxati.

Quyidagilarni aniqlagin:

1. Qaysi fayllar amaldagi production arxitekturasiga tegishli?
2. Qaysi fayllar eski yoki ishlatilmayotgan?
3. Qaysi modullar bir-birini takrorlaydi?
4. Qaysi feature branch'larda hali main'ga qo‘shilmagan foydali kod bor?
5. Qaysi branch'lar eskirgan yoki xavfli?
6. Ochiq PR'lar orasida yangi dizayn tizimiga taalluqli o‘zgarishlar bormi?
7. Hozirgi CI workflow nimalarni tekshiradi?
8. Deploy workflow qaysi shartlarda ishga tushadi?

Har bir xulosani aniq fayl, modul, commit yoki workflow dalili bilan asosla.

## 5. 0.2 — BACKEND ARXITEKTURASINI AUDIT QILISH

Quyidagi modullarni topib, haqiqiy vazifasini tekshir:

- `main_bot.py`
- `miniapp_routes.py`
- `miniapp_only_router.py`
- `webhook_app.py`
- `wsgi.py`
- `src/ai/`
- `src/export/`
- `src/templates/`
- `design_system.py`
- `layout_engine.py`
- `universal_layout_engine.py`
- `quality_engine.py`
- `database.py` yoki DB bilan ishlaydigan amaldagi modullar
- queue va worker modullari
- wallet va payment modullari
- admin API va admin chat modullari

Har bir modul uchun quyidagilarni yoz:

- Haqiqiy fayl yo‘li.
- Asosiy funksiyalari va class'lari.
- Qaysi modullar bilan bog‘langan.
- Qaysi joydan chaqiriladi.
- Testlari qayerda.
- Gamma yo‘l xaritasidagi qaysi talabga xizmat qilishi.
- Qanday cheklovlari bor.

Mavjud bo‘lmagan modulni mavjud deb ko‘rsatma.

## 6. 0.3 — DIZAYN TIZIMI AUDITI

Gamma yo‘l xaritasidagi quyidagi talablarni alohida tekshir:

### A. Design Tokens & Themes

- Python theme konfiguratsiyasi bormi?
- CSS theme konfiguratsiyasi bormi?
- Python va CSS bir xil ranglardan foydalanadimi?
- `get_theme(theme_id)` mavjudmi?
- Theme ID'lar yagona standartga egami?
- Hozir nechta real theme mavjud?
- Eski theme'lar qayerda ishlatiladi?
- Theme ma'lumotlari HTML va PPTX eksportga qanday uzatiladi?

Quyidagi tokenlarning mavjudligini tekshir:

- `bg_canvas`
- `bg_card`
- `bg_card_alt`
- `text_primary`
- `text_secondary`
- `accent_primary`
- `accent_soft`
- `border_color`
- `font_heading`
- `font_body`
- `border_radius`

### B. Layout System

Quyidagi layout'larni tekshir:

- `cover`
- `split_image`
- `bento_3`
- `bento_4`
- `timeline_steps`
- `big_stats`
- `comparison`
- `chart_insight`

Har biri uchun:

- Kodda mavjudmi?
- AI contract tomonidan qabul qilinadimi?
- Layout planner tomonidan tanlanadimi?
- HTML renderer tomonidan chiziladimi?
- PPTX renderer tomonidan chiziladimi?
- Mini App preview'da ko‘rinadimi?
- Test bilan himoyalanganmi?

Layout nomlari turli modullarda farq qilsa, ularni jadvalda ko‘rsat. Hozircha nomlarni o‘zgartirma.

### C. Template Catalog

Quyidagilarni tekshir:

- `src/templates/catalog.py`
- template manifest
- template version
- theme metadata
- layout ID
- region metadata
- capacity
- overflow policy
- active/draft/archived lifecycle
- template preview
- template admin API

Yangi Gamma dizayn tizimi mavjud template catalog bilan qanday integratsiyalanishi kerakligini tushuntir.

Yangi theme tizimi mavjud template catalog'ni chetlab o‘tmasligi kerak.

## 7. 0.4 — AI GENERATION PIPELINE AUDITI

Hozirgi AI jarayonini boshidan oxirigacha aniqlagin:

Telegram Mini App → API → order → queue → Gemini provider → JSON parsing → content contract → repair → layout planner → renderer → native PPTX → Telegram delivery.

Quyidagilarni tekshir:

- `src/ai/provider.py`
- Gemini adapter
- `generate_outline`
- content contract
- Pydantic modellari
- bounded repair
- layout archetype
- semantic visual intent
- template compatibility
- character budget
- anti-repetition
- image intent

Gamma yo‘l xaritasidagi ikki bosqichli AI generation mavjud pipeline bilan qanday integratsiyalanishi kerakligini aniqlagin.

Alohida tekshir:

1. Hozir AI faqat outline yaratyaptimi yoki to‘liq slayd kontentini ham?
2. Har bir slayd uchun layout qanday tanlanadi?
3. Layout tanlashda template manifest ishlatiladimi?
4. Content capacity tekshiriladimi?
5. Overflow bo‘lsa nima sodir bo‘ladi?
6. Noto‘g‘ri JSON qaytsa nima sodir bo‘ladi?
7. Gemini ishlamay qolsa qanday fallback bor?
8. Takroriy layout qanday boshqariladi?
9. Haqiqiy rasm qidirish tizimi bormi?
10. Manbalar va references tekshiriladimi?

Hozirgi kodda mavjud bo‘lmagan imkoniyatlarni tayyor deb yozma.

## 8. 0.5 — MINI APP FRONTEND AUDITI

Mini App'ning haqiqiy frontend papkalarini top.

Quyidagilarni tekshir:

- HTML entrypoint.
- CSS fayllar.
- JavaScript fayllar.
- Slide renderer.
- Theme switcher.
- Layout switcher.
- Inline editing.
- Preview navigation.
- Mobile responsive.
- Telegram WebApp SDK.
- API bilan aloqa.
- Error/loading states.
- Saqlash mexanizmi.

Quyidagilar bo‘yicha jadval tuz:

| Funksiya | Mavjudmi? | Fayl | Backend bilan integratsiya | Test |
| -------- | --------- | ---- | -------------------------- | ---- |

Mini App'ning haqiqiy yo‘llari va mavjud UI arxitekturasini aniqlamasdan yangi papka yoki komponent yaratishni rejalashtirma.

## 9. 0.6 — NATIVE PPTX ENGINE AUDITI

Quyidagilarni tekshir:

- `src/export/pptx_native.py`
- `src/export/`
- `python-pptx` ishlatilishi.
- 16:9 o‘lcham.
- Native text boxes.
- Native shapes.
- Native tables.
- Chart render.
- Image embedding.
- Text auto-fit.
- Font handling.
- Theme mapping.
- Layout mapping.
- Overflow handling.
- Memory usage.
- Temporary files.

Har bir layout uchun HTML va PPTX natijalarining bir-biriga mos kelish darajasini aniqlagin.

Alohida ravishda quyidagi kamchiliklarni tekshir:

- HTML gradient va PPTX solid color farqi.
- Image-intent uchun real rasm mavjudligi.
- Diagrammalarning tahrirlanishi.
- PowerPoint ichidagi matn sig‘ishi.
- 10, 15 va 25 slaydli taqdimotlarda ishlash.
- PPTX fayl ochilishida repair talab qilinishi ehtimoli.

PPTX-only mahsulot qarorini saqla. PDF eksportini qayta joriy etishni taklif qilma.

## 10. 0.7 — TEST VA SIFAT AUDITI

GitHub Actions'dagi test workflow'larini o‘rgan.

Mavjud testlarni aniqlagin:

- AI contract tests.
- Provider tests.
- Layout planner tests.
- Template catalog tests.
- HTML renderer tests.
- PPTX export tests.
- Mini App tests.
- Admin tests.
- Wallet/order tests.
- Queue tests.
- Webhook tests.
- Security tests.

Quyidagilarni tekshir:

- `python -m compileall`
- `python -m unittest discover -s tests`
- Mini App JavaScript syntax check.
- CI test coverage.
- Testlar real funksiyani tekshiradimi yoki faqat mock bilan cheklanganmi?
- Gamma dizayn tizimi uchun qaysi testlar yetishmaydi?

Agar testni ishga tushirish imkoniyati bo‘lmasa, buni ochiq yoz.

Test natijasini taxmin qilib yozish taqiqlanadi.

## 11. 0.8 — ALWAYSdata / PRODUCTION AUDITI

Production holatini xavfsiz usulda tekshir.

Production server:
`https://tezkorslayd.alwaysdata.net`

Quyidagilarni aniqlashga harakat qil:

- GitHub'dagi oxirgi deploy SHA.
- Serverdagi amaldagi commit SHA.
- WSGI configuration.
- Application path.
- Callable.
- Python virtual environment.
- Environment variable nomlari mavjudligi (qiymatlarini chiqarmasdan).
- Webhook URL.
- Webhook status.
- `/health`.
- `/miniapp`.
- Disk usage.
- Database backup holati.
- Temporary file cleanup.
- Runtime loglar.

Muhim:

- Serverga hech qanday kod yuborma.
- `git pull` bajarma.
- Restart qilma.
- Webhook'ni qayta o‘rnatma.
- Environment variable'larni o‘zgartirma.
- Production ma'lumotlarini o‘chirma.
- Secret qiymatlarini log yoki hisobotga yozma.

Agar SSH kirishi bloklangan bo‘lsa, buni aniq ko‘rsat. GitHub deploy muvaffaqiyatli bo‘lmaguncha server yangilandi deb yozma.

## 12. 0.9 — ZIDDIYATLAR VA TEXNIK QARORLAR

Uchta asosiy hujjatni o‘zaro solishtir.

Quyidagi mavzular bo‘yicha ziddiyatlarni aniqlagin:

1. PPTX va PDF eksport.
2. Theme soni.
3. Layout soni va nomlari.
4. AI generation arxitekturasi.
5. Image retrieval.
6. Template catalog.
7. Database.
8. User editing.
9. Theme switcher.
10. Layout re-roll.
11. Alwaysdata RAM va disk limiti.
12. Background jobs.
13. Deployment.
14. Admin boshqaruvi.
15. Storage.

Har bir ziddiyat uchun quyidagi formatda yoz:

- Muammo.
- Qaysi hujjat yoki kodda uchraydi.
- Hozirgi real holat.
- Qaysi qaror ustuvor.
- Tavsiya etilgan yechim.
- Keyingi bosqichga ta'siri.

Ayniqsa Gamma yo‘l xaritasidagi PostgreSQL JSONB talabini avtomatik qabul qilma. Hozirgi SQLite arxitekturasini, migratsiya xavfini, Alwaysdata imkoniyatlarini va mavjud ma'lumotlarni hisobga ol. Alohida asoslanmagan holda DB migratsiyasini tavsiya qilma.

## 13. 0.10 — YAKUNIY TEXNIK ARXITEKTURA

Audit natijalariga asoslanib, yangi Gamma dizayn tizimi uchun tavsiya etiladigan arxitekturani ishlab chiq.

Quyidagi qatlamlarni aniq ajrat:

1. Theme System.
2. Layout Registry.
3. AI Architect.
4. Content Contract.
5. Universal Layout Planner.
6. Template Catalog.
7. HTML/CSS Renderer.
8. Mini App Editor.
9. Native PPTX Renderer.
10. Asset/Image Manager.
11. Storage Layer.
12. Quality Validator.
13. Test Layer.

Har bir qatlam uchun:

- Vazifasi.
- Tavsiya etiladigan fayl yo‘li.
- Kiruvchi ma'lumot.
- Chiquvchi ma'lumot.
- Bog‘langan modullar.
- Xavfsizlik talablari.
- Test talablari.

Mavjud modullarni qayta ishlatish ustuvor bo‘lsin. Bir xil vazifani bajaradigan ikkinchi tizim yaratma.

Quyidagi ma'lumotlar oqimini tavsifla:

AI → normalized slide JSON → content validation → layout selection → theme resolution → HTML renderer → Mini App preview → native PPTX renderer → Telegram delivery.

Mini App'da foydalanuvchi dizaynni o‘zgartirsa, o‘sha o‘zgarish eksport qilingan PPTX'da ham aks etishi kerak.

## 14. 0.11 — KEYINGI BOSQICHLAR UCHUN ANIQ REJA

Auditdan keyin quyidagi bosqichlarni amaldagi kodga moslab qayta rejalashtir:

### 1-bosqich: Design Tokens & Themes

- Yagona theme schema.
- Python/CSS token parity.
- Kamida 8 ta professional theme.
- Theme validation.
- Legacy theme compatibility.

### 2-bosqich: AI Architect

- Ikki bosqichli generation.
- Qat'iy JSON schema.
- Layout selection.
- Content budget.
- Anti-repetition.
- Bounded repair.
- Image intent.

### 3-bosqich: Mini App Renderer & Editor

- Modular layout renderer.
- Responsive preview.
- Live Theme Switcher.
- Layout switcher.
- Inline editing.
- Edit state persistence.

### 4-bosqich: Native PPTX Engine

- Theme parity.
- Layout parity.
- Native editable objects.
- Image support.
- Text fit.
- Overflow validation.
- PPTX integrity.

### 5-bosqich: Production Optimization

- RAM va disk optimallashtirish.
- Temporary file cleanup.
- Asset cache.
- Backup.
- Monitoring.
- Regression.
- Test-gated deployment.

Har bir bosqich uchun:

- Vazifalar.
- O‘zgartiriladigan mavjud fayllar.
- Yangi fayllar (faqat zarur bo‘lsa).
- Bog‘liqliklar.
- Xavflar.
- Regression testlar.
- Acceptance criteria.
- GitHub PR strategiyasi.
- Deploy talabi.

Bosqichlar bir-biriga bog‘liq bo‘lsa, dependency diagrammasini ham tayyorla.

## 15. 0.12 — YAKUNIY HISOBOT VA HUJJATLAR

Audit yakunida quyidagi hujjatlarni tayyorla:

### A. `docs/GAMMA_PHASE_0_FULL_AUDIT.md`

Unda quyidagilar bo‘lsin:

1. Audit sanasi.
2. Repository HEAD SHA.
3. GitHub branch va PR holati.
4. Amaldagi arxitektura.
5. Mavjud modullar.
6. Theme audit.
7. Layout audit.
8. AI pipeline audit.
9. Mini App audit.
10. PPTX audit.
11. Test audit.
12. Production audit.
13. Hujjatlar o‘rtasidagi ziddiyatlar.
14. Aniqlangan kamchiliklar.
15. Tavsiya etilgan arxitektura.
16. Keyingi bosqichlar rejasi.
17. Ochiq xavflar.
18. Audit acceptance checklist.

### B. `docs/GAMMA_IMPLEMENTATION_ROADMAP.md`

Yangi Gamma dizayn tizimini amaldagi kod bazasiga moslashtirilgan, ketma-ket bajariladigan texnik reja sifatida yoz.

### C. `tez_slayd_bot_gamma_darajasidagi_dizayn_tizimi_yo_l_xaritasi.md`

Asl hujjatni o‘chirib yuborma. Uning mazmunini saqlagan holda, aniqlangan ziddiyatlar va amaldagi qarorlarni hisobga olgan yangilangan versiyasini tayyorla.

Agar asl hujjatdagi biror talab bekor qilinsa, uni sababi bilan qayd et. Tarixiy ma'lumotlarni yashirincha o‘chirib yuborma.

### D. `YAKUNIY_TEXNIK_TOPSHIRIQ.md`

Faqat zarur bo‘lsa, yangi audit natijalariga mos keladigan kichik hujjat yangilanishlarini kirit. Amaldagi qarorlarni o‘zgartirma va tarixiy audit natijalarini asossiz almashtirma.

## 16. GIT VA O‘ZGARISHLARNI SAQLASH

0-bosqichda dastur kodiga tegma.

Faqat audit hujjatlari uchun o‘zgarish kiritish mumkin.

Tavsiya etilgan branch:

`docs/gamma-phase-0-architecture-audit`

Agar branch yaratish imkoniyati bo‘lsa:

1. `main`ning joriy HEAD SHA'sini qayd et.
2. Alohida branch yarat.
3. Faqat audit hujjatlarini qo‘sh.
4. Diff'ni tekshir.
5. Secret yoki keraksiz fayllar qo‘shilmaganini tekshir.
6. Hujjatlarni commit qil.
7. Pull Request och.
8. PR'ga audit xulosasini yoz.

`main`ga to‘g‘ridan-to‘g‘ri push qilma.

Kod o‘zgarishlari, dependency o‘zgarishlari yoki production deploy qilma.

## 17. 0-BOSQICH QABUL MEZONLARI

0-bosqich faqat quyidagi shartlar bajarilganda yakunlangan hisoblanadi:

- [ ] GitHub `main` HEAD SHA qayd etilgan.
- [ ] Repository tree tekshirilgan.
- [ ] Ochiq PR va branch'lar tekshirilgan.
- [ ] Backend arxitekturasi hujjatlashtirilgan.
- [ ] AI pipeline hujjatlashtirilgan.
- [ ] Theme va layout holati aniqlangan.
- [ ] Mini App arxitekturasi tekshirilgan.
- [ ] PPTX eksport mexanizmi tekshirilgan.
- [ ] Test va CI holati tekshirilgan.
- [ ] Production holati dalillar bilan tekshirilgan yoki bloklangan deb belgilangan.
- [ ] Hujjatlardagi barcha muhim ziddiyatlar aniqlangan.
- [ ] Yangi Gamma arxitekturasi mavjud kodga moslashtirilgan.
- [ ] Keyingi bosqichlar uchun aniq fayl darajasidagi reja tayyorlangan.
- [ ] Audit hisobotlari GitHub'da saqlangan.
- [ ] Dastur kodi o‘zgartirilmagan.
- [ ] Production deploy qilinmagan.

Agar production serverga kirish imkoni bo‘lmasa, faqat repository/source audit qismi bajarilgan deb hisobot ber. Butun 0-bosqichni 100% yakunlandi deb belgilama.

## 18. YAKUNIY HISOBOT FORMATI

Ish tugagach quyidagi tartibda hisobot ber:

### 1. Audit holati

- Bajarilgan ishlar.
- Bajarilmagan ishlar.
- Bloklangan ishlar.

### 2. GitHub holati

- HEAD SHA.
- Branch.
- PR raqami.
- O‘zgartirilgan hujjatlar.

### 3. Asosiy topilmalar

- Eng muhim 10 ta texnik muammo.
- Eng muhim 10 ta taklif.

### 4. Arxitektura qarorlari

- Qaysi eski talablar saqlanadi.
- Qaysi talablar o‘zgartiriladi.
- Qaysi talablar rad etiladi.
- Nima uchun.

### 5. Keyingi bosqich

- 1-bosqichning aniq vazifalari.
- O‘zgartiriladigan fayllar.
- Testlar.
- Qabul mezonlari.

### 6. Deploy holati

- Production'ga hech narsa chiqarilmaganini aniq qayd et.
- Serverga deploy uchun qolgan shartlarni yoz.

---

# ENG MUHIM YAKUNIY KO‘RSATMA

Bu vazifada sening maqsading shunchaki hujjat yozish emas.

Sen Tez Slayd'ning mavjud arxitekturasini to‘liq tushunib, Gamma darajasidagi yangi dizayn tizimini loyihaga xavfsiz qo‘shish uchun aniq texnik yo‘l tayyorlashing kerak.

Mavjud ishlayotgan tizimni buzma. Eski kodni ko‘r-ko‘rona almashtirma. Hujjatlardagi ziddiyatlarni yashirma. Production'ni xavfga qo‘yma.

**0-bosqich tugagach, darhol 1-bosqichga o‘tma. Avval to‘liq audit hisobotini taqdim et va keyingi bosqich uchun tasdiq kut.**
