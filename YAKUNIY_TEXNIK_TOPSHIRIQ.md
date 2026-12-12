# TEZ SLAYD — YAKUNIY TEXNIK TOPSHIRIQ VA TO‘LIQ TAKOMILLASHTIRISH REJASI

> **Hujjat turi:** loyiha arxitekturasi, texnik audit, ishlab chiqish topshirig‘i va release mezonlari  
> **Audit sanasi:** 2026-12-05  
> **Repo:** `Ergashev-sh/Tez-slayd`  
> **GitHub qayta tekshiruvi:** `main` — `2f287fd8370ff3fb273e34e34981c7469c7d6675` (2026-12-05)  
> **AI arxitekturasining joriy holati:** AI/template arxitekturasi va native editable PPTX export `main`da. Loyiha 2-bosqichi — wallet/receipt/ledger, order lifecycle, queue fencing, refund, private histories, concurrency checks va admin reconciliation — PR #72, #73, #74 orqali `main`ga birlashtirildi. PR #71 webhook va local rejim uchun yagona dispatcher + SQLite FSM’ni birlashtirdi. Eski Gamma branch’lari joriy source of truth emas.  
> **Hujjat joylashuvi:** `YAKUNIY_TEXNIK_TOPSHIRIQ.md`  
> **Oxirgi kod yangilanishi:** 2026-12-10 (AI slide quality/budget va native PPTX render fixes; 2026-12-05 dagi dispatcher/SQLite FSM, wallet/receipt integrity, order lifecycle va admin reconciliation yangilanishlaridan keyin)
>
> **Audit snapshot (2026-12-12):** GitHub `main` HEAD `59b476362c43e67d1fddf991beb39cbbd48e84d2` bo‘yicha Gamma dizayn arxitekturasi source audit yangilandi. Bu hujjatdagi 2026-12-05 tarixiy xulosalar o‘zgartirilgani yo‘q. Batafsil audit va `main`ga mos Gamma reja: `docs/GAMMA_PHASE_0_FULL_AUDIT.md` va `docs/GAMMA_IMPLEMENTATION_ROADMAP.md`. Production server SHA/backup/live smoke DNS/SSH cheklovi sabab tasdiqlanmagan; production yangilandi deb hisoblamang.



> **AMALDAGI QARORLAR — ESKI MATNLARDAN USTUN (2026-12-05):** Ushbu hujjatning keyingi tarixiy bo‘limlarida eski talablar saqlanib qolgan bo‘lishi mumkin. Amaldagi kod va release uchun faqat quyidagi qarorlar ustuvor: (1) bot ichida taqdimot yaratish buyrug‘i yo‘q — yaratish faqat Telegram Mini App’da; (2) natija 10–25 slaydli, 16:9, tahrirlanadigan native PPTX — PDF yo‘q; (3) to‘lov modeli manual UZS wallet/top-up va admin tasdig‘i, Stars yoki har bir order uchun karta checkout emas; (4) main — yagona canonical source; (5) production deploy faqat backup, staging test, WSGI import va live smoke-test muvaffaqiyatli bo‘lganda tasdiqlanadi. Ushbu bandlar eski 1.2, 1.5 va boshqa tarixiy bo‘limlardagi zid matnlarni bekor qiladi.

---

## 0. Ushbu hujjatning vazifasi

**Audit yangiligi (2026-12-05):** `main` SHA `2f287fd8370ff3fb273e34e34981c7469c7d6675`. 0-bosqich repository audit PR #70 squash merge qilindi; PR CI run #47537663803 muvaffaqiyatli. 1-bosqich runtime PR #71 squash merge qilindi; PR CI run #47538437934 muvaffaqiyatli (180/180 test). 2-bosqich 2A wallet/receipt/ledger integrity PR #72 squash merge qilindi; CI #47539077096 muvaffaqiyatli. 2B order lifecycle/queue recovery PR #73 squash merge qilindi; CI #47540551992 muvaffaqiyatli (195/195 test). 2C concurrency va admin reconciliation PR #74 squash merge qilindi; CI #47540873098 muvaffaqiyatli (199/199 test). PR #53 Mini App-only arxitekturani, PR #55 template catalog lifecycle'ni, PR #56 AI content contract'ni, PR #58 bounded repair'ni, PR #59 Gemini provider adapter'ni, PR #61 layout ID/region metadata'ni, PR #64 native editable PPTX export'ni, PR #65 Playwright/pypdf/Chromium removal'ni va PR #67 PowerPoint text auto-fit'ni birlashtirdi. Oldingi main CI 179/179 testdan o'tgan; 1-bosqich PR CI 180/180 testdan o'tdi. PR #66 va #68 texnik hujjatlarni yangiladi. Alwaysdata SSH login `This account is currently not available` xatosi sabab production deploy hali tasdiqlanmagan; serverdagi kod `main`ga teng deb hisoblanmaydi.

Ushbu hujjat Tez Slayd loyihasini noldan qayta yozish uchun emas. Maqsad — GitHub’dagi mavjud kod, alohida feature branch’lar, dizayn prototiplari, bot oqimlari, ma’lumotlar bazasi, to‘lov va deploy mexanizmlarini tekshirib, ularni yagona, izchil va production’ga tayyor mahsulotga aylantirish.

Ushbu hujjatni bajaradigan dasturchi yoki AI agent quyidagi qoidalarga qat’iy amal qilishi kerak:

1. Avval mavjud kodni to‘liq tushunadi, keyin o‘zgartiradi. Ishlayotgan qismlarni sababsiz o‘chirib, qayta yozmaydi.
2. Har bir bosqichni alohida branch/commit bilan bajaradi. Testdan o‘tmagan bosqich keyingisiga o‘tmaydi.
3. `main` branch’ni production manbasi deb hisoblaydi. Alohida Gamma branch’larini to‘g‘ridan-to‘g‘ri `main` ustiga merge qilmaydi.
4. Eski foydalanuvchi, buyurtma, balans, to‘lov, shablon va arxiv ma’lumotlarini yo‘qotmaydi.
5. Foydalanuvchiga ko‘rinadigan har bir tugma haqiqiy backend amalini bajarishi kerak. Ishlamaydigan yoki faqat bezak uchun turgan tugma qolmasin.
6. Har bir muhim xususiyat uchun avtomatik test va kerak bo‘lsa vizual tekshiruv bo‘lsin.
7. Ishlab chiqish davomida production botni ikki nusxada ishga tushirib yubormaslik kerak.
8. Yakuniy natija faqat kod yozilgani bilan “tayyor” hisoblanmaydi. Test, render, to‘lov, Telegram yetkazib berish, backup va real smoke-testlardan o‘tishi shart.

**Joriy mahsulot oqimi:** foydalanuvchi Telegram Mini App’da mavzu, 10–25 slayd va dizaynni tanlaydi. Gemini provider AI kontentni shared contract bo‘yicha yaratadi; layout planner va template manifest mosligini tekshiradi; HTML renderer semantik modelni tekshiradi; native PowerPoint renderer matn, shakl, jadval va diagrammalarni tahrirlash mumkin bo‘lgan 16:9 `.pptx` ichiga joylaydi. Telegram chatga **faqat PPTX** yuboriladi. PDF mahsulot deliverable’i emas va generatsiya qilinmaydi.

---

### 0.1. Ish boshlashdan oldingi majburiy qayta audit

Har qanday kod o‘zgarishi yoki merge’dan oldin ayni vaqtdagi GitHub va production holati qayta olinadi. Hujjatdagi SHA’lar audit snapshot’i, doimiy haqiqat emas:

1. GitHub `main` HEAD SHA va default branch.
2. Ochiq PR’lar: base/head branch, head SHA, draft/ready, mergeability, CI, review va o‘zgargan fayllar.
3. Feature branch’larning `main` bilan commit farqi, dependency, migration va router/API mosligi.
4. Alwaysdata deploy SHA, WSGI site type/path/callable, virtualenv, env variable mavjudligi (qiymatlarini chiqarmasdan), worker/process, `/health`, Telegram webhook info, oxirgi xatolar, disk va DB backup.
5. Production va GitHub farq qilsa, drift aniqlanadi; ko‘r-ko‘rona `git pull`, branch almashtirish yoki deploy taqiqlanadi.
6. Natija timestamp, SHA, PR raqamlari, server dalili va qarorlar bilan audit hisobotida qayd etiladi.

**2026-12-03 qayta audit natijasi:** GitHub `main` SHA `4789c2a1e38af9b8ecfa730d44c0c203077ac21b`. Root darajada `main_bot.py`, `miniapp_routes.py`, `miniapp_only_router.py`, `webhook_app.py`, `wsgi.py`, `quality_engine.py`, `src/`, `New dizayn/` va `tests/` mavjud. `wsgi.py` Flask ilovasini `application` sifatida eksport qiladi va Mini App route’larini ro‘yxatdan o‘tkazadi. `webhook_app.py` SQLite queue, webhook secret, runtime thread va Mini App-only router’ni ulaydi. Deploy run #509 (`47003786305`) va PR #30 dan keyingi main CI/deploy run’lari (`47052464092`, `47052465267`) muvaffaqiyatli. Mini App generatori uchun to‘liq template argumentlarini uzatish xatosi tuzatildi. Live `/health`, Telegram webhook holati, WSGI panel path/callable, server backup va real Telegram order testiga hali dalil olinmagan.

### 0.2. Joriy kod va yakuniy talablar orasidagi aniqlangan farqlar

Quyidagi holatlar `main` branch kodini ko‘rib chiqish orqali aniqlandi. Bularni “tayyor” deb hisoblash mumkin emas; tegishli bosqichlarda yopilishi shart.

| Yo‘nalish | Hozirgi `main` holati | Yakuniy talab |
|---|---|---|
| Generator | GeminiProvider + validated content contract + bounded repair | Provider-neutral, contract-validated AI output |
| Eksport | Native editable PPTX; text/shapes/tables/chart bars native PowerPoint objects | 16:9 editable PPTX only; no PDF generation or delivery |
| AI research | Hozirgi order oqimida manba qidirish va claim-level citation pipeline ko‘rinmaydi | Tekshiriladigan manbalar, fakt va reference QA |
| Admin panel | `/api/admin/me` `admin_enabled=false` qaytaradi; to‘liq admin boshqaruvi yoqilmagan | Role-based, ishlaydigan admin panel |
| Buyurtma worker | Generation `asyncio.run_coroutine_threadsafe` bilan WSGI runtime loop’iga bevosita schedule qilinadi | Durable job queue, lease, retry/backoff va restart recovery |
| Webhook queue | SQLite update queue mavjud; processing yozuvlari restart’da pending’ga qaytadi, 10 urinishdan keyin failed bo‘ladi | Persisted retry schedule, dead-letter, monitoring va concurrency test |
| FSM | Aiogram `MemoryStorage` ishlatiladi | Persistent FSM yoki restart-safe flow |
| Webhook secret | Hozir `BOT_TOKEN` dan deterministik SHA-256 orqali hosil qilinadi | Mustaqil `WEBHOOK_SECRET` va rotatsiya |
| Runtime startup | `@app.before_request` barcha route’lardan oldin runtime’ni ishga tushiradi | Webhook auth tekshiruvidan keyin runtime; statik so‘rovlar runtime’ni uyg‘otmasin |
| Billing | Balans to‘g‘ridan-to‘g‘ri yangilanadi; alohida to‘liq ledger ko‘rinmaydi | Idempotent wallet ledger va audit trail |
| Testlar | Yangi PR CI compile va unittest bajaradi; hozirgi testlar faqat boshlang‘ich regression qamrovini beradi | DB, auth, billing, queue, export, visual va E2E matritsasi |

**Mini App generatoridagi aniqlangan xato:** `_generate_and_deliver` funksiyasiga chaqiruvda template argumentlari to‘liq uzatilmagan edi. PR #30 bu xatoni tuzatdi, helper va regression test qo‘shdi. PR testlari muvaffaqiyatli, merge commit `4789c2a1e38af9b8ecfa730d44c0c203077ac21b`; main CI va Alwaysdata deploy run #47052464092 / #47052465267 ikkalasi ham `success`. Bu faqat argument xatosi tuzatilganini isbotlaydi; real Telegram order, PPTX sifati yoki PDF eksport mavjudligini isbotlamaydi.

**Production dalil chegarasi:** deploy workflow serverda dependency, compile, WSGI import va unittest’larni bajargan. Mustaqil live `/health`, Telegram `getWebhookInfo`, haqiqiy Mini App session/order, admin top-up approval va backup restore sinovlari hali qayd etilmagan.

---

### 0.3. 2026-12-03: amalga oshirilgan ishlar va joriy holat

| PR / commit | Amalga oshirilgan ish | Tekshiruv |
|---|---|---|
| #30 / `4789c2a` | Mini App generation task’iga template argumentlarini to‘liq uzatish; regression test va CI workflow | PR test, main CI va deploy muvaffaqiyatli |
| #31 / `2ca440c` | Universal layout planner, slide structure, design system, content validation va geometry analyzer | 53 ta test muvaffaqiyatli; deploy muvaffaqiyatli |
| #32 / `02685f0` | New dizayn’ning 6 theme ID’siga mos HTML/CSS renderer va alohida 16:9 stylesheet | 63 ta test muvaffaqiyatli; main deploy natijasi audit vaqtida kutilmoqda |

**Muhim cheklov:** PR #31 va #32 dagi yangi modullar hozircha Mini App order pipeline’iga ulanmagan. Ular generatorning amaldagi `main_bot.build_presentation()` oqimini almashtirmaydi. Hozirgi order oqimi hanuz native PPTX yaratadi; PDF eksport yoqilmagan. HTML renderer uchun haqiqiy brauzer screenshot/vizual QA, PPTX/PDF eksport adapterlari va real Telegram end-to-end test keyingi ishlar hisoblanadi.

---

## 1. Mahsulotning qat’iy talablari

### 1.1. Mahsulot mohiyati

Tez Slayd — talabalar va taqdimot tayyorlovchilar uchun Telegram bot + Telegram Mini App ko‘rinishidagi AI taqdimot platformasi. U oddiy matnni slaydlarga bo‘lib beruvchi generator emas. U mavzuni tushunishi, mantiqiy kontent tuzishi, har bir slayd uchun eng mos kompozitsiyani tanlashi va professional vizual natija chiqarishi kerak.

### 1.2. Dizayn va render bo‘yicha qat’iy qaror

**Production’da asosiy dizayn formati — HTML/CSS.**

- HTML/CSS template package — yagona asosiy dizayn manbasi.
- PPTX/POTX fayllari production’da to‘g‘ridan-to‘g‘ri slayd shabloni sifatida ishlatilmaydi. Ular faqat import manbasi bo‘lishi mumkin: dizayni tahlil qilinadi, kerakli kompozitsiyalar HTML/CSS layout’lariga ko‘chiriladi va alohida QA’dan o‘tkaziladi.
- Tashqi saytlardan olingan dizaynlar faqat litsenziyasi foydalanish va tijoratda qo‘llashga ruxsat bergan bo‘lsa qo‘shiladi. Har bir template uchun source/license qaydi saqlanadi.
- Birinchi tijoriy release’dagi majburiy fayllar: **PPTX va PDF ikkalasi ham**; bittasi yetishmasa order muvaffaqiyatli emas.
- Ikkala format ham bitta canonical HTML/CSS render manbasidan olinadi: `export/pptx.py` 16:9 image-based PPTX, `export/pdf.py` Chromium print-to-PDF orqali 16:9 PDF yaratadi. PDF PPTX’dan qayta konvertatsiya qilinmaydi.
- PPTX image-based bo‘lishi mumkin; PDF HTML/CSS’dan olinadi. Har ikkala faylda sahifa/slayd soni, 16:9 geometriya, font/rasm va vizual parity tekshiriladi.
- Editable PPTX keyingi bosqich bo‘lishi mumkin, ammo PPTX + PDF dual eksporti birinchi tijoriy release talabidir.

### 1.3. Template va layout farqi

Bu loyiha uchun eng muhim arxitektura qoidasi:

- **Template/theme** — butun taqdimotning vizual tili: ranglar, shriftlar, fon, spacing, radius, dekor, animatsiyasiz statik vizual qoidalar.
- **Layout** — bitta slaydning kompozitsiyasi: sarlavha + ikki ustun, timeline, diagramma, rasmli izoh, katta raqam, taqqoslash, jadval va hokazo.
- **Content** — AI yaratgan real sarlavha, matn, faktlar, rasm tavsifi, jadval qatorlari, chart ma’lumotlari.
- **Slide plan** — har bir slayd uchun content + tanlangan layout + render parametrlarini birlashtiradigan yakuniy reja.

Template ichida ko‘plab layoutlar bo‘ladi. AI har bir slaydga layoutni mustaqil tanlaydi. Bitta layoutni bir necha marta ishlatish mumkin, agar u mavzu va kontentga mos bo‘lsa. Lekin aynan bir xil ko‘rinishni ketma-ket takrorlash cheklanadi.

Masalan, 10 slayd uchun layout ketma-ketligi quyidagicha bo‘lishi mumkin: `cover, agenda, split-text, image-story, comparison, timeline, statistic, split-text-variant, conclusion, references`. Bu faqat misol; tanlov mazmunga bog‘liq.

### 1.4. Slaydlar soni

- Barcha butun qiymatlar qo‘llab-quvvatlanadi: **10, 11, 12, ... 24, 25**.
- Faqat 10/15/20 kabi oldindan belgilangan variantlar bilan cheklanmasin.
- Backend ham, Mini App ham 10–25 oralig‘ini tekshiradi.
- So‘ralgan va yakuniy slaydlar soni aynan teng bo‘lishi shart.
- Slaydlar sonini to‘ldirish uchun mazmunsiz yoki takroriy slayd qo‘shish taqiqlanadi.

### 1.5. Foydalanuvchi oqimi

1. Foydalanuvchi Telegram botni ochadi va faqat **Tez Slayd Mini App**’ni ishga tushiradi. Bot taqdimot yaratish interfeysi emas.
2. Mini App’ning birinchi ekranida faqat **mavzu** kiritiladi.
3. Keyin **10–25 oralig‘idagi slayd soni** tanlanadi.
4. Shundan so‘ng HTML/CSS dizayn katalogi ochiladi va foydalanuvchi preview orqali **dizaynni tanlaydi**.
5. Muallif/guruh ma’lumotlari ixtiyoriy kiritiladi yoki o‘tkazib yuboriladi.
6. Narx va PPTX + PDF natijalari ko‘rsatiladi.
7. Balans yetarli bo‘lsa order va debit bir transaction’da bajariladi; aks holda Balans bo‘limiga yo‘naltiriladi.
8. Holat: mazmun/research → layout → HTML/CSS render → PPTX + PDF eksport → ikkala fayl QA → arxiv/yetkazish.
9. Ikkala tayyor fayl Telegram orqali yuboriladi va arxivga biriktiriladi.
10. Retry tayyor artifact’larni qayta ishlatadi; duplicate debit bo‘lmaydi.

---

## 2. GitHub auditi: hozirgi holat

### 2.1. Tekshirilgan repository

Repository xususiy va ulanish orqali o‘qildi. Default branch — `main`. 2026-12-03 qayta tekshiruvda `main` SHA `39c4b97ef66abd1e0ce5cae5d382b7333b31563d` ekanligi tasdiqlandi. Gamma va webhook PR’lari ochiq/draft; ular `main` tarkibiga kirmaydi. Kod topilmalari 0-bosqichda qayta tekshirilishi shart.

### 2.2. Aniqlangan asosiy muammolar

| Daraja | Aniqlangan holat | Nima uchun muammo | Talab qilinadigan yechim |
|---|---|---|---|
| CRITICAL | `main` va Gamma feature branch’lari birlashtirilmagan | Production’da ishlayotgan kod bilan yangi AI/layout arxitekturasi turli joyda | Bitta integratsiya branch yaratish, funksiyalarni tekshirib ko‘chirish |
| CRITICAL | `main_bot.py` va `src/main.py` alohida bot entrypoint’lari | Turli oqimlar, turli konfiguratsiya va polling jarayonlari bir-biriga zid kelishi mumkin | Bitta canonical bot runtime va bitta deployment entrypoint |
| CRITICAL | `main` dagi generator oddiy bullet-list PPTX yaratadi | HTML/CSS layout engine va PPTX + PDF dual eksport production oqimiga ulanmagan | HTML/CSS-first generation va dual export pipeline |
| CRITICAL | Gamma layout planner’da source layout’larni global unique assignment qilish qoidasi bor | Bitta mos layoutni qayta ishlatish talabiga zid; layoutlar faqat bir martadan tanlanishi mumkin | Layout catalog’dan controlled reuse + variant rotation |
| HIGH | `slide_templates/README.md` HTML/CSS prototip production generatorga ulanmaganini aytadi | Dizayn prototipi real buyurtma yaratish oqimida ishlamaydi | Template manifest, renderer adapter, end-to-end integratsiya |
| HIGH | `New dizayn` va `Hozirgi dizayn` Git tree SHA bir xil; README/blob va asset’lar ham bir xil | Yangi dizayn papkasi alohida yangi versiya emas, nusxa | Qaysi biri haqiqiy source-of-truth ekanini belgilash; nusxani ko‘paytirmaslik |
| HIGH | `main` README’da 8–20 slayd, boshqa branch’da 10–25 slayd va turli narx/to‘lov qoidalari bor | Hujjat va kod bir-biriga mos emas | Yagona mahsulot qoidalari va konfiguratsiya |
| HIGH | `main` dagi Gemini model ID hardcode qilingan | Model eskirishi, quota va servis xatosida generation to‘xtashi mumkin | Config orqali model tanlash, retry/fallback/quota guard |
| HIGH | `main` dagi modular DB faqat users jadvalini yaratadi | Buyurtma, balans, ledger, to‘lov, subscription, template va archive uchun to‘liq source-of-truth emas | Migratsiyalar bilan yagona DB schema |
| HIGH | Main README PDF natijasini va HTML/CSS-first oqimini tasdiqlamaydi | Mahsulot talabi bilan hujjat farq qiladi | README va admin help’ni yakuniy arxitekturaga mos yangilash |
| HIGH | Deploy workflow `main` branch’ga push’da ishlaydi, lekin webhook/polling runtime tanlovi bir xil emas | Ikki xil bot ishga tushishi, webhook 502/503 yoki polling conflict xavfi | Bitta runtime, health check va release rollback |
| MEDIUM | Main’dagi test katalogi juda kichik; Gamma branch’larda keng testlar bor | Production main’dagi haqiqiy regressiyalarni CI to‘liq ushlamaydi | Gamma testlarini tekshirib integratsiya qilish, coverage va smoke-test |
| MEDIUM | HTML/CSS preview va final render o‘rtasidagi bir xil ko‘rinish kafolati yo‘q | Preview’da chiroyli, PPTX’da buzilgan natija chiqishi mumkin | Preview va export bir xil renderer/asset pipeline’dan foydalansin |

### 2.3. Main branch’dagi aniq texnik holat

Auditda quyidagi fayllar ko‘rildi:

- `main_bot.py` — taxminan 40 KB hajmdagi monolit bot va alohida payment flow.
- `src/main.py` — aiogram Dispatcher’ni `MemoryStorage` bilan polling orqali ishga tushiradi.
- `src/bot/handlers/presentation.py` — mavzu va slayd sonini oladi, Gemini outline yaratadi va PPTX yuboradi.
- `src/generator/gemini.py` — `gemini-2.0-flash` modelini kod ichida belgilaydi; JSON parse qiladi, lekin yangi universal layout pipeline emas.
- `src/generator/builder.py` — asosan bitta qoramtir fonli, sarlavha va bullet’lardan iborat PowerPoint kompozitsiyalarini quradi.
- `src/database/db.py` — users jadvali va user count funksiyasi.
- `requirements.txt` — aiogram, Flask, google-genai, python-pptx, Pillow va dotenv; HTML/CSS render va PDF eksport uchun kerakli Chromium/Playwright yoki ekvivalent production dependency ko‘rinmaydi.
- `.github/workflows/deploy.yml` — Alwaysdata’ga SSH orqali deploy, Python compile va unittest bajaradi; deploy runtime’ning yagona entrypoint ekanini o‘zi kafolatlamaydi.

**Xulosa:** `main` branch’dagi kodni hozirgi Gamma darajasidagi mahsulot deb bo‘lmaydi. U eski/oddiy generator asosidir. Gamma arxitekturasi alohida feature branch’larda rivojlangan.

### 2.4. Gamma feature branch’lari bo‘yicha topilmalar

GitHub’da quyidagi ishchi branch’lar topildi:

- `feature/ai-content-engine-10-25`
- `feature/gamma-universal-layout-engine`
- `feature/gamma-visual-engine`
- `feature/gamma-quality-control`
- `feature/gamma-online-slide-editor`
- qo‘shimcha ravishda balance, checkout, visual update va Mini App branch’lari.

Hujjatlar ketma-ketligiga ko‘ra:

1. **Phase 1 — AI Content Engine:** 10–25 slayd uchun strukturali kontent, JSON validatsiya va Gemini retry.
2. **Phase 2 — Universal Layout Engine:** kontent semantikasini layout arxetipiga moslash, geometriya va target region tekshiruvi.
3. **Phase 3 — Visual Engine:** cheklangan rasm yaratish/olish, image cache, rasmni tekshirish va layoutdagi ruxsat etilgan joyga qo‘yish.
4. **Phase 4 — Quality Control:** yakuniy PPTX tekshiruvi, xavfsiz text-fit, render regression. Phase 4 hujjatida ish hali davom etayotgani yozilgan.
5. **Phase 5 — Online Slide Editor:** PPTX’ni ko‘rish/tahrirlash uchun boshlang‘ich editor. Hujjatda thumbnail’lar, undo/redo, conflict handling va real Telegram E2E testlari hali yo‘qligi ko‘rsatilgan.

Phase 2/3/4/5 hujjatlarining o‘zida bu ishlar feature branch’da ekanligi, production’ga merge/deploy qilinmagani qayd etilgan. Phase 3 hujjati 299 ta test o‘tganini bildiradi, lekin bu hujjatdagi qayd; release vaqtida aynan integratsiya commit’ida CI qayta ishga tushirilishi shart.

### 2.5. Branch integratsiyasi bo‘yicha xavf

`main` va Phase 5 branch taqqoslanganda GitHub compare natijasi `diverged` ko‘rsatdi: Phase 5 branch `main` dan 795 commit oldinda va 16 commit ortda deb qaytdi. Bu branch tarixlari to‘g‘ridan-to‘g‘ri merge qilish uchun xavfsiz emasligini anglatadi.

**Majburiy qoida:**
- Phase 5 branch’ni `main` ustiga to‘liq merge qilish taqiqlanadi.
- Har bir kerakli feature alohida ko‘rib chiqiladi.
- Avval backup va integration branch yaratiladi.
- DB migration, bot entrypoint, Mini App route, payment va deployment kodlari alohida moslashtiriladi.
- Conflict’larni ko‘r-ko‘rona “ours/theirs” bilan yechish taqiqlanadi.
- Barcha integratsiya testlari o‘tmaguncha `main` o‘zgartirilmaydi.

### 2.6. Dizayn prototipi bo‘yicha muhim xulosa

`slide_templates/README.md` ichida 15 ta HTML/CSS tema prototipi borligi, lekin u PPTX generatoriga ulanmagani ochiq yozilgan. Demak, bu dizaynlarni production template deb hisoblash mumkin emas.

`New dizayn` va `Hozirgi dizayn` papkalari ayni Git tree SHA’ga ega. Ularni ikki xil mustaqil dizayn deb qabul qilmaslik kerak. Mavjud asset’lar o‘chirib yuborilmasin; ular audit qilinib, bitta canonical design source sifatida saqlansin.

---

## 3. Maqsadli arxitektura

### 3.1. Umumiy pipeline

```text
Telegram Bot / Mini App
        |
        v
Auth + User + Order API
        |
        v
Order Validation + Price Quote
        |
        v
Wallet / Payment Transaction
        |
        v
Durable Job Queue
        |
        v
Topic Analyzer
        |
        v
Research / Fact Validation
        |
        v
Content Planner + Slide Content JSON
        |
        v
Semantic Layout Planner
        |
        v
Template Layout Catalog (HTML/CSS)
        |
        v
HTML/CSS Slide Renderer (Chromium)
        |
       +----------+-----------+
       |                      |
       v                      v
  PPTX Export             PDF Export
       |                      |
       +----------+-----------+
                  v
          Quality Control Gate
                   |
                   v
       Archive + Delivery Retry
                   |
                   v
      Telegram: PPTX + PDF
```

### 3.2. Tavsiya etiladigan modul chegaralari

Mavjud fayllar va Gamma branch’lardagi modullarni birdan ko‘chirib tashlamasdan, quyidagi aniq mas’uliyatlarga ajratish kerak:

| Modul | Mas’uliyati |
|---|---|
| `bot/` | Telegram command, keyboard, callback, user-facing notification |
| `web/` | Flask/WSGI webhook, Mini App API, admin API, health endpoint |
| `auth/` | Telegram initData tekshiruvi, signed session, role checks |
| `orders/` | Buyurtma yaratish, status transition, cancel/retry |
| `billing/` | Narx hisoblash, wallet, ledger, manual payment review, refund |
| `database/` | SQLite schema, migrations, transaction helpers, repositories |
| `ai/topic_analyzer.py` | Mavzu turi, maqsad, til, auditoriya va kontent talabini aniqlash |
| `ai/research.py` | Yagona research moduli: source discovery, manba verification, claim-to-source mapping va bibliography; citation uydirilmaydi |
| `ai/content_planner.py` | Slaydlar ketma-ketligi va mazmun JSON’ini yaratish |
| `layout/catalog.py` | HTML/CSS template va layout manifestlarini yuklash/validatsiya |
| `layout/planner.py` | Har slayd uchun layout tanlash, repeat va variant nazorati |
| `render/html_renderer.py` | Yagona 16:9 HTML/CSS slayd manbasi; preview va export bir xil DOM/CSS/assets’dan foydalanadi |
| `export/pptx.py` | Canonical render’dan 16:9 image-based PPTX yig‘ish |
| `export/pdf.py` | Xuddi shu HTML/CSS slaydlarni Chromium print-to-PDF orqali 16:9 PDF’ga chiqarish |
| `export/` | Faqat format adapterlari, artifact metadata va eksport natijasi; research/layout/render logikasi bu modulga kirmaydi |
| `quality/` | Content, geometry, image, font, overflow, slide count va file integrity QA |
| `design/` | Matn zichligi, vizual balans, rasm joylashuvi, typography va safe reflow tahlili |
| `preview/` | Slide thumbnail, per-slide preview, regenerate va version history |
| `analytics/` | Per-order cost/revenue/margin, template popularity va failure metrics |
| `storage/archive.py` | Original/final fayllar, Telegram file_id va version history |
| `jobs/worker.py` | Navbat, concurrency, retry, timeout va crash recovery |
| `admin/` | User/order/payment/template/system boshqaruvi va audit log |

Yakuniy papka nomlari hozirgi kodga moslashtirilishi mumkin. Muhimi — har bir modulning yagona vazifasi va import yo‘nalishi bo‘lsin. Circular import va bitta faylga hamma biznes logikasini yig‘ish taqiqlanadi.

### 3.3. HTML/CSS template package formati

Har bir dizayn alohida package bo‘lsin. Masalan:

```text
templates/
  arctic-academic/
    manifest.json
    theme.css
    assets/
      logo.svg
      background.webp
      icons/
    layouts/
      cover.html
      agenda.html
      section-intro.html
      split-text.html
      image-story.html
      comparison.html
      timeline.html
      process.html
      statistic.html
      chart.html
      table.html
      quote.html
      conclusion.html
      references.html
      thanks.html
    preview/
      preview-01.webp
      preview-02.webp
```

`manifest.json` har bir layout uchun quyidagi ma’lumotlarni saqlashi kerak:

- `template_id`, `template_version`, `name`, `description`, `license`, `source`.
- `aspect_ratio: 16:9`, render width/height.
- Theme token’lar: ranglar, shriftlar, spacing, border, shadow.
- Har layout uchun `layout_id`, `archetype`, `tags`, `compatible_intents`.
- Qabul qiladigan content schema: title, subtitle, paragraphs, bullets, image, chart, table, steps, events.
- Har content region uchun maksimal so‘z/harf, minimum font, maximum font, overflow policy.
- `repeat_policy`: `allowed`, `max_per_deck`, `min_gap`, `variant_group`.
- Rasm, chart, table uchun reserved region va fallback.
- Accessibility va contrast qoidalari.
- Preview rasmlari va template aktivligi.

Template katalogini admin paneldan qo‘shish mumkin bo‘lsin. Upload qilingan package avval validate qilinadi: HTML/CSS syntax, mavjud asset path, manifest schema, ruxsat etilgan file size, layout preview va license maydoni. Xato package katalogga publish qilinmasin.

### 3.4. Dinamik layout tanlash algoritmi

Mavjud `universal_layout_engine.py` foydali asos: u semantic archetype, fit score, region, capacity va fallback tushunchalarini beradi. Lekin undagi global unique source assignment va ayrim fixed-order cheklovlar HTML/CSS layout kutubxonasiga to‘g‘ridan-to‘g‘ri ko‘chirilmasin.

Yangi planner quyidagi tartibda ishlasin:

1. Har slaydning intent’ini aniqlash: `title`, `agenda`, `introduction`, `single_focus`, `two_column`, `comparison`, `process`, `timeline`, `data_table`, `chart`, `visual_story`, `quote`, `conclusion`, `references`, `thanks`.
2. Faqat kerakli intent’ni qo‘llab-quvvatlaydigan layoutlarni candidate sifatida olish.
3. Content hajmi, image mavjudligi, chart data sifati, table qatorlari, layout capacity va template’ning vizual balansini hisoblash.
4. Har candidate’ga score berish: semantic match, capacity fit, visual fit, asset fit, recent repetition penalty.
5. Eng yaxshi layoutni tanlash; bir xil layoutni qayta ishlatishga ruxsat berish, lekin `max_per_deck` va `min_gap` qoidalariga amal qilish.
6. Agar layout takrorlansa, shu `variant_group` ichidan boshqa HTML/CSS variantini tanlash.
7. Cover, agenda, conclusion, references, thanks kabi maxsus rollar uchun template’da mos layout bo‘lishi kerak. Agar foydalanuvchi boshqa taqdimot profilini tanlasa, ketma-ketlik moslashtirilishi mumkin.
8. Har bir tanlovning sababi, score’i va fallback’i `layout_plan.json` ga yoziladi.
9. Planner bir xil input va template versiyasida deterministik natija berishi kerak.

**Takrorlanish qoidalari:**
- Bir xil layout ketma-ket ikki marta kelmasin, agar template manifest buni alohida ruxsat qilmasa.
- Bir xil layout bir deck’da qayta ishlatilishi mumkin; default limit 2–3, ammo manifest bo‘yicha o‘zgaradi.
- Agar faqat bitta mos layout bo‘lsa, tizim sifatsiz layoutni majburan tanlamaydi; layout variantini generatsiya qiladi yoki xavfsiz fallback ishlatadi.
- Layout raqami emas, barqaror `layout_id` ishlatilsin.
- AI layout ID’ni o‘zi to‘qib chiqarmasin; faqat catalog’dan tanlasin.

### 3.4.1. Intelligent Slide Designer — slayd kompozitsiyasini aqlli loyihalash

AI faqat layout_id tanlash bilan cheklanmasin. Har bir slaydning real kontenti joylashtirilgandan keyin vizual kompozitsiyani tahlil qilib, kerak bo‘lsa xavfsiz qayta joylashtirish yoki mos variantni tanlash imkoniga ega bo‘lsin.

**Tekshiriladigan mezonlar:** vizual balans (chap/o‘ng, yuqori/pastki og‘irlik va negative space); matn zichligi (so‘z/qator soni, blok maydoni, sarlavha/body nisbati); o‘qish ierarxiyasi; rasmning reserved region’ga mosligi, crop/focal point va aspect ratio; tipografika va minimal shrift o‘lchami; rang kontrasti; safe-area, clipping va overlap.

**Ishlash tartibi:**
1. Layout Planner semantik jihatdan mos layoutni tanlaydi.
2. Content Fit Engine real matn/rasm/jadval hajmini region’larga joylab, sig‘imni tekshiradi.
3. Visual Balance Analyzer kompozitsiya, zichlik, kontrast va rasm joylashuvini o‘lchaydi.
4. Muammo bo‘lsa, avval layout variantini almashtiradi yoki elementlarni manifest’da ruxsat etilgan grid/region ichida qayta joylaydi.
5. Keyin xavfsiz text-fit ishlatiladi. Ma’noni yo‘qotib matn kesish, shriftni o‘qib bo‘lmaydigan darajagacha kichraytirish yoki dizayn geometriyasini buzish taqiqlanadi.
6. Har bir tuzatish design_decisions.json yoki QA report’da sabab va oldingi/keyingi qiymatlar bilan qayd etiladi.

Har slayd uchun visual_balance_score, text_density_score, image_placement_score, readability_score va qo‘llangan tuzatishlar saqlanadi. Faqat AI’ning subyektiv “chiroyli” bahosiga tayanilmaydi.

**Qabul mezoni:** uzun matnli, rasmli, jadval/chartli va qisqa kontentli golden test’larda overflow/overlap kamayadi; tuzatishdan keyin ma’no va template uslubi saqlanadi.

### 3.5. Render va eksport

**Umumiy render qoidalari**

- HTML renderer har slaydni mustaqil 16:9 viewport’da render qiladi; bitta slayd bitta eksport sahifasiga mos keladi.
- Render jarayoni serverda pinned versiyadagi Chromium/Playwright orqali bajariladi. Browser versiyasi, viewport, device scale factor va fontlar versiyasi qayd etiladi.
- Har bir slaydning fontlari va asset’lari render boshlanishidan oldin yuklangan bo‘lishi shart; `document.fonts.ready` va image decode tugashi kutiladi.
- Animatsiya, video, tashqi network resource va runtime JavaScript final export’da o‘chirib qo‘yiladi yoki deterministik statik holatga keltiriladi.
- Renderer faqat ruxsat etilgan local asset’lardan foydalanadi; arbitrary URL, file path traversal va SSRF bloklanadi.
- HTML/CSS preview, PPTX va PDF bir xil canonical slide DOM/CSS va bir xil content/layout version’dan foydalanadi. Preview/export farqi regression test bilan tekshiriladi.

**PPTX eksporti**

- Har bir slide render PNG/WebP sifatida saqlanadi; rasm sifati 16:9 ekranda matnni o‘qish mumkin bo‘ladigan darajada bo‘lsin.
- PPTX 16:9 o‘lchamda yaratiladi; har slaydga mos render rasm full-bleed joylanadi.
- PPTX ichidagi slaydlar soni so‘ralgan `slide_count` bilan aynan teng bo‘lsin.
- Export yakunida ZIP/PPTX integrity, media relationship, slide XML, fayl hajmi va MIME/signature tekshirilsin.
- PPTX image-based bo‘lsa, bu cheklov (PowerPoint ichida matn va obyektlar alohida tahrirlanmasligi) mahsulot tavsifida yashirilmasin.

**PDF eksporti — birinchi tijoriy release uchun majburiy**

- PDF PPTX’dan konvertatsiya qilinmaydi; canonical HTML/CSS slayd manbasidan bevosita Chromium print-to-PDF orqali yaratiladi.
- PDF landscape 16:9 sahifa o‘lchamida bo‘ladi. Har bir slayd alohida bitta PDF sahifasiga joylanadi; sahifalar soni `slide_count` bilan aynan teng bo‘ladi.
- Print CSS’da `@page` size 16:9 landscape, margin 0; `print-color-adjust: exact` / `-webkit-print-color-adjust: exact`; background graphics yoqilgan, browser header/footer o‘chirilgan bo‘lishi shart.
- Har sahifa viewport bilan bir xil kompozitsiya, fon, rang, rasm, jadval, diagramma va typography’ni saqlaydi; clipping, blank page, avtomatik qo‘shimcha page-break va elementlarning sahifalar orasiga bo‘linishi taqiqlanadi.
- PDF’da matn imkon qadar selectable/searchable bo‘lib qoladi; fontlar embed qilinadi yoki ruxsat etilgan fallback bilan almashtiriladi. Emoji va maxsus belgilar uchun font fallback sinovdan o‘tadi.
- PDF metadata’da title, author (mavjud bo‘lsa), subject, creation time va generator versiyasi yoziladi; fayl nomi sanitizatsiya qilinadi.
- PDF yakunida header/signature, page count, page dimensions, file size va PDF parser orqali open/integrity tekshiriladi. PDF ochilmasa yoki sahifalar soni mos kelmasa order failed/repair holatiga o‘tadi.
- PDF/A talab qilinmaydi, agar keyinchalik alohida biznes yoki arxiv talabi tasdiqlanmasa; oddiy PDF sifati va mosligi birinchi release mezonidir.

**Dual-export va resurs boshqaruvi**

- PPTX va PDF bir xil `render_version`, `template_version`, `content_hash` va `slide_count` bilan bitta order’ga bog‘lanadi.
- Ikkala eksport mustaqil bajarilishi va retry qilinishi mumkin; mavjud muvaffaqiyatli artifact qayta generatsiya qilinmasin.
- Order faqat PPTX ham, PDF ham integrity/QA’dan o‘tib, ikkalasi yetkazilgandan keyin completed bo‘ladi.
- Temporary fayllar job tugagach tozalanadi; final PPTX/PDF arxivda checksum va metadata bilan saqlanadi.
- Renderer timeout, memory, concurrency va disk quota limit bilan ishlaydi. Bitta job butun serverni band qilib qo‘ymasligi kerak.

### 3.6. Rasm va vizual aktivlar

Gamma Phase 3’dagi Visual Engine’dan qayta foydalanish mumkin, lekin HTML/CSS layout regionlariga mos adapter yozilishi shart.

- Rasm faqat manifest’da belgilangan `reserved_visual_panel` ichiga joylanadi.
- Rasm matnni o‘z ichiga olmasin; slayd sarlavhasi va izoh HTML text bo‘lib qolsin.
- Rasm mavzuga bevosita mos bo‘lsin; faqat bezak uchun tasodifiy stock rasm qo‘yilmasin.
- Rasm byte size, content type, dimension, decode, blank image va duplicate image tekshiruvlaridan o‘tsin.
- Pexels kabi provider ishlatilsa attribution va license shartlari saqlansin.
- AI image provider ishlamasa, rasm bo‘lmasa ham deck to‘liq chiqishi uchun layout fallback bo‘lsin.
- Rasm generation soni va provider xarajati admin sozlamasidan boshqarilsin. Boshlang‘ich limit 0–2, zarur bo‘lsa oshiriladi.
- Cache key prompt, model, layout region, aspect ratio va cache version’dan tuzilsin.

---

## 4. AI kontent va fakt sifati

### 4.1. Topic Analyzer

Mavzu matnidan quyidagilar aniqlansin:

- Taqdimot sohasi: texnologiya, tarix, iqtisod, tibbiyot, pedagogika, adabiyot va boshqalar.
- Auditoriya: maktab, kollej, universitet, mutaxassis yoki umumiy.
- Maqsad: tushuntirish, tahlil, taqqoslash, jarayon, loyiha himoyasi.
- Til va yozuv: o‘zbek lotin, o‘zbek kirill, rus, ingliz va boshqalar.
- Kerakli chuqurlik va terminologiya.
- Qaysi slaydlar uchun rasm, chart, timeline, comparison yoki table kerakligi.

### 4.2. Content Planner

- Avval umumiy outline tuziladi.
- Keyin har bir slayd uchun bitta asosiy g‘oya belgilanadi.
- Slaydlar bir-birini takrorlamasligi va mantiqiy bog‘lanishi kerak.
- Har slaydda title, key message, supporting content, speaker notes va visual brief bo‘lsin.
- Kontent JSON schema orqali validatsiya qilinsin.
- AI’dan qaytgan noto‘g‘ri JSON tuzatiladi; takroriy xato bo‘lsa job aniq xato holatiga o‘tadi.
- 10–25 slaydning har birida content bo‘lishi, bo‘sh slayd bo‘lmasligi shart.
- Taqdimot profili akademik bo‘lsa reja/kirish/xulosa/manbalar talab qilinishi mumkin; lekin har qanday mavzu uchun bitta rigid slayd ketma-ketligi majburiy qilinmasin.

### 4.3. Fakt, statistika va manbalar

- Statistik raqam, sana, iqtibos va bibliografiya to‘qib chiqarilmasin.
- Chart faqat haqiqiy numeric values va bir xil o‘lchov birligi mavjud bo‘lsa yaratiladi.
- Timeline faqat ishonchli sana/yil yoki aniq ketma-ketlik bo‘lsa ishlatiladi.
- Quote faqat manbasi/atributsiyasi aniq bo‘lsa ishlatiladi.
- Research provider ulanmagan yoki internet manbasi topilmagan bo‘lsa, tizim tekshirilmagan faktni “aniq fakt” deb ko‘rsatmasin.
- Manbalar ro‘yxati haqiqiy va tekshiriladigan bo‘lsin; mavjud bo‘lmagan URL yoki muallif o‘ylab topilmasin.
- Manba URL’lari speaker notes yoki reference metadata’da ham saqlansin.

### 4.3.1. Smart Content Research — tekshiriladigan akademik izlanish

Research moduli tarix, iqtisod, IT, biologiya, pedagogika, geografiya, tibbiyot, adabiyot va boshqa fanlarda mavzuga mos, tekshiriladigan ma’lumot topishi kerak; faqat AI xotirasidan matn yozish bilan cheklanmasin.

**Research pipeline:**
1. Topic Analyzer fan sohasi, mavzu, vaqt doirasi, auditoriya va chuqurlikni belgilaydi.
2. Mavzuga mos kalit so‘zlar va sinonimlar bilan research query tuziladi; sohaga mos manba turlari tanlanadi.
3. Birlamchi manbalar (rasmiy statistika, qonun, ilmiy maqola, standart, rasmiy hujjat, loyiha hujjati) ustuvor bo‘ladi; zarur bo‘lsa ishonchli ikkilamchi manbalar qo‘shiladi.
4. Muhim fakt, sana, raqam va xulosalar imkon qadar ikki mustaqil ishonchli manba bilan solishtiriladi. Birlamchi manbaning o‘zi yetarli bo‘lgan holat qayd etiladi.
5. Har bir claim source ID’ga bog‘lanadi; bibliografiya faqat topilgan va tekshirilgan manbalardan tuziladi.
6. Sahifa sarlavhasi, muallif/tashkilot, nashr sanasi, canonical URL va kirilgan sana saqlanadi. URL tekshirib bo‘lmasa, tekshirilgan manba sifatida ko‘rsatilmaydi.
7. Qarama-qarshi manbalar bo‘lsa, farq yashirilmaydi; ishonch darajasi pasaytiriladi yoki izoh beriladi.
8. Manba topilmasa/provider ishlamasa, citation, muallif, jurnal, DOI yoki URL to‘qib chiqarilmaydi.

**Saqlanadigan metadata:** source_id, title, author/organization, publisher, published_at, accessed_at, canonical_url, source_type, reliability notes, claim-to-source mapping va slide ID’lari. Bibliografiya formati (APA yoki oddiy akademik ro‘yxat) konfiguratsiya qilinadi.

**Fan bo‘yicha tekshiruvlar:** tarixda sana/davr/voqea; iqtisodda statistik ko‘rsatkich, valyuta, davr va o‘lchov birligi; IT’da rasmiy texnik hujjat, repository va versiya; biologiya/tibbiyotda ilmiy maqola va rasmiy sog‘liq manbalari; pedagogikada tadqiqot metodologiyasi va sanasi; adabiyotda asar, muallif, nashr va iqtibos atributsiyasi.

**Qabul mezoni:** asosiy faktlar manbaga bog‘langan; bibliografiyadagi yozuvlar tekshiriladi; uydirma URL/DOI/iqtibos yo‘q; manba topilmagan holat yashirilmaydi.

### 4.4. Gemini reliability

Gamma branch’dagi retry va quota guard modullarini tekshirib, yagona AI client qatlamiga birlashtiring.

- Model ID `.env`/config orqali boshqarilsin; kodda hardcode qilinmasin.
- Model mavjudligi release smoke-test’da tekshirilsin.
- 429/500/502/503/504 va timeout uchun cheklangan exponential backoff.
- Daily quota tugasa har buyurtmada qayta-qayta urinish bo‘lmasin; quota guard vaqtincha bloklasin.
- JSON parse xatosi uchun alohida content repair; API/network xatosi uchun boshqa retry siyosati.
- AI provider ishlamasa, foydalanuvchiga texnik sababni soddalashtirib ko‘rsatish va “Qayta urinish” tugmasi berish.
- API key logga yozilmasin. Prompt va javob loglari shaxsiy ma’lumotlarni oshkor qilmasin.
- Bir buyurtma uchun token va provider xarajati qayd etilsin.

---

## 5. Ma’lumotlar bazasi, buyurtma va balans

### 5.1. Yagona source of truth

Production’da bitta SQLite database ishlatilsa, barcha bot va web worker’lar aynan shu DB path’dan foydalansin. WAL, foreign key, busy timeout va transaction qo‘llansin. DB schema faqat migration orqali o‘zgarsin.

Telegram ombor guruhi fayl va xizmat yozuvlarini arxivlash uchun yordamchi bo‘lishi mumkin, lekin balans, buyurtma statusi va payment truth Telegram xabarlaridan hisoblanmasin.

### 5.2. Zarur jadvallar

Kamida quyidagi logical jadvallar bo‘lishi kerak (hozirgi mavjud jadvallar audit qilinib, additive migration orqali moslashtiriladi):

- `users`: telegram_id, username, full_name, first_seen_at, last_seen_at, is_blocked, presentations_count.
- `wallet_accounts` yoki users.balance_uzs: UZS balans.
- `wallet_ledger`: har bir kredit/debit/refund uchun immutable yozuv; amount, direction, reason, order_id/payment_id, created_at, idempotency_key.
- `presentation_requests`: user, topic, slide_count, template_id/version, price, status, progress, error, created_at, started_at, finished_at.
- `manual_payments`: payment_id, telegram_id, amount, order_data, receipt_file_id, status, reviewed_by, reviewed_at, rejection_reason.
- `subscriptions`: plan, start/end, quota, used_count, status.
- `templates`: template_id, version, name, manifest, package hash, preview, license, active.
- `template_upload_jobs`: upload progress, stage, status, error.
- `archived_files`: request_id, user_id, file_type (pptx/preview/source), Telegram file_id, storage path/hash, version.
- `admins`: telegram_id, role, added_by, created_at.
- `app_settings`: admin-managed configuration.
- `audit_logs`: admin action, actor, target, timestamp, sanitized details.
- `job_queue` yoki durable jobs: status, attempts, next_run_at, locked_at, last_error.

### 5.3. Pul hisobining qat’iy qoidalari

1. Narx backend’da hisoblanadi; Mini App yuborgan narxga ishonilmaydi.
2. Buyurtma yaratilganda narx serverda quote qilinadi va order snapshot’iga yoziladi.
3. Balansdan pul yechish va buyurtmani yaratish bitta DB transaction ichida bajariladi.
4. Har bir order uchun debit bir marta bo‘lishi uchun unique idempotency key ishlatiladi.
5. AI/render xatosida avtomatik refund yoki qayta urinish siyosati aniq bo‘lsin. Birinchi urinishda pul yechilib, retry’da yana yechilmasin.
6. Admin payment tasdiqlashi transaction ichida payment status’ni tekshiradi va wallet ledger’ga bir marta kredit yozadi.
7. Takroriy callback yoki admin tugmasi bosilishi balansni ikki marta oshirmasin.
8. Har qanday manual adjustment ledger’da admin ID va sabab bilan qayd etilsin.
9. Balans hech qachon manfiy bo‘lmasin.
10. Balans ko‘rsatkichini faqat ledger’dan yoki transaction bilan yangilanadigan balance snapshot’dan olish mumkin.

**2-bosqich 2A mustahkamlash (PR #72):** chek `file_id` va `file_unique_id` uchun legacy duplicate’larni saqlagan holda partial unique index qo‘shiladi; receipt attachment, payment review va wallet ledger yozuvlari transaction tashqarisida chaqirilganda `BEGIN IMMEDIATE` bilan serializatsiya qilinadi. Wallet idempotency key bo‘sh yoki noto‘g‘ri turdagi summa bilan qabul qilinmaydi. `wallet_reconciliation_report()` cached `users.balance_uzs` va immutable ledger yig‘indisi o‘rtasidagi tafovutlarni aniqlaydi. Bu bosqich production deploy yoki real payment testini anglatmaydi.

### 5.3.1. Business Intelligence — buyurtma iqtisodiyoti va analitika

Har bir buyurtma bo‘yicha xarajat, tushum, foyda/marja, ishlash vaqti va xatoliklar hisoblanadi. Bu ma’lumotlar admin qarorlari uchun; foydalanuvchining keraksiz shaxsiy ma’lumotlari analitikaga ko‘chirilmaydi.

**Order metrikalari:** order_id, sana/status, slide_count, template_id/version; narx, chegirma/refund va sof tushum; Gemini model/token usage/request soni va AI xarajati; image provider usage/xarajati; render/PPTX resurs xarajati; generation/render/delivery vaqti; retry soni, failure stage/error code; hisoblangan tannarx, gross margin va margin foizi. Cost ma’lumoti yetarli bo‘lmasa qiymat “taxminiy” deb belgilanadi.

**Admin dashboard:** kunlik/haftalik/oylik buyurtma, tushum, xarajat va marja; mashhur template’lar, yakunlash foizi va qayta buyurtma ulushi; mavzu/fan toifalari bo‘yicha talab; AI/research/image/render/export/Telegram xatoliklari; failed order sabablari va retry muvaffaqiyati; o‘rtacha/median generation vaqti; yangi/qaytgan foydalanuvchi, konversiya va repeat purchase. Sana, template, status, slide count va provider bo‘yicha filter bo‘lsin.

**Texnik talablar:** provider usage va narx snapshot’lari order bilan saqlansin; xarajat formulasi version/config bilan bog‘lansin; tarif o‘zgarsa eski order hisoboti o‘zgarmasin; dashboard admin role bilan himoyalansin; CSV export audit log yozsin; ko‘rsatkich “haqiqiy”, “hisoblangan” yoki “taxminiy” deb ajratilsin.

**Qabul mezoni:** test order’larda tushum, provider xarajati, tannarx va marja qo‘lda hisob bilan mos; template popularity/error statistikasi to‘g‘ri; oddiy user dashboard’ni ko‘ra olmaydi.

### 5.4. Manual UZS payment

Birinchi release uchun foydalanuvchi belgilagan manual UZS balance flow saqlansin:

- Foydalanuvchi balansni to‘ldirish summasini kiritadi (minimal limit admin sozlamasida; hozirgi talab bo‘yicha kamida 5 000 so‘m).
- To‘lov rekvizitlari va unikal payment ID ko‘rsatiladi.
- Chek yuborilgach status `pending_review` bo‘ladi.
- Admin tasdiqlasa, ledger’ga kredit yoziladi; rad etsa, sabab kiritiladi.
- Bir payment faqat bir marta approve qilinadi.
- Balans yetarli bo‘lganda presentation order avtomatik yoki foydalanuvchi qayta tasdiqlagan holda boshlanadi.
- Click/Payme yoki boshqa provayder keyingi bosqichda alohida integratsiya qilinishi mumkin; hozir manual flow bilan bir vaqtda ikki xil checkout modelini aralashtirmang.
- Telegram va to‘lov provayderlarining amaldagi raqamli mahsulot/to‘lov qoidalarini release oldidan tekshiring; platforma qoidalarini chetlab o‘tadigan yechim qilmang.

---

## 6. Bot, Mini App va Admin panel

### 6.1. Bitta runtime va Mini App-only foydalanuvchi interfeysi

- Bitta canonical bot dispatcher bo‘lsin.
- Production’da faqat Telegram Webhook + Alwaysdata WSGI ishlatiladi. Polling faqat local development/test uchun; production’da polling entrypoint ishga tushirish taqiqlanadi.
- **Taqdimot yaratish va hisobni boshqarish Mini App’da bajariladi.** Bot chat interfeysi Mini App’ni ochish, `/start` va `/help`, to‘lov chekini qabul qilish hamda holat/fayl bildirishnomalari uchun xizmat qiladi.
- `/create` buyrug‘i va bot ichidagi bosqichma-bosqich taqdimot yaratish handler’i ishlatilmaydi; foydalanuvchi oqimining yagona manzili Mini App hisoblanadi.
- Balansni ko‘rish, to‘ldirish summasi va payment so‘rovini yaratish, tarif/quote, order yaratish, preview, retry, order history va support Mini App API orqali bajariladi. Foydalanuvchi chek rasmini bot chatiga yuboradi; admin chekni himoyalangan Admin Mini App’da ko‘rib chiqadi.
- Admin boshqaruvi va payment approve/reject himoyalangan Admin Mini App orqali bajariladi; Telegram bot chatidagi chek faqat receipt qabul qilish va admin panelga ko‘rsatish uchun ishlatiladi.
- Alwaysdata WSGI webhook ishlatilsa, `wsgi.py` → Flask app → TelegramWorker yo‘li yagona bo‘lsin.
- Polling faqat local development/test uchun ishlatiladi; production’da ishga tushirish taqiqlangan.
- Worker restart bo‘lganda processing holatidagi order/update’lar recovery qilinsin.
- Telegram update queue persist qilinsin; duplicate update idempotent qayta ishlansin.
- Delivery retry alohida queue bo‘lsin; fayl yaratish va Telegram’ga yuborish statuslari ajratilsin.

### 6.2. Mini App

- Telegram initData serverda HMAC orqali tekshiriladi. Client yuborgan telegram_id yoki admin flag’ga ishonilmaydi.
- Admin route har bir request’da server-side role tekshiruvdan o‘tsin.
- UI trust blue + white, green money accent, yengil va minimal ko‘rinishda bo‘lsin.
- Mobil ekranlarda asosiy oqim qulay; kichik matn va ortiqcha yozuvlar kamaytirilsin.
- Yagona oqim: topic → slide count → design → optional author/group → price/checkout; preview, wallet, orders va support ham ishlasin.
- Tanlangan mavzu → slayd soni → dizayn tartibi saqlansin; slayd soni va dizayn selected state bilan ko‘rsatilsin.
- “Bot ichidan oching” kabi noto‘g‘ri auth xabarlari valid Telegram launch’dan keyin chiqmasin.
- Loading, empty, error, retry, success holatlari alohida bo‘lsin.
- Tugmalar real API endpoint’ga ulangan bo‘lsin; API xatosida UI foydalanuvchini to‘g‘ri xabardor qilsin.
- Preview va final render bir xil HTML/CSS layout package’dan foydalansin.

### 6.2.0. Mini App-only arxitekturasi — yagona foydalanuvchi interfeysi

Ushbu talab barcha eski yoki parallel bot oqimlaridan ustun turadi.

**Arxitektura qarori:** Tez Slayd’ning foydalanuvchi mahsuloti — Telegram Mini App. Telegram bot Mini App’ga kirish nuqtasi va xabarnoma kanali; u taqdimot yaratish uchun ikkinchi UI emas.

| Qism | Vazifasi | Ruxsat etilgan amallar |
|---|---|---|
| Telegram bot | Kirish, chek qabul qilish va xabarnoma | `/start`, `/help`, Mini App launch tugmasi, payment ID bilan bog‘langan chek rasmi, order holati va tayyor fayl xabari |
| Telegram Mini App | Asosiy user-facing ilova | Mavzu, slayd soni, dizayn, preview, quote, balans, top-up so‘rovi, order history, retry va support |
| Mini App backend API | Biznes qoidalari | Telegram `initData` tekshirish, narx, wallet, order, payment, status va fayl API’lari |
| Admin Mini App | Yagona admin UI | Telegram’da kelgan chekni ko‘rish, payment approve/reject, balans adjustment, order/user/template/system boshqaruvi va audit |
| Webhook/worker | Server-side bajarish | Telegram update qabul qilish, durable queue, AI generation, render, export va delivery |

**Botda bo‘lmasligi shart:**
- `/create` orqali taqdimot yaratish yoki mavzu/slayd sonini chatda so‘rash;
- chat orqali taqdimot yaratish, narx hisoblash, balansni ko‘rish/o‘zgartirish yoki admin approve/reject qilish;
- Mini App bilan bir xil biznes amalni takrorlaydigan ikkinchi FSM/dialog oqimi.

**Mini App xavfsizligi va API shartlari:**
1. Har bir Mini App API so‘rovida Telegram `initData` serverda HMAC va auth_date bo‘yicha tekshiriladi; client yuborgan user ID, balans, narx, role yoki admin flag ishonchli manba emas.
2. Har bir user faqat o‘z profil, balans, payment, order, preview va fayllariga kira oladi. Admin API server-side role/permission tekshiradi.
3. Narx, chegirma, balans va order status faqat backend tomonidan hisoblanadi va o‘zgartiriladi. Frontend faqat server javobini ko‘rsatadi.
4. Har bir API’da loading, empty, validation error, server error, retry va success holatlari ko‘rsatiladi; takroriy tap idempotency bilan himoyalanadi.
5. Mini App yopilib qayta ochilganda user o‘zining oxirgi order/status/balans holatini serverdan qayta oladi; muhim state faqat browser xotirasida saqlanmaydi.
6. Mini App ishlamay qolsa bot xabarnoma yuborishi mumkin, ammo chatdagi eski `/create` oqimiga avtomatik qaytmaydi.

**Mini App orqali balans va order oqimi:**
1. User Mini App’dagi Balans sahifasida joriy UZS balansini va ledger asosidagi tarixni ko‘radi.
2. To‘ldirish summasi kiritiladi; minimum 5 000 so‘m, yuqori limit yo‘q. Backend summa va payment ID yaratadi, amaldagi rekvizitlarni ko‘rsatadi.
3. Mini App payment ID va summani yaratadi, foydalanuvchi to‘lov rekvizitlari bilan tanishadi. “Chek yuborish” tugmasi bot chatini aynan shu payment ID bilan ochadi.
4. Foydalanuvchi chek rasmini bot chatiga yuboradi. Bot rasmning Telegram `file_id` qiymatini payment ID bilan bog‘laydi; rasm binary’si ilova serveriga yuklanmaydi. Payment `pending_review` holatiga o‘tadi, chek yuborilishi balansni oshirmaydi.
5. Vakolatli admin Admin Mini App’da chekni ko‘radi va approve/reject qiladi. Backend Telegram Bot API orqali `file_id` asosida chekni xavfsiz ko‘rsatadi yoki oladi. Approve transaction ichida faqat bir marta ledger credit yozadi; reject sababi user’ga bot xabari orqali yuboriladi.
6. Taqdimot uchun backend quote yaratadi. Balans yetarli bo‘lsa order yaratish va debit bitta DB transaction’da amalga oshadi; yetarli bo‘lmasa order yaratilmaydi, debit bo‘lmaydi va Mini App Balans sahifasiga olib boradi.
7. Generation, render yoki QA yakuniy muvaffaqiyatsiz bo‘lsa, order bo‘yicha bitta refund ledger entry yoziladi. Refund duplicate callback/retry’da takrorlanmaydi.
8. Retry avvalgi order/debit bilan bog‘lanadi; yangi pul yechmaydi. Faqat user alohida yangi order yaratganda yangi quote va yangi debit bo‘lishi mumkin.

**Xavfsiz test rejimi:**
- Unit/integration/E2E testlarda alohida test DB va test wallet ishlatiladi; production DB, real user balanslari va real payment yozuvlari ishlatilmaydi.
- AI provider, Telegram delivery va payment approval testlarda mock/stub qilinadi yoki alohida test credential bilan bajariladi.
- Yetarli balans, yetarli bo‘lmagan balans, duplicate submit, parallel submit, payment approve/reject, generation failure, refund, retry va worker restart ssenariylari tekshiriladi.
- Testlar real foydalanuvchi balansidan pul yechmasligi, real chekni tasdiqlamasligi va production order yaratmasligi shart.
- Production’da haqiqiy order sinovi faqat loyiha egasining aniq roziligi bilan, oldindan ko‘rsatilgan narx va test hisob bilan bajariladi; roziliksiz pullik generation ishga tushirilmaydi.

**Qabul mezonlari:**
- Botda `/create` yo‘q yoki foydalanuvchiga taqdimot yaratish oqimi sifatida javob bermaydi.
- Taqdimot yaratish, balansni ko‘rish, summa/payment so‘rovini yaratish va buyurtmalar Mini App’da bajariladi.
- Chek rasmi bot chatida qabul qilinadi va `file_id` orqali payment ID’ga bog‘lanadi; serverda rasm nusxasi saqlanmaydi.
- Admin chekni Admin Mini App’da ko‘rib approve/reject qiladi; admin chat callback’lari ishlatilmaydi.
- Balans credit/debit, refund va retry backend biznes qoidalari, ledger va idempotency orqali ishlaydi.
- Barcha billing testlari izolyatsiyalangan test DB’da o‘tadi; production balansiga ta’sir qilmaydi.

---

### 6.2.1. Presentation Preview — slaydlarni oldindan ko‘rish va qayta yaratish

Foydalanuvchi yakuniy faylni olmasidan oldin taqdimotning barcha slaydlarini ko‘ra olsin. Preview va eksport bir xil HTML/CSS renderer, template versiyasi, font va asset pipeline’dan foydalansin.

- Slaydlar thumbnail/grid va bitta slaydni kattalashtirib ko‘rish rejimida ochilsin; raqam va jami son ko‘rinsin.
- Muammoli slayd uchun “Shu slaydni qayta yaratish” amali bo‘lsin. Qayta yaratish boshqa slaydlarning ID/content’ini o‘zgartirmasin.
- Regenerate order ID + slide ID + version bo‘yicha idempotent bo‘lsin; qayta pul yechilmasin.
- Qayta yaratilgan slayd Content QA, Intelligent Slide Designer va Visual Quality Scoring’dan qayta o‘tsin.
- Preview/final versiyasi template version/hash bilan saqlansin; eski versiya arxivda qolishi mumkin.
- Thumbnail’lar lazy-load/cache bilan ishlasin; preview natijasi final PPTX va PDF bilan vizual mos bo‘lsin.

Birinchi tijoriy versiyada preview + per-slide regenerate yetarli. Matn/rasmni qo‘lda tahrirlash, drag-and-drop va to‘liq online editor keyingi versiyaga qoldirilishi mumkin.

**Qabul mezoni:** real Telegram Mini App’da 10–25 slayd preview qilinadi; bitta slayd regenerate qilinganda qolgan slaydlar va billing o‘zgarmaydi; preview/final render regression test’dan o‘tadi.

### 6.3. Admin panel

Quyidagi sahifalar va amallar ishlashi shart:

- **Overview:** bugungi/haftalik/oylik buyurtma, daromad, foydalanuvchi, xatolik va queue statistikasi.
- **Orders:** order list, status, user, template, slide count, price, duration, retry/cancel/refund.
- **Users:** qidirish, user detail, balans, order history, block/unblock, admin role.
- **Payments:** receipt, approve/reject, reject reason, duplicate approval protection.
- **Templates:** HTML/CSS package upload, validation, preview, publish/unpublish, versioning, license.
- **System:** Gemini model, concurrency, image budget, price settings, maintenance mode, health, webhook/queue state.
- **Support:** foydalanuvchi xabarlari va admin javobi.
- **Audit:** admin harakati va balans o‘zgarishlari.

Admin paneldagi barcha mutatsiyalar server-side permission, CSRF/auth va audit log bilan himoyalansin. Admin ID’lar kodga qattiq yozilmasin; DB’dagi admin roli va boshlang‘ich ADMIN_ID bootstrap mexanizmi ishlasin.

---

## 7. Xavfsizlik va ma’lumotlarni himoyalash

1. `.env`, bot token, Gemini API key, APP_SECRET_KEY, payment secret va SSH key Git’ga kiritilmasin.
2. GitHub Actions secret nomi `SSH_PRIVATE_KEY` bo‘lib qolsin; `SSH_PRIVATE_KEY_B64` ishlatilmasin.
3. `APP_SECRET_KEY` production’da kamida 32 random belgidan iborat bo‘lsin. Bot token’dan deterministik session secret yasash production uchun afzal yechim emas.
4. Webhook secret alohida random config bo‘lsin; bot token’dan oddiy hash qilib hosil qilinmasin.
5. `WEBHOOK_URL` environment/config orqali boshqarilsin; hardcode public URL bo‘lmasin.
6. Telegram initData hash, auth_date va user payload tekshirilsin; eskirgan initData rad qilinsin.
7. Admin API va user API role-based access control’dan o‘tsin.
8. Fayl upload’da MIME, extension, size, zip bomb, path traversal va HTML script xavfi tekshirilsin.
9. HTML/CSS template package serverda sandbox/allowlist bilan render qilinsin; template ichidagi arbitrary Python/JS execution taqiqlansin.
10. External image URL’lar SSRF xavfini oldini oladigan host allowlist’dan o‘tsin.
11. Loglarda token, to‘liq receipt yoki shaxsiy ma’lumotlar yozilmasin.
12. Backup shifrlangan va restore test’dan o‘tgan bo‘lsin.
13. User fayllari va template’lar uchun retention/delete policy bo‘lsin.

---

## 8. Quality Control — yakuniy sifat darvozasi

Har bir taqdimot Telegram’ga yuborilishidan oldin quyidagi tekshiruvlardan o‘tsin.

### 8.1. Content QA

- Mavzu bilan aloqadorlik.
- Mantiqiy ketma-ketlik.
- Takroriy slayd va takroriy paragraf.
- Sarlavha va body mosligi.
- Fakt, sana, chart va manba haqiqiyligi.
- Til, imlo, lotin/kirill izchilligi.
- Slaydlar soni aynan so‘ralgan miqdorda.

### 8.2. Layout QA

- Har slaydga valid layout_id tanlangan.
- Layout intent bilan mos.
- Layout takrorlanish limiti buzilmagan.
- Text capacity va line count chegaradan oshmagan.
- Rasm reserved region ichida.
- Chart faqat valid data bilan.
- Text/image overlap yo‘q.
- Elementlar canvas tashqarisiga chiqmagan.
- Theme token’lar barcha slaydlarda izchil.

### 8.3. Render QA

- Har bir slayd PNG/WebP render qilingan.
- Fontlar yuklangan; fallback font buzilish bermagan.
- Matn kesilmagan, ustma-ust tushmagan.
- Rasm deformatsiyalanmagan.
- PPTX ochiladi va ichidagi slaydlar soni deck soniga teng.
- Blank page, missing asset yoki corrupted ZIP bo‘lmasin.

### 8.3.1. Visual Quality Scoring — har bir slaydga sifat bahosi

Har bir slayd va butun deck uchun 0–100 oralig‘ida izohlanadigan sifat bahosi hisoblanadi. Bitta AI modelning subyektiv fikriga tayanilmasin: renderer geometriyasi, OCR/text metrics, contrast, asset metadata va semantik tekshiruvlar birlashtirilsin.

| Mezon | Boshlang‘ich vazn | Tekshiruv |
|---|---:|---|
| Matn sifati va zichligi | 25% | matn hajmi, qatorlar, takror, sarlavha/body balansi |
| Kompozitsiya va vizual balans | 25% | grid, whitespace, alignment, elementlar og‘irligi |
| O‘qilishi | 20% | shrift o‘lchami, line-height, hierarchy |
| Kontrast | 15% | matn/fon kontrasti va muhim elementlar ajralishi |
| Mavzuga moslik | 15% | matn, rasm, chart va layout mavzu bilan mosligi |

- Har mezon uchun subscore, sabab va muammo qayd etilsin.
- Default: 85–100 yaxshi; 70–84 warning/repair; 0–69 qayta ishlash yoki delivery blocker. Threshold admin sozlamasidan boshqariladi.
- Ball yuqori bo‘lsa ham corrupted file, clipping, overlap, noto‘g‘ri fakt/manba yoki slide count xatosi QA blocker’ni bekor qilmaydi.
- Deck score o‘rtacha ball bilan birga eng past slayd ballini ham ko‘rsatsin.
- Scoring algorithm version saqlansin; golden dataset’da inson bahosi bilan solishtirilib false pass/false fail tekshirilsin.

**Qabul mezoni:** score takrorlanuvchi va tushuntiriladigan; kritik vizual xato yuqori umumiy ball sababli release’dan o‘tmaydi.

### 8.4. Avtomatik repair va blocker

- Xavfsiz text-fit (fontni biroz kichraytirish yoki matnni qisqartirish) mumkin.
- Template geometriyasini avtomatik buzish, tasodifiy obyektni o‘chirish yoki ranglarni o‘zgartirish mumkin emas.
- Kritik xato: corrupted PPTX, noto‘g‘ri slide count, yo‘q layout, bo‘sh slide, missing critical asset — delivery bloklanadi.
- Non-critical warning log qilinadi, lekin fayl foydalanuvchiga yuborilishidan oldin belgilangan threshold’dan o‘tishi shart.
- QA natijasi order detail’da saqlansin.

---

## 9. Ishlab chiqishning bosqichma-bosqich yakuniy rejasi

Har bir bosqich quyidagi formatda bajarilsin: **audit → implement → unit test → integration test → render/manual QA → commit → bosqichni yopish**. Bosqich tugamasa keyingisi boshlanmaydi.

### 0-bosqich — xavfsiz tayyorgarlik va source-of-truth

- [ ] Production `main` commit SHA va Alwaysdata deploy qilingan commit SHA solishtirilsin.
- [ ] DB, `.env`, uploads, archive va template asset’lar backup qilinsin.
- [ ] Production database’dan restore test uchun nusxa olinsin.
- [ ] `main` dan `integration/production-unification` branch ochilsin.
- [ ] Barcha feature branch’lar va ularning base/commit’lari ro‘yxatga olinsin.
- [ ] Qaysi kod `main` dan, qaysi kod Gamma branch’dan olinishi file-level mapping’da yozilsin.
- [ ] `New dizayn` / `Hozirgi dizayn` papkalarining bir xil ekanligi hisobga olinib canonical asset source tanlansin.
- [ ] Secrets hech qachon log yoki markdown’ga chiqarilmasin.

**Qabul mezoni:** backup mavjud, restore tekshirilgan, integration branch ochilgan, production `main` o‘zgarmagan.

### 1-bosqich — kod va branch’larni integratsiya qilish

**2026-12-05 qayta tekshiruv:** bu bosqichning asosiy integratsiyasi avvalgi commitlarda `main`ga kirgan. Joriy ishda production va local dispatcher yaratish yo‘llaridagi qolgan farq ham bartaraf etildi. Eski Gamma branch’lari mustaqil tarixiy branch sifatida qoldiriladi; ular canonical `main`ga ko‘r-ko‘rona merge qilinmaydi.

- [x] `main_bot.py` va eski `src/main.py` arxitekturasi solishtirildi; ishlatilmaydigan parallel prototype `src/main.py`, `src/generator/*`, `src/database/*` olib tashlangan. `tests/test_canonical_runtime.py` ularning qayta kirib kelmasligini tekshiradi.
- [x] Bitta production entrypoint: `wsgi.py → webhook_app.py`; webhook va Mini App route’lari bitta Flask app’da.
- [x] Production polling taqiqlangan; `APP_ENV=production` holatida alohida opt-in bo‘lmasa `main_bot.py` polling ishga tushmaydi.
- [x] Bot chat router’i faqat `miniapp_only_router`; taqdimot yaratish va billing oqimi Mini App’da qoladi.
- [x] **Ushbu commitda:** `main_bot.create_dispatcher()` yagona dispatcher factory bo‘ldi. Production webhook va local development aynan shu factory’dan foydalanadi.
- [x] **Ushbu commitda:** ikkala rejim ham `SQLiteStorage` FSM ishlatadi; local polling’dagi `MemoryStorage` olib tashlandi.
- [x] SQLite schema bootstrap `main_bot.init_db()` orqali users/payments jadvalini yaratadi, wallet schema migratsiyasini va FSM schema’ni ishga tushiradi; wallet migratsiyasi eski balansni bir martalik opening ledger yozuviga ko‘chiradi. Webhook queue migratsiyasi eski jadvalni `webhook_updates_legacy` nomi bilan saqlaydi.
- [x] Manual UZS wallet yagona amaldagi billing yo‘li; eski card checkout branch’lari amaldagi user flow’ga qo‘shilmaydi.
- [x] Lazy import orqali `main_bot` ↔ `miniapp_only_router` circular import xavfi nazorat qilinadi.
- [x] Import smoke, canonical runtime, polling guard, webhook startup guard, FSM restart persistence, wallet migration va generation queue testlari mavjud.
- [x] CI run #47538437934 muvaffaqiyatli: JavaScript syntax, Python compileall va 180/180 unit test; PR #71 `main`ga squash merge qilindi (`e8d23cbfc23b14b0dba332c61f19dd9cebc46420`).
- [ ] Real Telegram webhook va Mini App E2E production tekshiruvi — 0-bosqichdagi Alwaysdata SSH blokatori yechilmaguncha bajarilmaydi.

**1-bosqich qarori:** kod integratsiyasi va CI qabul mezonlari bajarildi. Bitta dispatcher factory, bitta production WSGI entrypoint, yagona Mini App router, restart-safe SQLite FSM va legacy prototype runtime yo‘qligi tasdiqlandi. Production E2E alohida release gate bo‘lib qoladi; bu 1-bosqich kod integratsiyasini ortga qaytarmaydi.

### 2-bosqich — database, order state va billing’ni mustahkamlash

**Holat (2026-12-05): kod va CI qabul mezonlari bajarildi.** PR #72, #73, #74 `main`ga birlashtirildi. Production backup/deploy/live payment E2E Alwaysdata SSH blokatori sabab alohida release gate bo‘lib qoladi.

- [x] Wallet ledger va idempotency key; idempotency key qayta ishlatilganda user, summa, yo‘nalish, reason, reference va actor to‘liq solishtiriladi.
- [x] Receipt `file_id` / `file_unique_id` uniqueness, bo‘sh receipt rad etilishi va transaction bilan serializatsiya.
- [x] Amaldagi order state machine: `queued → processing → sent`; retry `processing → queued`; final failure `queued/processing → failed`. `sent` va `failed` terminal holatlari qayta ochilmaydi.
- [x] Har bir order status o‘zgarishi append-only `miniapp_order_events` jadvaliga yoziladi.
- [x] Bir user’da bitta active order siyosati `BEGIN IMMEDIATE` ostida tekshiriladi; parallel order testida faqat bittasi yaratiladi.
- [x] Narx backend’da hisoblanadi va `miniapp_orders.amount_uzs` snapshot’iga yoziladi; Mini App narxni `/api/miniapp/config` dan oladi.
- [x] Order yaratish, debit, idempotency request yozuvi va generation job enqueue bitta DB transaction’da bajariladi.
- [x] Yetarli bo‘lmagan balans order/debit/job qoldirmasdan `402` qaytaradi.
- [x] Manual payment approval, wallet credit, balance snapshot va audit log bitta transaction’da; parallel approval testida faqat bir marta credit.
- [x] Generation retry: lease 180 soniya, har 45 soniyada heartbeat; attempt-fencing stale worker’ning boshqa attempt’ni complete/fail qilishini to‘xtatadi.
- [x] Final generation failure refund idempotent; order failed transition va refund bitta transaction’da; takroriy refund testida bitta ledger entry.
- [x] User order history va wallet history API’lari faqat authenticated user’ning o‘z yozuvlarini qaytaradi; order status endpoint event history ham beradi.
- [x] Order create API client idempotency key + request fingerprint bilan takroriy so‘rovda eski order’ni qaytaradi, yangi debit/job yaratmaydi.
- [x] Admin wallet reconciliation endpoint va dashboard issue counter qo‘shildi; mismatch faqat ko‘rsatiladi, balans avtomatik o‘zgartirilmaydi.
- [x] Admin balance adjustment audit log’ga yoziladi.
- [x] Subscription quota — amaldagi mahsulotda subscription modeli yo‘q; bu release scope’iga kiritilmagan. Subscription joriy qilinsa alohida atomic quota bosqichi ochiladi.
- [x] CI: PR #72 (#47539077096), PR #73 (#47540551992: 195/195), PR #74 (#47540873098: 199/199) muvaffaqiyatli.

**Qabul mezoni:** duplicate payment approval, repeated order request, parallel order, stale generation attempt, retry va refund ssenariylari izolyatsiyalangan test DB’da o‘tdi. Production Telegram/payment E2E hali bajarilmagan va release’ni ochmaydi.

**Bosqich hisobotlari:** [2A — Wallet integrity](docs/STAGE_2A_WALLET_INTEGRITY_20261205.md) · [2B — Order lifecycle](docs/STAGE_2B_ORDER_LIFECYCLE_20261205.md) · [2C — Concurrency va monitoring](docs/STAGE_2C_CONCURRENCY_MONITORING_20261205.md).

### 3-bosqich — HTML/CSS template catalog

- [ ] Manifest JSON schema yaratiladi.
- [ ] Har template uchun theme token va layout catalog tayyorlanadi.
- [ ] Har layout semantic archetype va content schema bilan belgilanadi.
- [ ] Repeat policy, max_per_deck, min_gap va variant_group qo‘shiladi.
- [ ] Asset path’lar xavfsiz tekshiriladi.
- [ ] Template version/hash/license/source saqlanadi.
- [ ] 3–5 ta sifatli boshlang‘ich HTML/CSS template to‘liq tayyorlanadi; ko‘p, lekin sifatsiz dizayn qo‘shish shart emas.
- [ ] Har template’da cover, agenda, content variantlari, comparison, timeline/process, image, data/chart, conclusion, references, thanks layout’lari bo‘lsin yoki tegishli fallback belgilang.
- [ ] Preview asset’lari final renderer’dan olinadi.
- [ ] Admin upload/publish/unpublish funksiyalari ishlaydi.

**Qabul mezoni:** admin template package qo‘sha oladi; noto‘g‘ri package rad etiladi; katalog va preview’da faqat valid/active template ko‘rinadi.

### 4-bosqich — AI Topic Analyzer va Content Engine

- [ ] Gemini client config’dan model oladi.
- [ ] Quota guard, timeout, bounded retry va model fallback ishlaydi.
- [ ] Topic Analyzer mavzu sohasi, maqsad, auditoriya va tilni aniqlaydi.
- [ ] Content Planner outline va slide content JSON yaratadi.
- [ ] JSON schema va business validation ishlaydi.
- [ ] Takroriy kontent aniqlanadi.
- [ ] Akademik profil uchun reja, kirish, xulosa va manbalar qoidalari configurable bo‘ladi.
- [ ] Fakt, raqam, quote va manba to‘qib chiqarilmaydi.
- [ ] Smart Content Research fan sohasi bo‘yicha tekshiriladigan manbalarni izlaydi va claim-to-source mapping yaratadi.
- [ ] Bibliografiya faqat tekshirilgan real manbalardan yig‘iladi; manba topilmasa citation uydirilmaydi.
- [ ] Speaker notes va visual brief saqlanadi.
- [ ] Barcha 10–25 slide count uchun content generation test qilinadi.

**Qabul mezoni:** har bir slide count uchun exact count, non-empty content, no duplicate slide, valid JSON; provider xatosida user-friendly error va retry mavjud.

### 5-bosqich — Universal Dynamic Layout Planner

- [ ] Mavjud `universal_layout_engine.py` audit qilinadi va HTML/CSS layout catalog’ga moslashtiriladi.
- [ ] PPTX source slide index’iga bog‘liqlik production HTML pipeline’dan chiqariladi.
- [ ] Layout tanlovi source slide’lar bo‘yicha unique bo‘lishga majbur qilinmaydi.
- [ ] AI faqat catalog’dagi layout_id’lardan tanlaydi.
- [ ] Semantic match + capacity + visual balance + asset fit + repetition penalty hisoblanadi.
- [ ] Intelligent Slide Designer matn zichligi, kompozitsiya, rasm joylashuvi, o‘qilishi va kontrastni tekshiradi.
- [ ] Muammoli slayd layout variantini almashtirish yoki xavfsiz reflow orqali tuzatiladi; qarorlar log qilinadi.
- [ ] Layout reuse va variant rotation ishlaydi.
- [ ] Har slayd uchun explainable plan JSON yaratiladi.
- [ ] Planner deterministic bo‘ladi.
- [ ] Mos layout topilmasa xavfsiz fallback ishlaydi; noto‘g‘ri layout majburan tanlanmaydi.
- [ ] 10–25 slide count va ko‘p turdagi mavzular uchun layout-plan testlar yoziladi.

**Qabul mezoni:** bitta template’dagi layoutlar turli tartibda tanlanadi; zarur bo‘lsa layout qayta ishlatiladi; ketma-ket monotony kamayadi; layout plan har bir slayd uchun to‘liq va valid.

### 6-bosqich — Visual Engine va media

- [ ] Rasm faqat layout manifest’dagi reserved region’ga joylanadi.
- [ ] Gemini image provider optional bo‘ladi.
- [ ] Pexels yoki boshqa licensed provider faqat key va license sharti mavjud bo‘lsa ishlaydi.
- [ ] Attribution metadata saqlanadi.
- [ ] Rasm decode/size/ratio/blank/duplicate tekshiruvlari ishlaydi.
- [ ] Image cache ishlaydi va limit bilan boshqariladi.
- [ ] Rasm provider ishlamasa presentation generation davom etadi.
- [ ] Chart/table faqat valid structured data asosida render qilinadi.

**Qabul mezoni:** provider o‘chirilganida ham taqdimot chiqadi; rasm mavjud bo‘lsa mos joyga tushadi; noto‘g‘ri rasm deck’ni buzmaydi.

### 7-bosqich — HTML/CSS render va PPTX + PDF dual eksport

- [ ] Playwright/Chromium server dependency Alwaysdata muhitida sinovdan o‘tkaziladi.
- [ ] Har slayd mustaqil 16:9 render qilinadi.
- [ ] Font va asset readiness tekshiriladi.
- [ ] HTML/CSS preview va export bir xil renderer’dan foydalanadi.
- [ ] Har bir slayd uchun preview thumbnail va kattalashtirilgan ko‘rish tayyorlanadi.
- [ ] Preview versiyasi template hash va slide version bilan bog‘lanadi.
- [ ] PNG/WebP render fayllari temporary directory’da saqlanadi.
- [ ] PPTX image-based export qo‘shiladi.
- [ ] PDF HTML/CSS’dan bevosita Chromium print-to-PDF orqali eksport qilinadi; PDF PPTX’dan konvertatsiya qilinmaydi.
- [ ] PDF page count slide_count’ga teng, har sahifa landscape 16:9, bir slayd = bir sahifa.
- [ ] PDF font embed/fallback, selectable text, print background, metadata va integrity testlaridan o‘tadi.
- [ ] Order faqat ikkala format ham eksport, QA va delivery’dan o‘tganda completed bo‘ladi.
- [ ] PPTX va PDF metadata hamda filename sanitization qilinadi.
- [ ] Temporary fayllar job yakunida tozalanadi.
- [ ] Renderer timeout/memory/concurrency limit qo‘llanadi.

**Qabul mezoni:** 10, 17 va 25 slaydli deck’lar PPTX va PDF’da to‘g‘ri ko‘rinadi; ikkala fayl ochiladi; PDF page count slide count’ga teng; geometriya 16:9; preview parity saqlanadi.

### 8-bosqich — Quality Control va automatic repair

- [ ] Content QA, layout QA, render QA va file integrity QA yagona final gate’ga ulanadi.
- [ ] Overflow, clipping, overlap, blank slide, missing image/font aniqlanadi.
- [ ] Safe text-fit repair ishlaydi.
- [ ] Structural error bo‘lsa delivery bloklanadi.
- [ ] Har deck uchun QA report saqlanadi.
- [ ] Visual Quality Scoring har slayd va deck uchun 0–100 izohlanadigan score beradi.
- [ ] Ball mezonlari, threshold, scoring version va eng past baholangan slaydlar order detail’da saqlanadi.
- [ ] Golden test deck’lar bilan vizual regression bajariladi.
- [ ] Har bir theme va barcha slide count 10–25 uchun test matritsasi ishlaydi.

**Qabul mezoni:** corrupted yoki sifatsiz fayl yuborilmaydi; non-critical warning’lar kuzatiladi; final file validation o‘tadi.

### 9-bosqich — Mini App, bot va admin panel integratsiyasi

- [ ] Mini App API’lar haqiqiy DB/order/payment/template bilan ulanadi.
- [ ] Telegram initData tekshiruvi production’da ishlaydi.
- [ ] Dizayn katalogi, preview va selected state to‘liq ishlaydi.
- [ ] Topic, author/group, slide count va price backend’da tekshiriladi.
- [ ] Balans ko‘rish/to‘ldirish, order history va support ishlaydi.
- [ ] Admin panel overview/orders/users/payments/templates/system/support sahifalari ishlaydi.
- [ ] Admin preview’da barcha slaydlarni ko‘ra oladi va zarur slaydni alohida qayta yaratadi.
- [ ] Business Intelligence dashboard daromad, tannarx, marja, mashhur template va xatoliklarni ko‘rsatadi.
- [ ] Admin-only elementlar server-side permission bilan himoyalanadi.
- [ ] Barcha tugma va callback’lar uchun integration test bor.
- [ ] Mobil Android Telegram ichida real qurilmada tekshiriladi.

**Qabul mezoni:** foydalanuvchi va admin uchun barcha ko‘rinadigan funksiyalar ishlaydi; noto‘g‘ri auth, bo‘sh ekran va inert tugma qolmaydi.

### 10-bosqich — durable queue, retry va arxiv

- [ ] Generation job’lar DB queue’da saqlanadi.
- [ ] Server restart bo‘lsa processing job’lar recovery qilinadi.
- [ ] Retry attempts va next retry time saqlanadi.
- [ ] AI generation, render, quality, archive va Telegram delivery status’lari alohida yuritiladi.
- [ ] Telegram sendDocument xatosi bo‘lsa tayyor fayl yo‘qolmaydi.
- [ ] Delivery retry faylni qayta yaratmasdan arxivdagi tayyor faylni yuboradi.
- [ ] Failed order user-facing retry tugmasiga ega bo‘ladi.
- [ ] Bir order qayta uringanda duplicate charge bo‘lmaydi.
- [ ] Archive metadata, file hash va Telegram file_id saqlanadi.
- [ ] Har bir preview/regenerate/final versiya tarixi saqlanadi.
- [ ] Order cost va quality metrics yakuniy status bilan birga persist qilinadi.

**Qabul mezoni:** worker crash, Telegram API timeout, Gemini quota va delivery failure testlarida buyurtma yo‘qolmaydi; user pulini ikki marta yo‘qotmaydi.

### 11-bosqich — deploy va production monitoring

- [ ] Alwaysdata uchun bitta WSGI entrypoint va bitta webhook URL belgilanadi.
- [ ] Polling process production’da o‘chiriladi.
- [ ] `WEBHOOK_URL`, webhook secret va APP_SECRET_KEY config’dan olinadi.
- [ ] GitHub Actions’da compile, unit, integration, Mini App JS check, PPTX va PDF render/export smoke test ishlaydi.
- [ ] Deploy oldidan backup olinadi.
- [ ] Deploy’dan keyin health endpoint tekshiriladi.
- [ ] Telegram webhook info/status tekshiriladi.
- [ ] Test muvaffaqiyatsiz bo‘lsa deploy to‘xtaydi.
- [ ] Rollback uchun oxirgi stable commit va DB backup mavjud bo‘ladi.
- [ ] `SSH_PRIVATE_KEY` GitHub secret nomi saqlanadi.
- [ ] Log rotation, disk usage va queue monitoring yoqiladi.

**Qabul mezoni:** deploy avtomatik, tekshiriladigan va rollback qilinadigan bo‘ladi; 502/503 va polling conflict qaytalanmaydi.

### 12-bosqich — to‘liq end-to-end va tijoriy ishga tushirish

Quyidagi ssenariylar real Telegram test akkauntlari bilan bajarilsin:

- [ ] Yangi foydalanuvchi /start va Mini App’ni ochadi.
- [ ] Template tanlaydi, preview ko‘radi.
- [ ] 10 slaydli buyurtma beradi.
- [ ] 11, 12, 13 ... 25 slaydli buyurtmalar ham alohida sinovdan o‘tadi.
- [ ] Balans yetarli bo‘lsa bir marta debit bo‘ladi.
- [ ] Balans yetarli bo‘lmasa top-up oqimi ochiladi.
- [ ] Admin chekni tasdiqlaydi va balans bir marta to‘ldiriladi.
- [ ] Noto‘g‘ri chek rad etiladi va sabab foydalanuvchiga yuboriladi.
- [ ] Gemini muvaffaqiyatli javob beradi.
- [ ] Gemini quota/503/timeout simulyatsiya qilinadi.
- [ ] Layout planner turli layout tanlaydi va takrorlanishni cheklaydi.
- [ ] HTML render va PPTX export tugaydi.
- [ ] Quality gate o‘tadi.
- [ ] PPTX va PDF Telegram’ga yuboriladi; ikkalasi yuborilmaguncha order completed bo‘lmaydi.
- [ ] Telegram delivery failure’dan keyin retry ishlaydi.
- [ ] Generation failure’da retry/refund qoidasi to‘g‘ri ishlaydi.
- [ ] Admin panel order, payment va user balansini to‘g‘ri ko‘rsatadi.
- [ ] Preview’da slaydlarni ko‘rish va bitta slaydni qayta yaratish sinovdan o‘tadi.
- [ ] Visual Quality Score va BI ko‘rsatkichlari test order’lar bilan qo‘lda solishtiriladi.
- [ ] Research manbalari va bibliografiya tekshiriladi; uydirma citation yo‘qligi tasdiqlanadi.
- [ ] Server restart’dan keyin order/queue tiklanadi.
- [ ] Backup’dan DB restore qilinadi.

**Qabul mezoni:** barcha critical E2E testlar muvaffaqiyatli. Faqat shundan keyin bot pullik trafik uchun ochiladi.

---

## 10. Release uchun majburiy test matritsasi

### 10.1. Slide count

Barcha butun sonlar sinovdan o‘tsin:

`10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25`

Har birida:
- kontent soni to‘g‘ri;
- layout plan soni to‘g‘ri;
- HTML render soni to‘g‘ri;
- PPTX slide count to‘g‘ri;
- bo‘sh yoki takroriy slayd yo‘q.

### 10.2. Mavzu turlari

Kamida quyidagilar sinovdan o‘tsin:

- tarixiy mavzu — timeline;
- ikki tushunchani solishtirish — comparison;
- jarayon/algoritm — process;
- raqamli ma’lumot — chart/table;
- biologiya/geografiya — image/story;
- dasturlash — code/architecture;
- iqtisod — statistik va taqqoslash;
- adabiyot — quote faqat manbasi bor bo‘lsa;
- umumiy nazariy mavzu — text/image/split layout.

### 10.3. Xatolik ssenariylari

- Gemini 429/503/504.
- Gemini invalid JSON.
- Rasm provider timeout.
- Chromium crash/timeout.
- Disk full yoki temporary file error.
- Telegram sendDocument error.
- Duplicate callback/payment approval.
- Concurrent user orders.
- Webhook duplicate update.
- Worker restart during generation.
- Database locked.
- Invalid template package.
- Unauthorized admin API call.

---

## 11. Performance, xarajat va foyda nazorati

- Har order uchun generation time, render time, total time, Gemini request count va image provider count o‘lchansin.
- Har order uchun revenue, refund, AI/research/image xarajati, hisoblangan infra xarajati, tannarx va gross margin qayd etilsin.
- Template popularity, mavzu kategoriyasi, failure stage, retry success va qaytgan foydalanuvchi statistikasi dashboard’da ko‘rsatilsin.
- Har bir metrika haqiqiy yoki taxminiy ekanini ko‘rsatsin; xarajat formulasi va narx snapshot’i version bilan saqlansin.
- Bir vaqtning o‘zida ishlaydigan generation soni admin sozlamasidan boshqarilsin.
- Har bir deck uchun image generation default 0–2; faqat haqiqatan kerakli slaydlarga ishlatilsin.
- HTML/CSS template’lar optimallashtirilsin; bir xil asset qayta yuklanmasin.
- Cache faqat version/hash bilan invalidation qilinsin.
- Foydalanuvchi narxi admin paneldan o‘zgartiriladi; frontend narxni hisoblamaydi.
- Har order’da real cost va revenue qayd qilinadi.
- Bepul taqdimot limiti va referral reward abuse’dan himoyalansin.
- Birinchi release’da keraksiz pullik servislar qo‘shilmasin. Avval mavjud Gemini quota, Alwaysdata imkoniyati va cache’dan foydalanib, real cost o‘lchansin.
- Minimal foydali monitoring: muvaffaqiyatli order foizi, failed order foizi, o‘rtacha generation vaqti, bir deck cost, refund, active users, repeat purchase.

---

## 12. Ishga tushirishdan oldingi final checklist

Quyidagi bandlardan bittasi ham bajarilmagan bo‘lsa, release “tayyor” deb belgilanmaydi.

### Kod va arxitektura
- [ ] Bitta canonical entrypoint.
- [ ] Bitta database schema va migration tizimi.
- [ ] HTML/CSS template catalog production’da ishlaydi.
- [ ] Dynamic layout reuse va variant rotation ishlaydi.
- [ ] AI content pipeline 10–25 diapazonini to‘liq qo‘llaydi.
- [ ] PPTX va PDF bir xil canonical HTML/CSS render’dan alohida eksport qilinadi; PDF PPTX’dan konvertatsiya qilinmaydi.
- [ ] PDF print CSS: 16:9 landscape, zero margin, background graphics, header/footer off, bir slayd = bir sahifa.
- [ ] PDF’da font fallback/embed, searchable text, metadata, page dimensions, page count va integrity tekshiriladi.
- [ ] Quality Control delivery’dan oldin ishlaydi.
- [ ] Intelligent Slide Designer vizual balans, matn zichligi va rasm joylashuvini tekshiradi.
- [ ] Visual Quality Scoring har bir slaydga izohlanadigan score beradi.
- [ ] Smart Content Research tekshiriladigan manbalar va haqiqiy bibliografiya yaratadi.
- [ ] Presentation Preview va alohida slaydni qayta yaratish ishlaydi.
- [ ] Business Intelligence order tannarxi, tushum, marja, template popularity va xatoliklarni hisoblaydi.

### Pul va buyurtma
- [ ] Narx backend’da hisoblanadi.
- [ ] Balans transaction bilan yechiladi.
- [ ] Manual payment approval bir marta kredit beradi.
- [ ] Retry’da qayta pul yechilmaydi.
- [ ] Failure refund/retry siyosati sinovdan o‘tgan.
- [ ] Admin action audit log’da.

### Telegram va UI
- [ ] Mini App auth validatsiyasi.
- [ ] User/Admin permission checks.
- [ ] Barcha tugmalar ishlaydi.
- [ ] Android Telegram’da real tekshiruv.
- [ ] PPTX va PDF ikkalasi bot orqali yetkaziladi; ikkalasi muvaffaqiyatli yuborilmaguncha order completed bo‘lmaydi.
- [ ] Support va error messaging ishlaydi.

### Sifat va xavfsizlik
- [ ] Unit/integration testlar o‘tgan.
- [ ] 10–25 slide count testlari o‘tgan.
- [ ] Render regression o‘tgan.
- [ ] PPTX va PDF integrity o‘tgan; PDF page count slide count’ga teng.
- [ ] Secrets GitHub’da yo‘q.
- [ ] Backup va restore sinovdan o‘tgan.
- [ ] Webhook/polling conflict yo‘q.

### Tijoriy release
- [ ] Kamida 5–10 ta real test buyurtma muvaffaqiyatli yakunlangan.
- [ ] Kamida bir nechta turli template va mavzu sinovdan o‘tgan.
- [ ] Foydalanuvchi olgan PPTX va PDF ikkalasi qo‘lda ko‘rilgan.
- [ ] Narx va xarajatlar solishtirilgan.
- [ ] Admin failed order’ni tiklay oladi.
- [ ] Production monitoring va rollback tayyor.

---

## 13. Yakuniy texnik qarorlar

1. **HTML/CSS — yagona production dizayn manbasi.**
2. **PPTX va PDF — HTML/CSS render’dan eksport qilinadigan birinchi tijoriy release natijalari.**
3. PPTX/POTX import faqat HTML/CSS layout yaratish uchun yordamchi manba; runtime template emas.
4. AI har slaydga layoutni semantik moslik, kontent sig‘imi va vizual balans bo‘yicha tanlaydi.
5. Layout reuse ruxsat etiladi, lekin takrorlanish nazorat qilinadi.
6. 10–25 slayd oralig‘idagi barcha butun sonlar qo‘llab-quvvatlanadi.
7. Birinchi release’da image-based PPTX va HTML/CSS’dan olingan PDF taqdim etiladi; editable PPTX keyingi bosqich bo‘lishi mumkin.
8. Billing va order status DB transaction/idempotency bilan himoyalanadi.
9. Production’da bitta webhook runtime ishlaydi; polling bilan parallel ishlamaydi.
10. Gamma feature branch’lari bevosita merge qilinmaydi; tekshirilgan kod integration branch’da birlashtiriladi.
11. Har bosqich test va QA bilan yopiladi.
12. “Mukammal” degan subyektiv baho o‘rniga yuqoridagi acceptance criteria va release checklist asosida tayyorlik belgilanadi.
13. Har bir slayd layout tanlashdan keyin Intelligent Slide Designer orqali kompozitsiya, matn zichligi va rasm joylashuvi bo‘yicha optimallashtiriladi.
14. Smart Content Research faqat tekshiriladigan manbalarni bibliografiyaga kiritadi; citation uydirilmaydi.
15. Visual Quality Scoring slayd va deck sifatini izohlanadigan 0–100 baho bilan kuzatadi; kritik QA xatolarini score bekor qilmaydi.
16. Presentation Preview birinchi release’da ko‘rish va per-slide regenerate’ni ta’minlaydi; to‘liq qo‘lda editor keyingi versiyaga qoldirilishi mumkin.
17. Business Intelligence har bir order’ning real/taxminiy tannarxi, tushumi, marjasi, template talabi va xatoliklarini admin’ga ko‘rsatadi.

---

## 14. Dasturchi/AI agent uchun bajarish buyrug‘i

Ushbu hujjatni loyiha uchun yagona texnik yo‘riqnoma sifatida qabul qil.

- Avval 0-bosqich audit va backup’ni bajar.
- Keyin 1-bosqichdan boshlab ketma-ket ishlagin.
- Har bosqich tugagach: o‘zgargan fayllar, arxitektura qarori, bajarilgan testlar, test natijalari, qolgan muammolar va commit SHA’ni hisobot qil.
- Testdan o‘tmagan kodni keyingi bosqichga ko‘chirma.
- Production ma’lumotlarini o‘chirma va production deploy’ni foydalanuvchi roziligisiz bajarma.
- Feature branch’larni ko‘r-ko‘rona merge qilma.
- Dizayn asset’larini sababsiz almashtirma.
- HTML/CSS template’larni PPTX template bilan almashtirma.
- Birinchi tijoriy release uchun HTML/CSS manbadan PPTX va PDF eksportini birgalikda yakunla; ulardan biri ishlamasa release acceptance bajarilmagan.
- Ishni tugatdim deyishdan oldin 12-bosqich E2E va final checklist’ni to‘liq yop.

**Yakuniy natija:** Tez Slayd HTML/CSS manbadan 10–25 slaydli PPTX va PDF’ni birgalikda yaratadigan, balans/to‘lovni boshqaradigan, template importini qo‘llaydigan va xatolardan tiklanadigan professional xizmat bo‘lishi kerak.

---

## 15. 2026-12-03: Production webhook 502 incidenti — post-fix audit

Ushbu bo‘lim 2026-12-03 kuni Alwaysdata server terminalidan olingan haqiqiy natijalar asosida qo‘shildi. U yuqoridagi umumiy webhook talablarini aniq production holatiga bog‘laydi.

### 15.1. Tekshiruvda tasdiqlangan holat

`main` branch qayta tekshirilganda quyidagi holat tasdiqlandi:

- `webhook_app.py` va `wsgi.py` `main` ichida mavjud.
- `wsgi.py` `webhook_app.app` obyektini olib, `register_miniapp_routes(app)` orqali Mini App route’larini ulaydi va `application = app` eksport qiladi.
- `webhook_app.py` SQLite asosidagi `webhook_updates` queue yaratadi, legacy jadvalni saqlab migratsiya qiladi, duplicate `update_id` ni unique constraint bilan cheklaydi va restart vaqtida `processing` yozuvlarni `pending` holatiga qaytaradi.
- Webhook runtime Mini App-only router’ni ulaydi va Telegram chat menyusiga native Mini App tugmasini o‘rnatadi.
- Deploy run #509 (`47003786305`) `completed/success` holatida. Deploy workflow dependency o‘rnatish, compile, WSGI import va mavjud unittest’larni bajaradi.

Shu sabab oldingi “serverda webhook fayllari yo‘q” va “502 hozir ham davom etmoqda” degan xulosalar tarixiy incident sifatida qaraladi, hozirgi tasdiqlangan holat sifatida emas. Ayni auditda Alwaysdata serveriga mustaqil SSH yoki HTTP orqali jonli tekshiruv o‘tkazilmagan; `/health`, Telegram `getWebhookInfo`, panel WSGI sozlamasi, DB backup va real Mini App order hali alohida smoke-test bilan tasdiqlanishi kerak.

### 15.2. Majburiy arxitektura qarori: faqat Webhook + WSGI

Production’da bot **bitta usulda — Telegram Webhook orqali** ishlaydi. Alwaysdata Python WSGI ilovasi HTTP update’larni qabul qiladi; aiogram Dispatcher shu update’larni qayta ishlaydi.

Ishlash zanjiri:

```text
Telegram
   |
   | HTTPS POST /telegram/webhook
   v
Alwaysdata HTTPS / WSGI
   |
   v
wsgi.py : application
   |
   v
webhook_app.py : Flask app
   |
   +--> Secret token tekshiruvi
   |
   +--> Update'ni durable SQLite queue'ga yozish
   |
   +--> HTTP 200 (faqat queue'ga yozilgandan keyin)
   |
   v
Aiogram Dispatcher / yagona bot runtime
   |
   v
Bot handlerlari -> buyurtma -> AI/research -> HTML/CSS render -> { PPTX + PDF } -> QA -> arxiv -> Telegram
```

Qat’iy taqiqlar:

- Production’da `python main_bot.py` bilan polling ishga tushirilmasin.
- Production’da `python -m src.main` yoki boshqa polling entrypoint ishga tushirilmasin.
- Webhook va polling bir vaqtda ishlamasin. Aks holda Telegram `409 Conflict` va update’larning ikki marta qayta ishlanishi yuz berishi mumkin.
- Ikkinchi bot process’i yoki qo‘lda doimiy ishlatiladigan terminal session yaratilmasin.
- WSGI ilova o‘rniga oddiy Flask development serveri production’da ishlatilmasin.

### 15.3. Alwaysdata konfiguratsiyasi

Production sayt quyidagi WSGI sozlamasiga ega bo‘lishi shart:

| Sozlama | Qiymat |
|---|---|
| Sayt turi | Python WSGI |
| Application path | `/home/tez-slayd-bot/app/wsgi.py` |
| Callable | `application` |
| Health endpoint | `https://tez-slayd-bot.alwaysdata.net/health` |
| Telegram webhook endpoint | `https://tez-slayd-bot.alwaysdata.net/telegram/webhook` |
| WSGI worker/process | Dastlab bitta process/worker |

`wsgi.py` quyidagi obyektni eksport qilishi kerak: `application = app`. U `webhook_app.py` dagi Flask ilovasiga ulanadi. WSGI sayt sozlamasini GitHub commit’i avtomatik o‘zgartirmaydi; Alwaysdata panelidagi Application path va callable qiymatlari alohida tekshiriladi.

### 15.4. Hozirgi runtime bo‘yicha xavfsizlik va integratsiya talablari

PR #19 ochiq qolgan, ammo uning webhook implementatsiyasining asosiy qismi keyingi `main` commitlari orqali allaqachon olib kirilgan. Uni yana merge qilish kerak emas. Hozirgi `main` runtime uchun quyidagi audit bandlari bajarilsin:

1. `webhook_app.py` ning importlari va routerlari yakuniy tanlangan bot arxitekturasi bilan moslashtirilsin. Hozirgi PR `main_bot.py` dagi `basic_router`, `presentation_router`, `admin_router` ga tayanadi. Agar production’da Gamma modullari tanlansa, webhook Dispatcher aynan shu canonical routerlarni ulashi shart; eski va yangi handlerlar ikki marta ulanmasin.
2. Hozirgi `webhook_app.py` dagi `@app.before_request` `_ensure_runtime()` ni barcha route’lardan oldin chaqiradi. Shu sabab noto‘g‘ri secretli webhook yoki oddiy HTTP request ham runtime startup’ni trigger qilishi mumkin. Bu xatti-harakatni alohida tekshirib, faqat kerakli route’lar runtime’ni ishga tushiradigan qilib cheklash kerak.
3. WSGI serverning haqiqiy worker/thread modelida event loop va background queue worker barqaror ishlashi sinovdan o‘tkazilsin. Dastlab bitta process/worker ishlatilsin; ko‘p workerga o‘tish alohida arxitektura va test talab qiladi.
4. SQLite queue’da update ID unique bo‘lsin; update Telegram’ga HTTP 200 qaytarishdan oldin durable saqlansin. Restart’dan keyin processing holatidagi yozuvlar tiklansin.
5. Queue at-least-once ishlashi mumkin. Shuning uchun order yaratish, balans yechish, refund, chek tasdiqlash va fayl yuborish kabi biznes amallari alohida idempotency kalitlari va DB transaction bilan himoyalansin.
6. FSM hozir `MemoryStorage` da. WSGI restart yoki worker almashganda suhbat holatlari yo‘qoladi; persistent FSM storage yoki DB-backed state/order flow hali bajarilishi kerak.
7. `/health` faqat Flask javob berayotganini emas, bot runtime, DB va queue holatini ham xavfsiz ko‘rsatsin. Secret, bot token yoki foydalanuvchi ma’lumotlari health response/log’ga chiqmasin.
8. CI’da compile, unit test, webhook auth test, duplicate update test, queue recovery test, dispatcher integration test va WSGI import test muvaffaqiyatli o‘tsin. Faqat test yozilgani yetarli emas — GitHub Actions natijasi muvaffaqiyatli bo‘lishi shart.
9. `BOT_TOKEN`, `GEMINI_API_KEY`, `ADMIN_ID` va boshqa maxfiy qiymatlar faqat serverdagi `.env`/GitHub Secrets’da saqlansin. `.env` GitHub’ga yuborilmasin.
10. PR #19 ni yana merge qilish kerak emas: uning asosiy runtime kodi keyingi commitlar bilan `main`ga kirgan. PR #19 ochiq qolgan stale PR sifatida qayd etilsin; uning branch’i alohida integratsiya manbasi sifatida ishlatilmasin.

### 15.5. Deploy va tekshirish ketma-ketligi

Joriy holat: webhook/WSGI kodlari `main`da, deploy run #509 muvaffaqiyatli bo‘lgan. PR #30 orqali Mini App generator argument xatosi tuzatildi; PR testlari va main CI muvaffaqiyatli, yangi deploy natijasi hali kutilmoqda.

Keyingi tekshiruv tartibi:

1. GitHub Actions `Tests` va `Deploy to Alwaysdata` run’lari aynan joriy `main` SHA’da muvaffaqiyatli tugaganini tasdiqlash.
2. Alwaysdata panelida Python WSGI Application path `/home/tez-slayd-bot/app/wsgi.py`, callable `application` ekanini tasdiqlash.
3. `/health` HTTP 200 va `ok=true` qaytarishini tashqi HTTP so‘rov bilan tekshirish. Ushbu auditda bu jonli so‘rov hali bajarilmagan.
4. Telegram webhook holatini tokenni oshkor qilmasdan tekshirish: URL to‘g‘ri, pending update soni kamaymoqda, oxirgi webhook xatosi yo‘q.
5. Telegram test akkauntida `/start`, native Mini App menu, authenticated profile, test buyurtma, balans yechimi, AI generation va PPTX delivery oqimini sinash.
6. Gemini xatosi, Telegram delivery xatosi va WSGI restart holatlarida refund/retry va queue tiklanishini tekshirish.
7. Production DB backup mavjudligi va restore sinovini tasdiqlash.
8. Xatolik bo‘lsa rollback qilish; foydalanuvchi ma’lumotlari va balans yozuvlarini o‘chirmaslik.

### 15.6. Yangi critical release checklist

- [ ] `main` ichida `webhook_app.py` mavjud.
- [ ] `main` ichida `wsgi.py` mavjud va `application` obyektini eksport qiladi.
- [ ] WSGI ilova to‘g‘ri canonical Dispatcher/routerlarni ulaydi.
- [ ] Polling entrypoint production’da ishga tushmaydi.
- [ ] Telegram webhook URL to‘g‘ri endpoint’ga o‘rnatilgan.
- [ ] Secret token tekshiruvi ishlaydi; noto‘g‘ri secret 403 oladi.
- [ ] Update durable queue’ga yozilmasdan Telegram’ga 200 qaytarilmaydi.
- [ ] Duplicate update biznes amallarini takrorlamaydi.
- [ ] WSGI restart’dan keyin runtime va queue tiklanadi.
- [ ] Persistent FSM yoki restart-safe suhbat/buyurtma oqimi bor.
- [ ] CI va integration testlar muvaffaqiyatli.
- [ ] Alwaysdata Python WSGI path/callable to‘g‘ri.
- [ ] `/health` HTTP 200 va `ok=true`.
- [ ] Telegram `/start` ga javob beradi.
- [ ] Pending update’lar qayta ishlanadi va Telegram’dagi oxirgi webhook xatosi yo‘q.
- [ ] Haqiqiy test buyurtmasi PPTX va PDF ikkalasi yuborilgandan keyingina yakunlanadi.

**Release blokeri:** ushbu bo‘limdagi barcha critical bandlar yopilmaguncha Tez Slayd production’da ishlayapti yoki pul ishlashga tayyor deb e’lon qilinmasin. Hozirgi tekshiruv holatida server main bilan sinxron, ammo webhook fayllari yo‘q; demak, webhook deploy va real Telegram smoke-test hali bajarilmagan.



---

## 16. Tijoriy funksiyalar va biznes qoidalari — majburiy talablar

Ushbu bo‘lim mahsulotning foydalanuvchi, admin, to‘lov va monetizatsiya talablarini bir ma’noli qiladi. Mukofot miqdori yoki tarif kabi biznes qiymatlari kodga qattiq yozilmaydi: ular admin boshqaradigan versiyalangan konfiguratsiyada saqlanadi.

### 16.1. Birinchi foydalanish va buyurtma oqimi

1. `/start` foydalanuvchini ro‘yxatdan o‘tkazadi yoki profilini yangilaydi; `telegram_id` yagona identifikator bo‘ladi.
2. Foydalanuvchi bot menyusidagi **Tez Slayd** Mini App tugmasini bosadi; Telegram WebApp `initData` serverda tekshiriladi.
3. Taqdimot yaratish, balansni ko‘rish, to‘ldirish summasi/payment so‘rovini yaratish, buyurtmalar, preview va support Mini App’da bajariladi. Bot chatida taqdimot yaratish uchun alohida dialog yoki `/create` oqimi bo‘lmaydi. Chek rasmi bot chatida qabul qilinadi; admin uni Admin Mini App’da ko‘rib chiqadi.
4. **Birinchi qadam — mavzu:** foydalanuvchi avval mavzuni kiritadi. Dizayn yoki slayd soni undan oldin so‘ralmaydi.
5. **Ikkinchi qadam — slayd soni:** foydalanuvchi 10–25 oralig‘idagi istalgan butun qiymatni tanlaydi.
6. **Uchinchi qadam — dizayn:** foydalanuvchi HTML/CSS katalogidan dizaynni preview qilib tanlaydi.
7. Muallif/guruh maydonlari ixtiyoriy; dizayn tanlangandan keyin so‘ralishi yoki o‘tkazib yuborilishi mumkin.
8. Backend `topic`, `slide_count`, template version va tarif asosida quote yaratadi; quote PPTX + PDF ikkalasini o‘z ichiga oladi.
9. Balans yetarli bo‘lsa order va debit atomik transaction’da yaratiladi; aks holda foydalanuvchi Mini App ichidagi Balans/To‘ldirish sahifasiga yo‘naltiriladi. Yetarli balans bo‘lmasa order boshlanmaydi va pul yechilmaydi.
10. Buyurtma holati Mini App’da bosqichma-bosqich ko‘rsatiladi; maxfiy texnik ma’lumot foydalanuvchiga chiqmaydi.
11. Bitta HTML/CSS manbadan PPTX va PDF alohida eksport qilinadi; integrity, 16:9 geometriya va teng slide/page count tekshiriladi.
12. Ikkala eksport va QA muvaffaqiyatli bo‘lgandagina order completed bo‘ladi; ikkala fayl Telegram orqali yuboriladi va arxivlanadi.
13. Har bir fayl hash’i, template version, quote snapshot, status va delivery vaqti saqlanadi.

### 16.2. Balans, manual to‘lov va ledger

- Asosiy to‘lov modeli — UZS ichki balans + admin tomonidan qo‘lda tasdiqlanadigan to‘ldirish.
- Minimal to‘ldirish summasi 5 000 so‘m; maksimal summa mahsulot egasi tomonidan cheklanmagan, ammo fraud/risk monitoring va payment review qoidalari amal qiladi.
- Foydalanuvchi summani Mini App’da kiritadi; tizim unikal payment ID va amaldagi to‘lov rekvizitlarini ko‘rsatadi.
- Mini App’dagi chek yuborish amali bot chatini payment ID bilan ochadi. Foydalanuvchi chek rasmini bot chatiga yuboradi; bot Telegram `file_id` ni payment’ga bog‘laydi.
- Receipt yuborilishi balans to‘ldirildi degani emas. Status `pending_review` bo‘ladi.
- Payment faqat vakolatli admin tasdiqlagandan keyin ledger’ga bir marta credit yozadi. Bir nechta admin bo‘lsa, birinchi muvaffaqiyatli tasdiqlash yakuniy; qolgan approve urinishlari idempotent rad etiladi.
- Rad etishda admin sabab kiritadi; sabab foydalanuvchiga yuboriladi.
- Receipt shaxsiy ma’lumot bo‘lishi mumkin: ruxsat cheklanadi, loglarda to‘liq receipt saqlanmaydi, retention muddati belgilanadi.
- Balansni ko‘rish, summa/payment so‘rovini yaratish faqat Mini App ichidagi **Balans** bo‘limida bajariladi. Bot chatida summa yoki balans boshqaruvi yo‘q; chat faqat payment ID bilan bog‘langan chek rasmini qabul qiladi.
- Balans yetarli bo‘lmaganda foydalanuvchi har bir order uchun alohida karta to‘lovi qilmaydi; avval umumiy balansini to‘ldiradi.
- Telegram Stars birinchi release’da ishlatilmaydi.
- Click/Payme yoki boshqa avtomatik provayder faqat alohida tasdiqlangan keyingi bosqichda qo‘shiladi.
- Wallet ledger immutable bo‘ladi. Tuzatishlar eski yozuvni o‘chirmaydi; adjustment entry va audit reason yozadi.

### 16.3. Tarif, narx quote va chegirma

- Narx faqat backend’da hisoblanadi; frontend faqat server qaytargan quote’ni ko‘rsatadi.
- Tarif konfiguratsiyasi output format, slide_count interval, template category, subscription status, discount/promo, user segment va vaqt oralig‘ini ifodalashi mumkin.
- Tarixiy narx takliflari bir-biriga to‘liq mos emas: oddiy 10 slayd 4 000 so‘m, template bilan 10 slayd 5 000 so‘m, qo‘shimcha slayd 500 so‘m; boshqa taklifda PPTX 8–20 slayd 5 000–10 000 so‘m, HTML/CSS 8–20 slayd 4 000–8 000 so‘m ko‘rsatilgan. Ular production’da avtomatik qo‘llanmasin. Loyiha egasi launch tarifini tasdiqlaydi va admin panelda yagona versiyalangan price table kiritadi.
- 10–25 slayd diapazonining har bir qiymati uchun narx oldindan belgilanadi; 20 dan yuqori slaydlar narxi taxmin qilinmaydi.
- Tarif o‘zgarganda oldingi order’larning price snapshot’i o‘zgarmaydi.
- Promo/chegirma order yaratilishidan oldin backend’da validatsiya qilinadi; per-user/per-order foydalanish limiti nazorat qilinadi.
- Refund, discount, bonus va manual adjustment alohida ledger reason bilan yuritiladi.

### 16.4. Obuna va bepul sinov

- Obuna plan’lari admin panelda boshqariladi: nomi, narxi, amal qilish muddati, taqdimot/slide quota, ishlatilgan quota va status.
- 25 000 so‘mga 10 ta taqdimot paketi tarixiy taklif sifatida qayd etilgan; launch’da yoqilishidan oldin loyiha egasi tasdiqlaydi.
- Subscription quota faqat order muvaffaqiyatli yaratilayotgan transaction ichida bir marta kamayadi.
- Expired, canceled, suspended yoki quota tugagan obuna order’ga chegirma bermaydi.
- Bepul sinov yoki bitta bepul slayd/taqdimot faqat admin sozlamasida aniq belgilansa yoqiladi. “Bepul slayd” va “bepul taqdimot” aralashtirilmaydi.
- Free quota bir user’ga belgilangan shart bo‘yicha beriladi; qayta ro‘yxatdan o‘tish, self-invite va ko‘p akkaunt abuse’iga qarshi rate limit va risk tekshiruvlari bo‘ladi.
- Bepul limitdan foydalanish ham order, quota ledger va audit log’da qayd etiladi.

### 16.5. Referral / taklif tizimi

Referral birinchi release’da yoqilishi shart bo‘lmasa ham, arxitektura va DB uni keyinchalik xavfsiz yoqishga tayyor bo‘lsin. Admin panelda feature flag bilan boshqarilsin.

1. Har foydalanuvchiga o‘zgarmas, taxmin qilib topib bo‘lmaydigan referral code va Telegram deep-link beriladi.
2. Taklif havolasi orqali birinchi marta kirgan yangi foydalanuvchining inviter’i bir marta bog‘lanadi; mavjud foydalanuvchining inviter’i keyin almashtirilmaydi.
3. Self-invite, takroriy claim, bot/fraud trafik va shubhali signallar abuse tekshiruviga tushadi.
4. Referral reward miqdori, reward turi (UZS balans yoki quota), inviter/invitee shartlari, kutish muddati va maksimal mukofot soni admin sozlamasida belgilanadi; tasdiqlanmagan summa uydirilmaydi.
5. Mukofot faqat qualifying event’dan keyin beriladi. Tavsiya etilgan event — yangi foydalanuvchi verifikatsiya qilinib, birinchi pullik order’ni muvaffaqiyatli yakunlaganidan keyin; launch config’da egasi tasdiqlaydi.
6. Referral reward pending bo‘lishi va refund/fraud tekshiruvidan keyingina spendable balansga o‘tishi mumkin.
7. Har reward uchun unique idempotency key, inviter_id, invitee_id, campaign_id, qualifying_order_id, amount, status va timestamp saqlanadi.
8. Referral statistikasi: takliflar, ro‘yxatdan o‘tganlar, qualifying conversion, pending/approved/rejected reward va fraud flag.
9. Admin reward’ni qo‘lda o‘zgartirsa sabab va actor audit log’ga yoziladi.
10. Referral o‘chirilganda oldingi mukofotlar va tarix yo‘qolmaydi.

### 16.6. Promo-kod va kampaniya

- Promo code, start/end, umumiy redemption limit, per-user limit, chegirma turi (fixed/percent/quota), maksimal chegirma, mos order shartlari va statusga ega bo‘ladi.
- Promo order quote’da tekshiriladi va redemption order transaction bilan atomik qayd qilinadi.
- Promo’ni parallel order’larda ishlatish limitni buzmasligi kerak.
- Admin promo yaratish, vaqtincha o‘chirish, yakunlash va statistikani ko‘rish huquqiga ega; har o‘zgarish audit qilinadi.

### 16.7. Support va foydalanuvchi murojaatlari

- Bot va Mini App’da Support tugmasi bo‘ladi.
- User murojaati ticket ID, user ID, category, message, attachment reference, status, created_at va assigned_admin bilan saqlanadi.
- Admin javobi aynan tegishli ticket’ga bog‘lanadi va Telegram orqali foydalanuvchiga yuboriladi.
- Ticket statuslari: open, in_progress, waiting_user, resolved, closed.
- Foydalanuvchi faqat o‘z ticket tarixini ko‘radi.
- Failed order support ticket’iga order ID va xavfsiz error code biriktiriladi; token, stack trace va server path ko‘rsatilmaydi.

### 16.8. Admin rollari va boshqaruv

- Birinchi admin ADMIN_ID orqali bootstrap qilinadi; keyingi adminlar faqat vakolatli admin tomonidan qo‘shiladi.
- Role’lar kamida owner/superadmin, admin, finance, support, template_manager va read_only kabi permission’lar bilan ajratilishi mumkin.
- Admin qo‘shish/o‘chirish, role o‘zgartirish va vakolat berish audit log’da qayd etiladi.
- Payment approve/reject faqat finance yoki owner vakolatida; template publish faqat template_manager yoki owner vakolatida.
- Admin request funksiyasi yoqilsa, request pending bo‘ladi; vakolatli admin accept/reject qiladi, reject sababi arizachiga yuboriladi.
- Admin kanallari optional config bo‘ladi. Kanalga xabar yuborish ishlamasa asosiy order/payment jarayoni to‘xtamasin.
- Admin panel: Overview, Orders, Users, Payments, Templates, Subscriptions, Referrals, Promos, Support, System, Audit.
- Admin API har bir request’da server-side permission tekshiradi; UI’da tugmani yashirishning o‘zi xavfsizlik emas.

### 16.9. Bot menyusi va Mini App UX

- Bot keyboard’i ikki qatordan oshmaydigan ixcham ko‘rinishda bo‘lsin; emoji ishlatilishi mumkin, lekin matn tushunarli qolishi kerak.
- Bot chatidagi asosiy tugma **Tez Slayd Mini App’ni ochish** bo‘lsin. Taqdimot yaratish, Balans, Buyurtmalarim va Yordam/Support bo‘limlari Mini App ichida joylashadi.
- Bot chatida taqdimot yaratish yoki balans summasini boshqarish yo‘q. Faqat Mini App yaratgan payment ID bo‘yicha chek rasmi qabul qilinadi; chek rasm fayli server diskiga ko‘chirib saqlanmaydi.
- Mini App dizayni trust blue + white, balans uchun yashil aksent; og‘ir qora fon va ortiqcha matn ishlatilmasin.
- Admin tugmasi oddiy user’ga ko‘rsatilmasin, backend’da ham role check bo‘lsin.
- Mobil ekranda topic yuqorida, step indikatori ixcham, input/design maydoni ustuvor bo‘lsin. Umumiy scroll faqat zarur joyda; picker ichki scroll’i mustaqil bo‘lishi mumkin.
- Har tugma loading/disabled/error/success holatiga ega bo‘lsin. Takroriy tap duplicate order/payment yaratmasin.
- Selected template, tariff va slide count aniq ko‘rinsin.
- Telegram Android’da real qurilmada tekshirilmasdan UI release qilinmasin.

---

## 17. PPTX/POTX template import — to‘liq texnik shart

PPTX/POTX upload production template’ni bevosita ishga tushirish emas. Importer manba faylni tahlil qilib, HTML/CSS template package yoki layout asset’lariga aylantirish uchun ishlatiladi.

### 17.1. Upload va validation

- Bir fayl uchun maksimal hajm 20 MB.
- Import qilinadigan manba kamida 10 ta slaydga ega bo‘lishi kerak.
- Faqat ruxsat etilgan MIME va extension kombinatsiyasi qabul qilinadi; extension’ga yolg‘iz ishonilmaydi.
- ZIP bomb, path traversal, external relationship, embedded executable, macro, OLE object va zararli media tekshiriladi.
- Embedded link va tashqi resource avtomatik ochilmaydi.
- Fayl sandbox’da parse qilinadi, resource/time limit bilan ishlaydi; invalid fayl xavfsiz rad etiladi.

### 17.2. Marker va metadata

Quyidagi placeholder markerlar qo‘llab-quvvatlansin:

- {{MAVZU}}
- {{MUALLIF}}
- {{GURUH}}
- {{XULOSA}}
- {{ADABIYOTLAR}}

Markerlar bo‘lmasa importer dizayn tahlilini davom ettirishi mumkin, ammo avtomatik to‘ldiriladigan maydonlar admin preview’da ko‘rsatiladi. Markerlar HTML/CSS package’ga semantic variable sifatida ko‘chiriladi; literal marker final faylda qolmasin.

### 17.3. Tahlil va konvertatsiya

- Slayd o‘lchami, theme, font, rang, background, shape, image, table, chart, diagram, text box, alignment, z-order va spacing tahlil qilinadi.
- Har source slide uchun layout archetype va element bounding box’lari chiqariladi.
- Rasm/ikonlar alohida asset sifatida chiqariladi; source hash bilan bog‘lanadi.
- Font litsenziyasi va mavjudligi tekshiriladi; yo‘q font uchun fallback mapping admin preview’da ko‘rsatiladi.
- Chart faqat structured data topilsa qayta quriladi; aks holda source image yoki manual review ishlatiladi.
- Konvertatsiya natijasi HTML/CSS, manifest JSON, assets va preview’lardan iborat package bo‘ladi.
- Original PPTX/POTX o‘zgartirilmaydi va source archive’da saqlanishi mumkin.
- Importer original dizaynni 100% aynan takrorlashga kafolat bermaydi; farqlar admin review’da ko‘rsatiladi.

### 17.4. Admin review va publish

- Import job progress bosqichlari ko‘rsatiladi; cancel ishlaydi.
- Admin barcha layout preview’larini ko‘radi, tuzatadi yoki rad etadi.
- Publish’dan oldin manifest schema, asset path, license/source, 16:9 render va QA tekshiruvi o‘tadi.
- Faqat admin tasdiqlagan version active catalog’da ko‘rinadi.
- Har version uchun package hash, source hash, importer version, created_by, approved_by, license/source va timestamp saqlanadi.
- Import xatosi active catalog’ni buzmasin; publish atomik bo‘lsin.

**Qabul mezoni:** 20 MB gacha, kamida 10 slaydli valid PPTX/POTX upload qilinadi; markerlar aniqlanadi; layout/asset’lar ajratiladi; admin preview va approval’dan keyin HTML/CSS catalog’da yangi version paydo bo‘ladi; zararli yoki invalid fayl rad etiladi.

---

## 18. Production webhook, queue va Alwaysdata — yagona ishga tushirish standarti

Ushbu bo‘lim 15-bo‘limdagi incident ma’lumotini umumlashtiradi va unga zid bo‘lishi mumkin bo‘lgan oldingi umumiy jumlalarni bekor qiladi.

1. Production bot faqat Telegram Webhook + Alwaysdata WSGI orqali ishlaydi. Polling production’da taqiqlanadi.
2. WSGI entrypoint bitta bo‘ladi: loyiha root’dagi wsgi.py, u webhook_app.py ichidagi Flask application obyektini eksport qiladi. Agar auditda boshqa path tanlansa, hujjat, workflow va Alwaysdata sozlamasi bir xil canonical path’ga yangilanadi.
3. Hozirgi kod webhook secret’ni `BOT_TOKEN` dan deterministik SHA-256 orqali hosil qiladi. Bu tasodifiy, mustaqil secret saqlash talabiga mos emas; alohida `WEBHOOK_SECRET` env qiymatiga ko‘chirish va rotatsiya tartibini qo‘shish kerak.
4. Handler avval secret va request formatini tekshiradi. Valid update durable queue’ga transaction bilan yozilgandan keyingina Telegram’ga 200 qaytaradi.
5. Update ID unique constraint bilan saqlanadi; duplicate webhook biznes amalini takrorlamaydi.
6. WSGI request thread’i uzoq AI generation/render ishini bajarmaydi; update’ni queue’ga qabul qiladi, worker qayta ishlaydi.
7. Worker crash/restart bo‘lsa lease timeout’dan keyin orphan job qayta olinadi. Retry attempts, backoff, next_run_at, last_error_code va dead-letter status saqlanadi.
8. SQLite uchun WAL, busy timeout, foreign key va qisqa transaction ishlatiladi. Concurrency load test bilan tekshiriladi.
9. WSGI worker/thread va background worker soni Alwaysdata hosting modeliga mos bo‘lsin; bir job ikki worker tomonidan parallel olinmasin.
10. FSM MemoryStorage’da qolmasin. Persistent storage yoki DB-backed state/order flow ishlatilsin.
11. Health endpoint liveness va readiness’ni ajratadi: WSGI, DB, queue worker heartbeat. Secret yoki shaxsiy ma’lumot chiqmasin.
12. Telegram sendDocument alohida retry queue’da ishlaydi. Tayyor PPTX va PDF alohida artifact sifatida arxivlanadi; retry fayllarni qayta yaratmay yuboradi.
13. Order, wallet debit/credit, referral reward, promo redemption, subscription decrement, admin approval, delivery va refund idempotency bilan himoyalanadi.
14. Deploy oldidan backup, migration dry-run, CI va smoke test; deploy’dan keyin WSGI restart, health check, webhook info, /start va test order bajariladi.
15. Polling conflict, 502/503, queue backlog, worker heartbeat va disk usage monitoring/alert bilan kuzatiladi.

---

## 19. Test strategiyasi va sifat darvozasi

Test yozilgani test o‘tdi degani emas. Har bir test CI’da real bajarilib, natijasi commit/PR bilan bog‘lanishi kerak.

### 19.1. Test qatlamlari

- Static checks: Python compile, lint/type checks, dependency/security scan, frontend syntax/build.
- Unit tests: narx, ledger, state transition, referral, promo, quota, template manifest, layout planner, content schema, path sanitization.
- Integration tests: DB migration, webhook auth, durable queue, worker recovery, Gemini adapter mock, HTML renderer, PPTX export, PDF export, Telegram delivery mock.
- Contract tests: API schema, Mini App initData, callback payload, provider error mapping.
- Visual regression: golden template/slide dataset; render diff threshold va manual review.
- End-to-end: real Telegram test account, real Mini App, test payment approval, generation, PPTX + PDF delivery, retry, admin action.
- Recovery tests: worker crash, WSGI restart, disk limit, provider timeout, duplicate update/payment, backup restore.

### 19.2. Majburiy invariant’lar

- Balans manfiy bo‘lmaydi.
- Bitta payment faqat bir marta credit qiladi.
- Bitta order faqat bir marta debit qiladi.
- Retry duplicate charge qilmaydi.
- Referral reward va promo redemption duplicate bo‘lmaydi.
- Order status faqat ruxsat etilgan state transition’dan o‘tadi.
- Delivered/completed status faqat PPTX va PDF ikkalasi yetkazilgandan keyin qo‘yiladi.
- User faqat o‘z order, payment, ticket va fayllarini ko‘radi.
- Admin action role permission’dan o‘tadi va audit log yozadi.
- Slayd soni 10–25 orasida aynan so‘ralgan qiymatga teng; PDF sahifalar soni slaydlar soniga teng.
- QA blocker bor fayl yuborilmaydi.
- Template publish atomik va versionlangan.
- Webhook update durable queue’ga saqlanmasdan 200 qaytmaydi.

### 19.3. Release test matritsasi

Har bir 10–25 slide count uchun valid content JSON, layout plan, HTML render, PPTX export/open/integrity, PDF export/open/integrity, exact slide/page count, 16:9 geometriya, preview parity va QA report tekshiriladi. Har bir template uchun cover, agenda, content, comparison, process, timeline, image, data/chart, conclusion va references role’lari yoki hujjatlashtirilgan fallback’lar tekshiriladi.

### 19.4. Coverage va test dalillari

- Billing, wallet, payment approval, idempotency va permission critical modullarida asosiy branch’lar test bilan qamrab olinadi.
- Umumiy unit test coverage boshlang‘ich maqsadi kamida 80%; bu critical flow testlarini almashtirmaydi.
- CI natijasi, test report, render artifact va E2E evidence release record’da saqlanadi.
- Flaky test yashirilmaydi; root cause tuzatiladi.
- Har critical bug uchun regression test yoziladi.

---

## 20. Bosqichlar dependency’si va chiqish artefaktlari

9-bo‘limdagi 0–12 bosqichlar saqlanadi. Quyidagi bog‘liqliklar majburiy:

| Bosqich | Keyingi bosqichga o‘tish uchun majburiy natija |
|---|---|
| 0. Audit/backup | branch map, backup/restore evidence, source-of-truth qarori |
| 1. Integratsiya | canonical runtime, router map, migration plan, import/startup test |
| 2. DB/billing | migration, ledger, idempotency, order state va payment test |
| 3. Template catalog | schema, validator, active template va preview evidence |
| 4. Content engine | schema-valid content, research policy, provider retry test |
| 5. Layout planner | deterministic plan, repeat policy, fallback test |
| 6. Visual engine | safe asset pipeline, license metadata, provider-off fallback |
| 7. Render/dual export | Canonical HTML/CSS’dan 16:9 PPTX + PDF; ikkala fayl open/integrity; exact slide/page count; PDF landscape 16:9; font/searchable-text test; preview parity; artifact hash/order binding |
| 8. QA | blockers, scoring report, golden regression, delivery gate |
| 9. UI/admin | real API integration, role test, Android Mini App QA |
| 10. Queue/archive | crash recovery, delivery retry, archive integrity |
| 11. Production deploy | WSGI/webhook health, monitoring, rollback evidence |
| 12. E2E/release | real test orders, manual visual approval, business sign-off |

Queue va idempotency’ning minimal poydevori 2-bosqichdayoq quriladi; 10-bosqichda worker recovery, delivery retry va arxiv bilan to‘liq mustahkamlanadi. Queue faqat 10-bosqichda boshlanadi degan talqin noto‘g‘ri.

Har bosqich hisobotida bajarilgan talablar, o‘zgargan fayllar, test komandasi va natijasi, CI run URL, commit SHA, render/test artifact, risklar va rollback rejasi bo‘lsin.

---

## 21. Hujjatning yakuniy qarorlari va ustuvorlik qoidasi

Bo‘limlar o‘rtasida ziddiyat topilsa, quyidagi ustuvorlik ishlatiladi:

1. Foydalanuvchi tasdiqlagan mahsulot talabi va ushbu bo‘limdagi qat’iy qarorlar.
2. Ushbu hujjatning 16–22-bo‘limlari.
3. 1-bo‘limdagi mahsulot talablari va 13-bo‘limdagi yakuniy qarorlar.
4. 9-bo‘limdagi bosqichlar va qabul mezonlari.
5. Eski audit topilmalari va tarixiy branch hujjatlari.
6. Koddagi hozirgi xatti-harakat — tasdiqlangan talabga zid bo‘lsa, avtomatik ravishda to‘g‘ri deb olinmaydi.

Majburiy yakuniy qarorlar:

- Asosiy foydalanuvchi natijasi — bitta HTML/CSS manbadan olingan PPTX va PDF; ikkalasi ham birinchi tijoriy release’da majburiy.
- Dizayn source-of-truth — HTML/CSS template catalog; PPTX/POTX faqat importer manbasi.
- Slayd soni — 10 dan 25 gacha barcha butun qiymatlar.
- Yagona user journey: avval mavzu → keyin slayd soni → so‘ng dizayn → ixtiyoriy muallif/guruh.
- Production runtime — faqat Telegram Webhook + Alwaysdata WSGI; polling faqat local test.
- Billing — UZS wallet, manual top-up review, immutable ledger va idempotency.
- Minimal top-up — 5 000 so‘m; yuqori limit yo‘q, risk nazorati bor.
- Telegram Stars birinchi release’da yo‘q.
- Referral, promo va subscription reward miqdorlari admin-configurable; tasdiqlanmagan pul qiymati o‘ylab topilmaydi.
- PPTX/POTX import — 20 MB gacha, kamida 10 slayd, markerlar va admin approval bilan.
- Har bir slayd content, layout, render va QA’dan o‘tadi.
- Bot foydalanuvchiga tayyor PPTX va PDF yuboradi; retry duplicate charge qilmaydi.
- Production deploy faqat test, backup, monitoring va rollback tayyor bo‘lganda bajariladi.

---

## 22. 10/10 darajadagi yakuniy qabul mezoni — Definition of Done

Hujjatning o‘zi to‘liq, izchil, tekshiriladigan va bajariladigan bo‘lishi kerak. Dasturiy mahsulotning professional darajaga yetgani esa barcha mezonlar dalil bilan yopilganda tasdiqlanadi.

### A. Hujjat sifati

- [ ] Har funksiyaning maqsadi, actor’i, input/output’i, xatolik holati va acceptance criteria bor.
- [ ] Biznes qiymatlari aniq yoki admin-configurable; noaniq qiymat uydirilmagan.
- [ ] Runtime, PPTX + PDF output formatlari, slide count, billing va template source-of-truth bo‘yicha qarama-qarshilik yo‘q.
- [ ] Har bosqich oldingi natijaga tayanadi va o‘lchanadigan exit criteria’ga ega.
- [ ] Security, privacy, backup, observability, rollback, recovery va support qamrab olingan.
- [ ] Referral, promo, obuna, free quota, payment, refund va admin rollari alohida yozilgan.
- [ ] Template import batafsil belgilangan; yagona user journey barcha bo‘limlarda mavzu → slayd soni → dizayn tartibida bir xil.
- [ ] Test matritsasi 10–25 slide count va real xato ssenariylarini qamrab oladi.

### B. Dastur sifati

- [ ] Barcha bosqichlar kodda bajarilgan; faqat TODO yoki hujjat bilan cheklanmagan.
- [ ] CI yashil; critical testlar va E2E dalillari mavjud.
- [ ] Wallet/payment/order/referral/promo/quota invariant’lari parallel va duplicate holatlarda buzilmaydi.
- [ ] 10–25 slaydli PPTX va PDF real mavzularda ochiladi, vizual tekshirilgan; PDF page count PPTX slide count’ga teng.
- [ ] Template catalog va importer xavfsiz, versionlangan va admin approval bilan ishlaydi.
- [ ] AI manba va faktlarni uydirmaydi; research ishlamasa xatoni ochiq bildiradi.
- [ ] Quality gate kritik xatoli faylni delivery’dan to‘sadi.
- [ ] Queue, retry, archive va restart recovery real testdan o‘tgan.
- [ ] Mini App va admin panel barcha ko‘rinadigan funksiyalarni real API bilan bajaradi.
- [ ] Webhook/WSGI Alwaysdata’da real ishlaydi; 502/503 va polling conflict yo‘q.
- [ ] Monitoring, alert, backup restore va rollback amalda sinovdan o‘tgan.
- [ ] Kamida 10 ta test order tavsiya etiladi; muvaffaqiyatli va ataylab xato keltirilgan ssenariylar qamrab olinadi.
- [ ] Loyiha egasi tarif, dizayn, user journey, natija sifati va tijoriy shartlarni qo‘lda tasdiqlagan.

### C. Release status

- **NOT READY:** critical talab yoki test bajarilmagan.
- **INTEGRATION READY:** local/CI testlar o‘tgan, production deploy va real Telegram E2E hali yakunlanmagan.
- **PRODUCTION CANDIDATE:** production staging/sinov muhiti ishlaydi, backup/rollback/monitoring tayyor, real test order’lar o‘tgan.
- **PRODUCTION RELEASED:** loyiha egasi tasdiqlagan, real Telegram’da buyurtma oxirigacha bajarilgan, monitoring faol va rollback rejasi tekshirilgan.

Hech bir AI agent yoki dasturchi “10/10”, “mukammal” yoki “tayyor” deb faqat kod yozilgani uchun e’lon qilmasin. Har da’vo commit, CI run, test report, render artifact yoki production smoke-test bilan isbotlansin.

**Yakuniy qoida:** ushbu hujjat talablarni belgilaydi; ularning bajarilganini faqat kod, test va production dalillari tasdiqlaydi.


---

## 23. 2026-12-03: PR #41 integratsiyasi va production deploy to‘sig‘i

### Tasdiqlangan dalillar

- PR #41 `fix: complete core Tez Slayd audit fixes` squash usulida `main`ga birlashtirildi.
- Integratsiya commit: `551ba6deb21bacf44570f14925914d769cc46a9e`.
- Shu commit uchun GitHub Actions test run `47080054673` muvaffaqiyatli yakunlandi.
- Deploy run `47080054728` muvaffaqiyatsiz yakunlandi. Logda Playwright Chromium browser arxivi yuklangach `Unknown system error -122` (write/close) qayd etilgan.
- Xato disk/quota chekloviga o‘xshaydi, ammo serverdagi `df`/quota natijasi olinmaguncha uning aniq sababi tasdiqlangan deb yozilmaydi.
- Deploy skripti oldingi versiyada yangi GitHub kodini Chromium install va runtime tekshiruvlaridan oldin live katalogga checkout qilgan. Shu sababli muvaffaqiyatsiz deploydan keyingi live source holati alohida tekshirilishi shart.
- PR #41 dagi 96 ta unit test CI’da o‘tgan. Bu production Chromium render, real Telegram webhook, real Mini App checkout yoki real PPTX/PDF yetkazib berish sinovi o‘rnini bosmaydi.

### Deploy xavfsizligi bo‘yicha tuzatish

Yangi deploy workflow branch `fix/deploy-staging-chromium-headless-shell`da tayyorlandi:

- GitHub `main` kodi avval alohida Git worktree ichida tekshiriladi; live tracked source testdan oldin almashtirilmaydi.
- Backup yaratish deploydan oldin bajariladi.
- Disk/quota diagnostikasi deploy logiga chiqariladi; maxfiy qiymatlar chiqarilmaydi.
- To‘liq Chromium o‘rniga Playwright’ning `--only-shell` headless shell varianti o‘rnatiladi. Bu headless renderer uchun mo‘ljallangan va disk sarfini kamaytiradi.
- Compile, WSGI import, config va unit testlar staging source ustida bajariladi.
- Faqat barcha tekshiruvlardan keyin `main` live source sifatida faollashtiriladi.
- Faollashtirishdan keyingi WSGI import xato bersa, oldingi Git commit qaytariladi.
- Browser cache, `.env`, `.venv`, `data/` va `logs/` saqlanadi.

### Bosqichlar bo‘yicha joriy status

| Bosqich | Status | Dalil / qolgan ish |
|---|---|---|
| 0. Xavfsiz tayyorgarlik | Qisman | 2026-12-03 backup va SQLite integrity dalili bor; alohida restore rehearsal va production SHA solishtiruvi hali talab qilinadi |
| 1. Runtime integratsiyasi | Qisman | PR #41 integratsiyalangan; production webhook/worker holati real smoke-test bilan tasdiqlanmagan |
| 2. DB va billing | Qisman | Ledger/idempotency/atomic order va refund poydevori hamda unit testlar bor; real payment/top-up E2E qilinmagan |
| 3. Template catalog | Yopildi (27-bo'lim) | Manifest schema, validator, hash/license/version, admin publish/unpublish, final-renderer preview, faqat active template ko'rinishi — testlar bilan tasdiqlangan; haqiqiy fayl/zip yuklash hali yo'q |
| 4–6. AI, layout, visual | Qisman / ochiq | Mavjud modul va testlar bor; barcha acceptance criteria yopilmagan |
| 7. Dual export | Bloklangan | Renderer kodi bor; Alwaysdata Chromium/headless shell install va real PPTX+PDF render sinovi kutilmoqda |
| 8. Quality Control | Qisman | File integrity tekshiruvlari bor; golden visual regression va scoring gate to‘liq isbotlanmagan |
| 9. Mini App/admin | Qisman | API va admin funksiyalari qo‘shilgan; real Android Telegram E2E va barcha tugma QA kerak |
| 10. Queue/retry/archive | Qisman | Persistent queue va retry/refund poydevori bor; server restart/delivery crash recovery E2E kerak |
| 11. Production deploy | Bloklangan | PR #41 deploy Chromium install’da yiqildi; xavfsiz staged workflow testdan o‘tishi kerak |
| 12. E2E/release | Boshlanmagan | Haqiqiy test order, PPTX/PDF delivery, monitoring va release approval yo‘q |

### Joriy release qarori

**Release status: NOT READY.** GitHub CI yashil bo‘lishi production deploy muvaffaqiyatli degani emas. Keyingi qadamlar: yangi deploy workflow’ni CI’da tekshirish, PR ochish, merge’dan keyin Alwaysdata deploy natijasini kuzatish, server disk/quota va WSGI/webhook smoke-testini bajarish. Chromium render ishlamaguncha 7-bosqich yopilmaydi. Real pul bilan order yoki top-up sinovi alohida ruxsatsiz bajarilmaydi.


---

## 24. 2026-12-03: test-gated deployment va account quota nazorati

### CI → deploy tartibi

- Production deploy faqat `Tests` workflow `main` branch uchun `success` bilan yakunlangandan keyin boshlanadi.
- Deploy workflow test yakunlagan aniq `head_sha` commit’ini qabul qiladi; u boshqa yoki keyinroq kelgan commit bilan almashtirilmaydi.
- Deploy boshlanishida va activation oldidan `origin/main` SHA qayta tekshiriladi. Testdan keyin yangi commit kelgan bo‘lsa, eskirgan deploy activation qilinmaydi.
- Markdown-only push’lar uchun main test workflow va production deploy ishga tushmaydi.
- Pull request testlari production deploy’ni boshlamaydi.
- Production activation faqat staging compile, WSGI import, config va unit testlar muvaffaqiyatli tugagandan keyin bajariladi.

### Alwaysdata Chromium muammosi

- Playwright full Chromium va `--only-shell` headless shell o‘rnatish urinishlarida ham Linux `errno -122` qaytdi.
- Alwaysdata rasmiy troubleshooting hujjatida `(122) Disk quota exceeded` sifatida ko‘rsatilgan; umumiy filesystem `df` natijasidagi bo‘sh joy account quota’ni inkor qilmaydi.
- Keyingi deploy diagnostikasi account home katalogining `du` hajmlari, inode ishlatilishi, file count, browser cache, pip cache, backup katalogi va mavjud system Chromium binary’larini chiqaradi.
- Agar system Chromium mavjud bo‘lsa, renderer undan foydalanadi va yangi browser download qilinmaydi.
- Agar system browser bo‘lmasa, disposable pip download cache tozalanadi, so‘ng yengil headless shell o‘rnatishga uriniladi.
- Browser install yoki test muvaffaqiyatsiz bo‘lsa, live tracked source almashtirilmaydi.

### Hozirgi holat

- PR #42: staged deploy xavfsizligi va headless-shell strategiyasi — merge qilingan.
- PR #43: chek rasmini bot chatida qabul qilish va Admin Mini App’da ko‘rib chiqish arxitekturasi — merge qilingan; eski PR #40 duplicate sifatida yopilgan.
- PR #44: account quota diagnostikasi va system Chromium fallback — merge qilingan; CI muvaffaqiyatli.
- PR #45: SQLite-backed FSM persistence, mustaqil webhook secret va production polling guard — merge qilingan; 105 ta test muvaffaqiyatli.
- PR #47: deploy’ni faqat main CI muvaffaqiyatidan keyin boshlash va tested SHA’ni pin qilish — merge qilingan; main CI yashil.
- Production dual export hali tasdiqlanmagan; 7-bosqich ochiq, release status `NOT READY`.

**Qabul mezoni:** main test workflow muvaffaqiyatsiz bo‘lsa deploy umuman boshlanmaydi; deploy faqat aynan testdan o‘tgan SHA’ni validatsiya qilib, keyin activation qiladi.


### Account quota bo‘yicha serverdan olingan diagnostika

Deploy run `47084702184`dagi read-only diagnostika (PR #47’dan keyingi tested commit):

| Yo‘l | Hajm |
|---|---:|
| Home jami | 623 MB |
| `app/` | 335 MB |
| `app/.venv/` | 303 MB |
| `admin/tmp/` | 200 MB |
| `backups/` | 79 MB |
| `app/.git/` | 21 MB |

- `/usr/bin/chromium`, `chromium-browser`, `google-chrome` va boshqa tekshirilgan system browser yo‘llarida Chromium topilmadi.
- Disposable pip cache 55.8 MB tozalandi. Lekin `admin/tmp/playwright-download-e0PD4q/playwright-download-chromium-debian12-x64-1255.zip` yo‘lida 208 987 836 bayt (taxminan 200 MB) hajmli Playwright yuklama arxivi qolib ketgani aniqlandi.
- Bu katalog boshqa user ma’lumotlari emas, Playwright’ning muvaffaqiyatsiz browser install urinishidan qolgan vaqtinchalik download papkasi.
- Yangi deploy workflow faqat `admin/tmp/playwright-download-*` nomli vaqtinchalik kataloglarni browser o‘rnatishidan oldin va deploy yakunida tozalaydi. Backup, DB, `.env`, `.venv`, dizayn asset’lari va boshqa fayllar o‘chirilmaydi.
- Account’ning aniq disk limitini oddiy `df` ko‘rsatmaydi; server diagnostikasi va Alwaysdata account usage panelidagi limit bilan solishtirish kerak.

**Xulosa:** asosiy sabab — avvalgi muvaffaqiyatsiz Playwright install’dan qolgan 200 MB vaqtinchalik ZIP fayli account quota’ni band qilgan. Keyingi deploy shu aniq vaqtinchalik katalogni tozalab, headless shell o‘rnatishni qayta sinaydi. Hech qanday backup, DB yoki foydalanuvchi fayli o‘chirilmagan.


---

## 25. 2026-12-03: Alwaysdata SSH account access blocker

### Deploy run

- PR #48 stale Playwright download cleanup merge qilindi; PR CI muvaffaqiyatli.
- Main commit `1e8755a75834d7de2a494aef5c83331e62e8b930` uchun Tests workflow muvaffaqiyatli tugadi.
- Shundan keyin deploy workflow ishga tushdi (`47085469192`), lekin SSH shell ochilishidan oldin quyidagi javob qaytdi: `This account is currently not available.`
- Bu urinishda remote script bajarilmadi. Demak, `admin/tmp/playwright-download-*` cleanup hali serverda bajarilgan deb hisoblanmaydi.
- Oldingi PR #41 deploy run `47080054728` eski workflow’da `git checkout`ni dependency/browser install’dan oldin bajargan va keyin Chromium install’da yiqilgan. Shu sababli live tracked source `551ba6deb21bacf44570f14925914d769cc46a9e`ga o‘zgargan bo‘lishi mumkin.
- Oxirgi tasdiqlangan muvaffaqiyatli production deploy bundan oldingi `b9ddae96e26cf9b169d510badaf9bdf57ab68585` commit edi. Hozir SSH kira olmagani uchun real live SHA aniqlanmagan; uni `551ba6...` deb qat’iy tasdiqlab bo‘lmaydi.
- GitHub SSH action key bilan hostga yetib bordi, ammo remote login shell buyruqni ishga tushirishdan bosh tortdi. PR #42’dan keyingi staged workflow live source’ni testdan oldin almashtirmaydi.

### Aniqlanishi kerak bo‘lgan tashqi holat

- Alwaysdata SSH user’ning shell turi `Remote access → SSH/SFTP` bo‘limida boshqariladi. `tez-slayd-bot` user uchun shell `Bash` ekanligi va user faol ekanligi tekshirilsin.
- Agar profil suspend qilingan bo‘lsa, Alwaysdata admin panelida sabab ko‘rsatilishi mumkin. Free account’larda inactivity sababli suspension bo‘lishi mumkin; admin panelga kirish bunday suspension’ni yechishi mumkin.
- Agar hosting hali Free plan’da bo‘lsa, Alwaysdata shartlarida tijoriy/foyda olish maqsadidagi hosting cheklangan. Monetizatsiyalangan Tez Slayd uchun Free plan mos kelmasligi mumkin; plan va foydalanish shartlari tasdiqlanmaguncha buni taxmin sifatida qoldirish kerak.
- Hozircha account suspension, shell `nologin` holati yoki plan cheklovidan qaysi biri sabab ekanligi tasdiqlanmagan.

### Qayta ishga tushirish sharti

1. Alwaysdata admin panelida account holati va SSH user shell tekshirilsin.
2. SSH shell qayta ishlashi tasdiqlangach, keyingi main test-success deploy avtomatik davom etadi.
3. Deploy avval eski `playwright-download-*` vaqtinchalik papkalarini o‘chiradi, keyin headless shell o‘rnatadi.
4. Staging WSGI import va unit testlar o‘tmaguncha live source almashtirilmaydi.

**Release status: BLOCKED BY HOSTING ACCESS.** GitHub CI yashil, ammo live commit SHA, production deploy, webhook, Mini App va real PPTX/PDF yetkazib berish hali tasdiqlanmagan.


---

## 26. 2026-12-04: 1-bosqich yopildi — ikkita bot runtime muammosi hal qilindi

Ushbu bo'lim 9-bo'limdagi **1-bosqich — kod va branch'larni integratsiya qilish**
natijasini qayd etadi. Branch: `stage-1/unify-bot-runtime`. Commit:
`703820a0e2d51bcde788feb36c8e326e182a4bdc`.

### 26.1. Audit natijasi

2.2-bo'limda CRITICAL deb belgilangan muammo — `main_bot.py` va `src/main.py`
alohida bot entrypoint'lari — qayta tekshirildi. Repo bo'yicha to'liq grep
natijasi: `src/main.py`, `src/bot/handlers/presentation.py`,
`src/bot/handlers/start.py`, `src/generator/gemini.py`, `src/generator/builder.py`,
`src/database/db.py` va `src/config.py` — bittasi ham production kodi
(`main_bot.py`, `webhook_app.py`, `wsgi.py`, `miniapp_only_router.py`,
`miniapp_routes.py`, `src/billing/wallet.py`, `src/jobs/queue.py`) tomonidan
import qilinmagan; ulardan faqat `tests/test_database.py` o'zi `src/database/db.py`
ni test qilgan (ya'ni faqat o'lik kodni sinovdan o'tkazgan). Hech qaysi GitHub
Actions workflow ularga bog'liq emas edi, **bitta istisnodan tashqari**:
`.github/workflows/deploy.yml` [7/8] qadami `from src.config import settings`
orqali noto'g'ri (production'da ishlatilmaydigan) konfiguratsiya obyektini
tekshirardi.

**Xulosa:** bu — hech qachon production'ga ulanmagan, keyinchalik
`webhook_app.py` + `main_bot.py` + `miniapp_only_router.py` bilan almashtirilgan
erta (Gamma oldidan) prototip edi. Noyob biznes-logika yo'q edi (Gemini chaqiruvi,
PPTX qurish — bularning barchasi `main_bot.py` ichida mustaqil ravishda qayta
amalga oshirilgan).

### 26.2. Qaror: yagona canonical runtime

```text
wsgi.py (application)
  -> webhook_app.py           Flask/WSGI, secret tekshiruvi, durable SQLite
                               webhook queue, SQLiteStorage-backed FSM,
                               generation job worker
      -> main_bot.py          Settings, DB schema (users, payments),
                               Gemini client, _parse_outline
      -> miniapp_only_router  Yagona Telegram chat router (/start, /help,
                               chek qabul qilish)
      -> miniapp_routes.py    Mini App API (miniapp_orders, generation task)
      -> src/billing/wallet.py  wallet_ledger, manual_payments, audit_logs,
                                 admins, app_settings
      -> src/jobs/queue.py      generation_jobs durable queue
```

Bu zanjir audit vaqtida allaqachon production'da ishlatilayotgan edi (15-bo'limda
tasvirlangan Webhook+WSGI arxitekturasi bilan mos). 1-bosqichning vazifasi yangi
runtime yaratish emas, balki uning yonida yashirin yotgan, chalkashtiruvchi
ikkinchi (ishlamaydigan) runtime'ni olib tashlash va qarorni testda
qotirish edi.

### 26.3. Bajarilgan o'zgarishlar

- O'chirildi: `src/main.py`, `src/bot/handlers/` (butun papka),
  `src/generator/` (butun papka), `src/database/` (butun papka),
  `src/config.py`, `tests/test_database.py`.
- Qo'shildi: `tests/test_canonical_runtime.py` — (1) `wsgi.application` toza
  import bo'lishini, (2) `webhook_app.app`da webhook route mavjudligini,
  (3) o'chirilgan 10 ta modul endi import qilib bo'lmasligini (regression guard —
  kelgusida ikkinchi runtime tasodifan qaytarilib qo'yilmasligi uchun) tekshiradi.
- Tuzatildi: `.github/workflows/deploy.yml` [7/8] qadamidagi
  `from src.config import settings` endi `from main_bot import settings`
  ga almashtirildi (production'da haqiqatda ishlatiladigan obyekt).

### 26.4. Test dalili

- Baseline (o'zgarishdan oldin): `python3 -m unittest discover -s tests -v`
  — 105/105 o'tgan.
- O'zgarishdan keyin: xuddi shu komanda — **107/107 o'tgan** (105 − 1 ta
  o'chirilgan o'lik-kod testi + 3 ta yangi canonical-runtime testi).
- `python3 -m compileall -q .` — xatosiz.
- `python3 -c "from wsgi import application; assert application"` — xatosiz.
- Bu tekshiruvlar ushbu sandbox muhitida, `.env` sozlanmagan holatda
  bajarildi (production kredensiallarisiz). GitHub Actions `Tests` workflow
  real CI muhitida qayta tasdiqlashi kerak — bu ssessiyadan `gh` orqali CI
  holatini kuzatib bo'lmadi (token yaroqsiz).

### 26.5. Migratsiya va ma'lumotlar

Migratsiya talab qilinmadi: o'chirilgan `src/database/db.py` hech qachon
production DB bilan bog'lanmagan (faqat o'zining izolyatsiyalangan `users`
jadvalini yaratardi, hech kim uni chaqirmasdi). Mavjud foydalanuvchi, buyurtma,
balans yoki to'lov yozuvlariga ta'sir yo'q.

### 26.6. Qolgan ish (1-bosqichdan tashqarida, keyingi bosqichlarga tegishli)

- `main_bot.py`dagi "legacy presentation/payment routers" (webhook_app.py
  izohida tilga olingan, DB yozuvlari saqlangan, lekin chatda ulanmagan)
  hali kod ichida mavjud — ular hozircha o'chirilmadi, chunki ular
  `main_bot.py`ning bir qismi (alohida ikkinchi entrypoint emas) va eski
  order/payment yozuvlari bilan bog'liq bo'lishi mumkin. Bu qism 2-bosqich
  (DB/billing) auditida alohida ko'rib chiqiladi.
- `src/bot/storage.py` (SQLiteStorage), `src/export/`, `src/templates/`,
  `src/billing/`, `src/jobs/` — bularning barchasi canonical runtime
  tomonidan faol ishlatiladi, tegilmadi.
- Production GitHub Actions `Tests` CI run natijasi va Alwaysdata real
  deploy/health/webhook holati hali tashqi tasdiqlashni kutmoqda (bu sandbox
  muhitidan SSH/GitHub API orqali tekshirib bo'lmaydi).

**1-bosqich qabul mezoni (9-bo'lim):** bitta entrypoint — ✅ (`wsgi.py` →
`webhook_app.py` → `main_bot.py`, boshqa raqobatchi runtime yo'q); bitta DB
schema — allaqachon shunday edi, o'zgarmadi; eski ma'lumotlar saqlangan —
✅ (hech narsa o'chirilmadi); import/startup smoke-test qo'shildi — ✅
(`tests/test_canonical_runtime.py`). Real Telegram/production tasdiqlovi —
ochiq, keyingi bosqichlarda va real deploy orqali yopiladi.


---

## 27. 2026-12-05: 3-bosqich yopildi — HTML/CSS template catalog

Ushbu bo'lim 9-bo'limdagi **3-bosqich — HTML/CSS template catalog**
natijasini qayd etadi. Branch: `stage-3/template-catalog`. Base commit:
`f529dd35a981a7370094fdf07723752a6a1602f4`.

### 27.1. Audit natijasi

Auditda tasdiqlandi: production kodida (`slide_renderer.py`,
`miniapp_routes.py`) oltita HTML/CSS tema (`academic-blue`, `business-pro`,
`minimalist-light`, `tech-cyan`, `emerald-edu`, `royal-indigo`) allaqachon
`New dizayn/src/static/css/slide-themes.css` (rang/token) va
`slide-renderer.css` + `slide_renderer.py` (barcha 15 semantik arxetip:
`title, agenda, introduction, single_focus, two_column, comparison, process,
timeline, data_table, chart, visual_story, quote, conclusion, references,
thanks` — umumiy, temadan mustaqil renderer) orqali ishlayotgan edi. Lekin
ular faqat Python lug'atlarida (`TEMPLATES`, `THEMES`) qattiq kodlangan edi:
manifest JSON, versiya/hash/litsenziya qaydi, admin publish/unpublish
oqimi va "faqat active template ko'rinadi" qoidasi yo'q edi — 2.2-bo'limda
HIGH deb belgilangan muammoning bir qismi.

### 27.2. Qaror: manifest-based catalog, mavjud renderer ustida

Yangi dizayn yozilmadi — mavjud 6 ta sifatli HTML/CSS tema rasmiy
"paket"larga o'raldi:

```text
src/templates/catalog.py    manifest schema validatori, SHA-256 content hash,
                             xavfsiz asset yo'l tekshiruvi, DB lifecycle
                             (register -> draft -> publish -> active /
                             unpublish -> archived), har bir holat
                             o'zgarishi audit_logs'ga yoziladi
src/templates/builtin.py    6 ta built-in temaning manifestini quradi va
                             idempotent ravishda seed/publish qiladi
                             (init_db() ichidan chaqiriladi)
```

`template_packages` jadvali: `template_id, version, status
(draft/active/archived/rejected), display_name, license_type, license_holder,
source, content_hash, manifest_json, uploaded_by, published_by,
published_at, created_at, updated_at`, `UNIQUE(template_id, version)`.

**Manifest schema** har bir paket uchun talab qiladi: `template_id` (slug),
`version` (semver), `display_name`, `license{type,holder}`, `source`
(bu 6 tema uchun `"original"` — tashqi saytdan olinmagan, litsenziyasi
Tez Slayd'ga tegishli, doc 1.2-bo'limiga mos), `theme_tokens`,
`layout_catalog` (har bir yozuv: `archetype` ∈ `universal_layout_engine.ARCHETYPES`,
`content_schema`, `repeat_policy{max_per_deck,min_gap,variant_group}`) va
`assets` (nom -> repo-relative fayl yo'li).

**Repeat policy:** struktura slotlari (`title, agenda, conclusion,
references, thanks`) uchun `max_per_deck=1`; qayta ishlatiladigan kontent
slotlari (`single_focus, two_column, comparison, process, timeline,
data_table, chart, visual_story, quote`) uchun `max_per_deck=null,
min_gap=1` — doc 1.3-bo'limidagi "bir xil ko'rinishni ketma-ket takrorlash
cheklanadi" qoidasini mashinaga o'qiladigan shaklda yozib qo'yadi.
**Eslatma:** bu metadata hozircha faqat katalogda saqlanadi; uni real
layout tanlovida qat'iy majburlash (runtime enforcement) 5-bosqich
(Universal Dynamic Layout Planner) ishi — bugungi `builtin_html` planner
kontent semantikasidan arxetip tanlaydi, lekin `min_gap`/`max_per_deck`ni
hali o'qimaydi.

**Asset xavfsizligi:** `catalog._is_safe_relative_asset()` mutlaq yo'l,
`..` bilan chiqib ketish va repo ildizidan tashqariga chiqadigan har qanday
yo'lni rad etadi; fayl diskda mavjud bo'lmasa ham rad etiladi. Bu
"noto'g'ri package rad etiladi" qabul mezonini qamrab oladi.

**Qamrov majburiyati:** validator cover/agenda/content/comparison/
timeline-yoki-process/image/data-yoki-chart/conclusion/references/thanks
guruhlarining har birida kamida bitta mos arxetip borligini yoki
`manifest["fallbacks"][guruh]` ko'rsatilganini talab qiladi (doc 3-bosqich:
"Har template'da ... layout'lari bo'lsin yoki tegishli fallback belgilang").

### 27.3. Qasddan cheklangan doira

Admin endpoint orqali ro'yxatdan o'tkaziladigan "paket" — xom HTML/CSS/JS
fayllarni yuklab ishonchli renderga ulash emas (bu alohida, sandboxed
importer talab qiladi va xavfsizlik nuqtai nazaridan ancha kattaroq ish —
doc 1.2-bo'limidagi "Tashqi saytlardan olingan dizaynlar faqat litsenziyasi
ruxsat bergan bo'lsa" qoidasiga mos, kelgusi bosqichda alohida ko'rib
chiqiladi). Hozirgi admin oqimi manifestni **allaqachon serverda mavjud,
ko'rib chiqilgan** asset'larga (masalan yangi CSS fayl avval repo'ga qo'lda
qo'shilgan bo'lsa) ishora qiladi va faqat ko'rinish/buyurtma huquqini
(draft -> active) boshqaradi. Haqiqiy fayl yuklash (zip/multipart ingestion)
hali yo'q — bu cheklov ushbu bo'limda ochiq yozib qo'yilgan.

### 27.4. API o'zgarishlari

- `GET /api/design-catalog` — endi faqat DB'da `status='active'` bo'lgan
  template'larni qaytaradi (oldin qattiq kodlangan 6 tasi so'zsiz
  qaytardi); har biri uchun `preview_url` qo'shildi.
- `GET /api/design-catalog/<id>/preview` — **final renderer orqali**
  (`slide_renderer.render_preview_html`) 10 slaydli namuna HTML qaytaradi —
  qo'lda yozilgan mockup emas, xuddi buyurtma eksport qiladigan renderer
  (doc: "Preview asset'lari final renderer'dan olinadi"). Faol bo'lmagan
  yoki noma'lum `template_id` uchun 404.
- `GET /api/admin/templates` — barcha paketlar (har qanday status), faqat
  admin.
- `POST /api/admin/templates` — manifestni validatsiya qiladi; xato bo'lsa
  422 + sabablar ro'yxati, to'g'ri bo'lsa `draft` sifatida yoziladi (201).
- `POST /api/admin/templates/<id>/<version>/publish` — oldingi faol
  versiyani `archived`ga o'tkazadi, yangisini `active` qiladi (bir vaqtda
  faqat bitta faol versiya).
- `POST /api/admin/templates/<id>/<version>/unpublish` — `active ->
  archived`.
- `POST /api/presentation/create` — `template_id` endi DB katalogidagi
  `active` to'plamiga tekshiriladi (avvalgi qattiq kodlangan `TEMPLATES`
  tekshiruviga qo'shimcha); nofaol dizayn bilan buyurtma 400 bilan rad
  etiladi.
- Har bir register/publish/unpublish `audit_logs`ga yoziladi
  (`target_type='template'`).

### 27.5. Test dalili

- Yangi: `tests/test_template_catalog.py` — 20 test: schema idempotentligi,
  manifest validatori (to'g'ri/xato holatlar: yo'q maydon, path traversal,
  mavjud bo'lmagan asset, noma'lum arxetip, repeat_policy maydonlari,
  qamrov/fallback), content-hash barqarorligi, register/publish/unpublish
  sikli, faqat bitta faol versiya, har bir holat audit qilinishi, 6 ta
  built-in temaning har biri real disk asset'lari bilan **haqiqiy** valid
  ekanligi, seed funksiyasining idempotentligi.
- Yangi: `tests/test_template_admin_routes.py` — 6 ta HTTP darajasidagi
  test (`wsgi.application.test_client()`, vaqtinchalik SQLite fayl bilan):
  `/api/design-catalog` faqat active'larni qaytarishi, preview final
  renderer orqali kelishi va unpublish'dan keyin 404 qaytarishi, admin
  register/publish/unpublish to'liq HTTP sikli, xato manifest 422,
  admin bo'lmagan foydalanuvchi 403, buyurtma yaratish nofaol dizaynni
  rad etishi.
- To'liq regression: `python3 -m unittest discover -s tests` —
  **133/133 o'tgan** (oldingi 107 + yangi 26). `python3 -m compileall -q .`
  — xatosiz. `python3 -c "from wsgi import application; assert
  application"` — xatosiz.
- Bu tekshiruvlar sandbox muhitida, production kredensiallarisiz
  bajarildi. GitHub Actions `Tests` workflow va Alwaysdata real deploy
  natijasi bu ssessiyadan tasdiqlanmagan.

### 27.6. Migratsiya va ma'lumotlar

Yangi `template_packages` jadvali qo'shildi (`CREATE TABLE IF NOT EXISTS`,
boshqa jadvallarga ta'sir qilmaydi). `init_db()` ichida
`seed_builtin_templates()` chaqiriladi — birinchi ishga tushishda 6 ta
paket `draft` sifatida yoziladi va darhol `active` qilinadi; keyingi har
bir restart'da mavjud yozuvlar o'zgarmaydi (faqat yo'q bo'lsa qo'shiladi).
Mavjud foydalanuvchi, buyurtma, balans yoki to'lov yozuvlariga ta'sir yo'q.

### 27.7. Qolgan ish (3-bosqichdan tashqarida)

- Haqiqiy fayl/zip yuklash orqali yangi (hali serverda yo'q) dizayn
  qo'shish — keyingi, alohida ko'rib chiqiladigan ish.
- `repeat_policy.max_per_deck` / `min_gap`ni runtime'da majburlash —
  5-bosqich (Universal Dynamic Layout Planner) doirasida.
- `New dizayn` papkasi endi `Hozirgi dizayn`dan farq qiladi (audit
  vaqtidagi bir xil Git tree SHA holati o'zgargan); ikkalasi hali ham
  repo'da saqlanmoqda — `Hozirgi dizayn`ni arxivlash/olib tashlash haqida
  qaror alohida qabul qilinishi kerak, bu hujjat doirasida hal qilinmadi.
- Admin Mini App frontend'ida yangi endpoint'lar uchun UI (ro'yxat,
  publish/unpublish tugmalari) — 9-bosqich (Mini App/admin integratsiyasi)
  ishi.

**3-bosqich qabul mezoni (9-bo'lim):** manifest JSON schema — ✅; har
template uchun theme token va layout catalog — ✅; repeat policy/
max_per_deck/min_gap/variant_group — ✅ (metadata darajasida, runtime
enforcement 5-bosqichda); asset yo'llari xavfsiz tekshiriladi — ✅;
version/hash/license/source saqlanadi — ✅; 3-5(+) ta sifatli template —
✅ (6 ta, oldindan mavjud va sinovdan o'tgan dizayn); har template'da
talab qilingan layout'lar yoki fallback — ✅; preview final renderer'dan —
✅; admin upload/publish/unpublish — ✅ (cheklangan doirada, 27.3-ga
qarang); "faqat valid/active template ko'rinadi" — ✅ (katalog, preview va
buyurtma yaratishning barchasida). Real production/Telegram tasdiqlovi —
ochiq, 11–12-bosqichlarda yopiladi.

---

## 28. 2026-12-05: 2A yopildi va 2C Gemini kontraktiga ulandi

### 28.1. 2A — Presentation Content Contract v1

\`src/ai/content_contract.py\` \`main\`ga birlashtirildi. Kontrakt quyidagilarni tekshiradi:

- \`uz-Latn\`, 10–25 slayd va so‘ralgan slayd soniga aniq tenglik;
- har bir slayd uchun noyob ID va sarlavha;
- fixed role’lar: cover, agenda, introduction, conclusion, references, thanks;
- body block turlari, vizual intent va intentga xos ma’lumotlar;
- semantic archetype’larning \`universal_layout_engine.ARCHETYPES\` bilan mosligi;
- chart sonlari, jadval ustun/qatorlari, timeline/diagram elementlari va comparison tomonlari;
- manba URL’lari berilgan bo‘lsa, HTTP(S) formatini tekshirish.

### 28.2. 2C — real generator integratsiyasi

\`main_bot.py\` endi Gemini natijasini \`PresentationOutline\` sifatida eksportga uzatishdan oldin shared contract orqali validatsiya qiladi.

- Prompt fixed slide order’ni belgilaydi: cover → agenda → introduction → kontent → conclusion → references → thanks.
- Noma’lum \`visual_type\` endi jimgina \`content\`ga aylantirilmaydi — rad etiladi.
- Noto‘g‘ri chart/table/process/timeline/comparison/image ma’lumotlari contract gate’dan o‘tmaydi.
- \`src/export/browser.py\` fixed agenda/introduction/conclusion/references slaydlarini tegishli renderer role’lariga map qiladi.
- Existing \`PresentationOutline\` interfeysi saqlandi; wallet, order, pricing, DB va dizayn asset’lariga o‘zgartirish kiritilmadi.

**Muhim cheklov:** references slaydi hozircha AI qaytargan matn bilan to‘ldiriladi; manbalarni tashqi web orqali tekshirish va source provenance hali bajarilmagan. Bu bosqichda haqiqiy manba tekshirildi deb da’vo qilinmaydi.

### 28.3. Regression va CI dalili

- Dastlabki CI urinishida 4 ta eski test yangi fixed role va qat’iy visual contract bilan mos kelmadi. Testlar yangi talabga yangilandi.
- Yakuniy GitHub Actions run: **161/161 test muvaffaqiyatli**, Python compile va Mini App JS syntax check ham muvaffaqiyatli.
- PR #57 squash merge: \`3a0fa93e636e29b39de73cee97fbf06e9dca6f8e\`.

### 28.4. 2D branchda keyingi tuzatish

Hozir \`stage-2d/ai-validation-repair\` branchda noto‘g‘ri JSON/contract natijasidan keyin Gemini’ga faqat bir marta, xato sababi bilan, qayta generatsiya so‘rovi yuborish mexanizmi qo‘shilmoqda. Oldingi noto‘g‘ri JSON promptga qayta joylanmaydi. Bu branch CI’dan o‘tmaguncha production \`main\`ga kiritilmaydi.

### 28.5. Production holati

GitHub \`main\` yangilangan, ammo Alwaysdata SSH kirishi \`This account is currently not available\` xatosi sabab deploy skriptiga yetib bormayapti. Shu sabab serverdagi kod ushbu commit’ga teng deb tasdiqlanmagan; real Telegram order va PPTX/PDF delivery testi ochiq qoladi.

### 28.6. Qolgan asosiy ishlar

- 2B: Gemini provider adapterini production generation pipeline’ga ulash.
- 2C: alohida slide plan/content bosqichlari va references source verification.
- 2D: active template layout ID, region capacity va overflow mapping.
- 2E: Uzbek typography, hallucinated source, long-text overflow va provider failure fixture’lari.
- Template importer: PPTX/POTX → HTML → normalized Template Package oqimini yakunlash.
- Admin Mini App: template upload/publish boshqaruv interfeysi.
- Alwaysdata SSH blokatorini hal qilish, keyin test-gated deploy va production smoke test.


---

## 29. 2026-12-05: 2D bounded repair va 2B provider adapter yakunlandi

### 29.1. 2D — noto'g'ri AI natijasini bir marta tuzatish

- PR #58 main'ga squash merge qilindi: 4d671871a8ca924559d882ebd05c2cf1052fda8d.
- JSON parse yoki shared content contract xatosidan keyin Gemini'ga faqat bitta repair so'rovi yuboriladi.
- Repair prompt original mavzu, slayd soni va barcha qat'iy prompt qoidalarini saqlaydi.
- Oldingi noto'g'ri JSON matni repair promptga qo'shilmaydi; faqat qisqartirilgan/sanitizatsiya qilingan xato sababi beriladi.
- Provider timeout/429/503 retry siyosati repair urinishidan alohida va cheklangan.
- PR CI: **163/163 test muvaffaqiyatli**.

### 29.2. 2B — provider adapter

- PR #59 main'ga squash merge qilindi: 864472508116650edb99b2fb7a8aea3311ccd74b.
- src/ai/provider.py ichida provider-neutral AIProvider protokoli va GeminiProvider implementatsiyasi yaratildi.
- Google GenAI SDK chaqiruvi main_bot.py dan adapterga ko'chirildi; presentation parser va renderer provider SDK tafsilotlarini bilmaydi.
- Model nomi GEMINI_MODEL, output token limiti GEMINI_MAX_OUTPUT_TOKENS orqali boshqariladi; .env.example yangilandi.
- Adapter JSON MIME output so'raydi, prompt/token limitlarini tekshiradi va provider exception'larini yuqori qatlamdagi bounded retry siyosatiga uzatadi.
- Deterministic mock testlar tashqi Gemini API chaqiruvisiz bajariladi.
- PR CI: **170/170 test muvaffaqiyatli**.

### 29.3. Joriy AI pipeline holati

Mini App → generate_outline → GeminiProvider → JSON parse → Presentation Content Contract → bounded repair (zarur bo'lsa) → PresentationOutline → HTML/CSS export

**Hali bajarilmagan:** alohida slide-plan va slide-by-slide generation; references uchun real source discovery/verifikatsiya; active template layout ID va region capacity mapping; overflow-aware content repair; Uzbek typography va hallucinated-source fixture'lari.

### 29.4. Production holati

Ushbu merge'lar GitHub main kodini yangilaydi. Alwaysdata SSH login avvalgi deploy urinishlarida "This account is currently not available" deb qaytargan. Shu sabab yangi provider adapter yoki repair mexanizmi production serverda ishlayapti deb hisoblanmaydi. Deploy faqat SSH kirishi tiklanib, workflow serverga ulana olgach va /health, /miniapp, Telegram webhook hamda test order smoke-check'lari o'tgach tasdiqlanadi.


---

## 30. 2026-12-05: built-in template layout compatibility mapping

### 30.1. Manifest 1.1.0

- PR #61 main'ga squash merge qilindi: 9e8979a1bed740382f9933bcf79bd3172b90c18b.
- Oltita built-in HTML/CSS theme uchun package version 1.1.0 chiqarildi.
- Har bir semantic archetype barqaror template-scoped layout ID oladi: template_id:archetype:v1.
- Har layout uchun region ID, binding type, CSS selector, region word limit, umumiy max word capacity va overflow policy belgilanadi.
- Manifest validator layout ID format/unikalligi, archetype takrorlanmasligi, region metadata va capacity yig'indisi mosligini tekshiradi.

### 30.2. Renderer integratsiyasi

- universal layout planner tanlagan archetype src/templates/catalog.py dagi resolve_layout_compatibility orqali manifest layout ID'siga bog'lanadi.
- Renderer har bir HTML slide elementiga data-layout-id, data-layout-regions, data-layout-capacity-words va kerak bo'lsa data-layout-overflow atributlarini qo'shadi.
- Sig'im oshishi log qilinadi va HTML metadata'da ko'rsatiladi; hozirgi policy report. Avtomatik matn qisqartirish, reflow yoki reject hali bajarilmagan.
- Noma'lum archetype uchun mavjud bo'lmagan layout ID o'ylab topilmaydi — resolver xato qaytaradi.
- Built-in HTML/CSS theme'lar hozir ham umumiy canonical archetype markup'idan foydalanadi; layout ID yangi dizayn yoki alohida CSS layout yaratmaydi.

### 30.3. Regression va CI

- Yangi testlar: explicit layout ID, region metadata, capacity overflow flag, manifest duplicate ID/archetype va version migration fixture'lari.
- Birinchi CI urinishida eski test fixture'lar 1.0.0 package versiyasiga bog'langanligi va renderer plan'ga region/capacity metadata'ni ko'chirmagani aniqlandi; ikkalasi tuzatildi.
- Yakuniy GitHub Actions run: **177/177 test muvaffaqiyatli**, Python compile va Mini App JS syntax check ham muvaffaqiyatli.

### 30.4. Hali ochiq 2D/2E vazifalar

- Order yaratilganda active DB template manifest version/hash snapshot'ini saqlash va worker/export'ga shu snapshot'ni uzatish.
- Capacity overflow uchun bounded AI content repair yoki aniq rejection; hozircha faqat report.
- Region-specific content binding va haqiqiy CSS layout variantlari; hozirgi region selector metadata va semantic layout ID bilan cheklangan.
- Uzbek glyph/typography, references source verification, hallucinated-source va long-text overflow fixture'lari.

### 30.5. Production cheklovi

PR #61 GitHub main'ga birlashtirilgan, ammo Alwaysdata SSH login blokatori hal bo'lmagan. Serverda package 1.1.0 seed bo'lganini yoki renderer metadata production'da ishlayotganini tasdiqlamaymiz. Deploy va real Telegram order/PPTX smoke test SSH kirishi tiklangandan keyin bajariladi.


---

## 31. 2026-12-05: native editable PPTX — joriy eksport qarori

### 31.1. Nega eksport qayta yozildi

Oldingi eksport HTML slaydlarning har birini screenshot qilib PPTX ichiga bitta katta rasm sifatida joylashtirgan. Bu PowerPoint'da matn va elementlarni alohida tahrirlash talabiga javob bermaydi. Bundan tashqari, Mini App foydalanuvchiga PDF ham yuborayotgan edi. Bu loyiha egasining PPTX-only talabiga mos emas edi.

### 31.2. Amalga oshirilgan yechim

- PR #64 main'ga squash merge qilindi: 421e824e9a6e843177b600d838afb901643d8685.
- src/export/pptx_native.py native PowerPoint renderer yaratadi.
- Matnlar text box; comparison card, process/timeline, accent va chart bar'lar native shapes; jadvallar PowerPoint table sifatida yaratiladi.
- PPTX ichida full-slide screenshot yoki p:pic rasm obyektlari bo'lmasligi eksport vaqtida tekshiriladi.
- HTML semantic renderer kontent modelini va layout mapping'ni tekshiradi; native PPTX renderer xuddi shu normalized slide object'lardan foydalanadi.
- Mini App endi Telegram chatga bitta .pptx hujjat yuboradi; PDF yaratish va yuborish oqimdan olib tashlandi.
- ExportedDeck API'da PDF artifact yo'q.
- PR #65 requirements'dan Playwright va pypdf'ni olib tashladi, CI'dan Chromium install'ni va deploy workflow'dan Chromium download/cache bosqichlarini olib tashladi.
- README va deploy yo'riqnomasi PPTX-only oqimga moslandi.

### 31.3. CI dalili

- PR #64: 179/179 test muvaffaqiyatli; native editable PPTX testlari 10 slayd, text extraction, native table, chart shapes, comparison shapes va nol picture-shape shartlarini tekshiradi.
- PR #65: 179/179 test muvaffaqiyatli; Python compile va Mini App JavaScript syntax check ham o'tdi.
- Main merge SHA PR #65: 5fd1c8a975ba36f426bb376922e72ace728f55a8.

### 31.4. Hozirgi chegaralar

- Native PPTX theme palitralari HTML/CSS gradientlarini hozircha solid-color native shakllar bilan yaqinlashtiradi; vizual parity hali PowerPoint'da qo'lda/avtomatik tekshirilishi kerak.
- Image-intent slaydlar hozircha tahrirlash mumkin bo'lgan vector placeholder va image_alt matnini ishlatadi; real image discovery/embedding hali yo'q.
- Chart'lar native editable chart object emas, editable PowerPoint shapes sifatida chiziladi.
- Har bir native text box va jadval cell uchun PowerPoint TEXT_TO_FIT_SHAPE auto-fit yoqilgan; bu matnni shakl ichiga moslab kichraytiradi. Region capacity overflow baribir report qilinadi; bounded AI content shortening yoki qat'iy reject/repair hali ochiq.
- Template manifest version/hash order yaratilganda snapshot qilinmaydi; worker active manifest o'zgarishidan himoyalanishi kerak.

### 31.5. Joriy release contract — eski PDF talablaridan ustun

**Foydalanuvchiga faqat tahrirlash mumkin bo'lgan 16:9 PPTX yuboriladi. PDF yaratilmaydi va yuborilmaydi.** Ushbu qaror hujjatning oldingi bo'limlaridagi PPTX+PDF, dual export, PDF page count, PDF delivery yoki PDF arxiviga oid eski bandlarni bekor qiladi; ular tarixiy reja sifatida o'qilsin, amaldagi acceptance criteria emas.

### 31.6. Production holati

PR #64 va #65 GitHub main'ga birlashtirilgan. Alwaysdata SSH user avvalgi deploy urinishlarida `This account is currently not available` qaytargan. Shu sababli native editable PPTX production'da ishlayapti deb tasdiqlanmaydi. Server deploy, PowerPoint desktop open/repair smoke test, real Telegram order, wallet debit/refund va delivery testlari SSH tiklangandan keyin bajariladi.

### 31.7. Keyingi eng muhim ishlar

1. PowerPoint desktop/LibreOffice real open/render test; 10, 15 va 25 slayd, barcha 6 theme.
2. Uzun title, 5–8 bullet, table 10x6, comparison, process/timeline va chart overflow fixture'lari; native PowerPoint auto-fit bor, region-specific bounded AI repair/rejection qolgan.
3. Image retrieval/asset pipeline va haqiqiy rasmni alohida picture sifatida qo'shish (full-slide screenshot emas).
4. Template manifest version/hash snapshot'ini order bilan bog'lash.
5. References source discovery va citation verification.
6. Alwaysdata SSH access'ni tiklash va verified main deploy + /health + /miniapp + real Telegram smoke test.


### 31.8. 2026-12-05: PowerPoint text auto-fit

- PR #67 main'ga squash merge qilindi: 8c20886ab1853bfdc8d486895d0e4fec4bbff239.
- Har bir populated native text box va jadval cell uchun MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE yoqildi.
- Bu PowerPoint ochilganda matnni mavjud shape ichiga moslash uchun font size'ni kamaytirish imkonini beradi; matnni kesib tashlamaydi.
- Testlar text box va native table cell auto-fit sozlamasini tekshiradi.
- CI: **179/179 test muvaffaqiyatli**.
- Bu AI content repair yoki region-specific capacity reject o'rnini bosmaydi; overflow marker/report saqlanadi.

---

## 2026-12-05 — 0-bosqich qayta auditi (ustuvor yangilanish)

**Joriy audit hisoboti:** [docs/STAGE_0_FULL_AUDIT_20261205.md](docs/STAGE_0_FULL_AUDIT_20261205.md)

Audit main HEAD 7591a5522d304cb2c49ac97eef43e8fc5fae6c72 bo‘yicha qayta bajarildi. Repository/source audit qismi tugallandi: 95 tracked file, canonical WSGI/webhook + Mini App-only runtime, wallet ledger, durable generation queue, SQLite FSM, AI contract/provider, template catalog, native editable PPTX export, CI/deploy workflow va ochiq PR’lar tekshirildi.

Oldingi hujjatdagi ayrim xulosalar eskirgan: billing ledger, durable queue, SQLite FSM, admin API va webhook route guard endi mavjud. PDF + image-based PPTX talabi bekor qilingan; amaldagi mahsulot — faqat editable PPTX. Batafsil dalillar yangi audit hisobotida.

**0-bosqich qarori:** repository/source audit — bajarildi. Production server SHA, backup/restore, live smoke-test va Telegram E2E — Alwaysdata SSH login blokatori sabab ochiq. GitHub Tests run #47492653227 muvaffaqiyatli, ammo Deploy run #47492693620 muvaffaqiyatsiz. Shuning uchun butun 0-bosqichni 100% yopilgan deb belgilash mumkin emas; production release bloklangan.
