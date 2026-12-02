# TEZ SLAYD — YAKUNIY TEXNIK TOPSHIRIQ VA ISHGA TUSHIRISH REJASI

> Ushbu hujjat Tez Slayd loyihasini ishlab chiqish, xatolarni bartaraf etish, production muhitiga xavfsiz chiqarish va real foydalanuvchilar uchun tayyorlash bo‘yicha yagona nazorat hujjatidir.
>
> **Muhim qoida:** hujjatda yozilgan talab bajarilgan hisoblanmaydi. Har bir bosqich kod, test va production tekshiruvi bilan tasdiqlanishi shart.

## 1. Hozirgi holat va tasdiqlangan production xatosi

2026-12-03 kuni foydalanuvchi Alwaysdata terminalida quyidagi holatni tekshirdi:

- Server papkasi: `/home/tez-slayd-bot/app`
- Git branch: `main`
- Git holati: `main...origin/main` — ishchi daraxt toza va origin bilan sinxron.
- Serverdagi commit: `39c4b97` — `docs: define webhook-only production and deployment requirements`.
- `webhook_app.py` mavjud emas.
- `wsgi.py` mavjud emas.

Bu natija serverda Git sinxronlash xatosi borligini anglatmaydi. Server aynan `main` branchdagi commit bilan teng. Muammo shundaki, production webhook kodi hali `main` branchga kiritilmagan.

Webhook implementatsiyasi GitHub’dagi Draft PR #19 da, `feature/webhook-production-runtime` branchida turibdi:

- PR: https://github.com/Ergashev-sh/Tez-slayd/pull/19
- Branch: `feature/webhook-production-runtime`
- PR holati: ochiq, Draft, merge qilinmagan.
- PR head commit: `4c3566e`.

Oldingi production tekshiruvlarida:

- `https://tez-slayd-bot.alwaysdata.net/health` HTTP 502 qaytargan.
- Telegram webhook ma’lumotida webhook faol bo‘lgan, lekin oxirgi xato 502 va navbatda 5 ta pending update qayd etilgan.

**Xatoning hozircha tasdiqlangan sababi:** Telegram update yuborayotgan HTTP manzilga Alwaysdata tomonidan ishlaydigan WSGI ilovasi javob bermagan. Serverning `main` branchida WSGI kirish fayllari yo‘qligi sababli hozirgi kod bilan webhook endpoint ishlamaydi. 502 ning yakuniy ildiz sababi faqat WSGI sayt sozlamasi, deploy va real HTTP tekshiruvlaridan keyin to‘liq tasdiqlanadi.

### Bu xatoni tuzatish bo‘yicha majburiy ishlar

1. PR #19 dagi kodni shunchaki ko‘r-ko‘rona merge qilmaslik; avval uni joriy arxitektura, routerlar, konfiguratsiya va ma’lumotlar bazasi bilan solishtirib tekshirish.
2. Webhook ilovasini loyihaning amaldagi `src/` arxitekturasiga moslashtirish. Eski `main_bot.py` ichidagi vaqtinchalik yoki takroriy handlerlar production uchun yagona manba bo‘lib qolmasin.
3. Webhook endpoint, WSGI entrypoint, navbat, xavfsizlik, restartdan tiklanish va xatolarni qayta ishlash bo‘yicha testlarni yozish.
4. CI testlari muvaffaqiyatli o‘tmaguncha PR’ni merge qilmaslik.
5. Merge va GitHub deploy tugagach, Alwaysdata saytini aynan shu WSGI ilovasiga ulash.
6. `/health` HTTP 200 qaytarishini, Telegram webhook URL to‘g‘riligini va `/start` update’i botga yetib borishini tekshirish.
7. Shundan keyingina to‘liq taqdimot yaratish, fayl yuborish, to‘lov va admin jarayonlarini production’da sinash.

### 1.1. 2026-12-03 terminal tekshiruvining yakuniy talqini

Keyingi terminal tekshiruvi yuqoridagi holatni yanada aniq tasdiqladi:

```text
## GIT HOLATI
main...origin/main

## HOZIRGI COMMIT
39c4b97 (HEAD -> main, origin/main)
docs: define webhook-only production and deployment requirements

## WEBHOOK FAYLLARI
webhook_app.py: mavjud emas
wsgi.py: mavjud emas
```

Bu yerda muhim farq bor: server GitHub’dan ortda qolmagan va Git checkout buzilmagan. Serverda aynan `main` dagi kod turibdi, lekin webhook runtime kodi hali `main` ga qo‘shilmagan. Shu sababli hozircha serverda qayta-qayta `git pull` qilish foyda bermaydi — Git faqat joriy branch tarkibini olib keladi, boshqa branch’dagi Draft PR fayllarini avtomatik qo‘shmaydi.

Oldingi tekshiruvda Python bot process’i ham ishlamayotgani aniqlangan. Telegram webhook faol bo‘lib turgani bilan, so‘rovni qabul qiladigan WSGI ilova bo‘lmasa, Telegram update’lari qayta ishlanmaydi. Pending update’lar botga javob kelguncha Telegram tomonida kutib qolishi yoki qayta yuborilishi mumkin.

**Shuning uchun bu muammoni polling’ni qo‘lda yoqish bilan aylanib o‘tish mumkin emas.** Bu faqat ikkinchi ishga tushirish usulini yaratib, webhook bilan to‘qnashuv xavfini oshiradi. To‘g‘ri yechim — webhook kodini tekshirish, `main` ga xavfsiz integratsiya qilish, Alwaysdata WSGI saytini shu kodga ulash va Telegram’ga aynan shu endpointni ishlatish.

### 1.2. Webhook orqali ishlashning majburiy texnik shartlari

Webhook — shunchaki Telegram’da webhook URL o‘rnatish emas. Quyidagi qismlarning barchasi birgalikda ishlashi kerak:

1. GitHub `main` branch’da `webhook_app.py` va `wsgi.py` bo‘lishi.
2. Alwaysdata Python WSGI sozlamasi `/home/tez-slayd-bot/app/wsgi.py` faylini `application` callable bilan yuklashi.
3. `webhook_app.py` Telegram yuborgan `POST /telegram/webhook` so‘rovini qabul qilishi.
4. Secret token tekshirilishi; noto‘g‘ri yoki ruxsatsiz so‘rov rad etilishi.
5. Update avval SQLite’dagi persistent navbatga yozilishi, shundan keyingina Telegram’ga HTTP 200 qaytarilishi.
6. Navbatdagi update yagona canonical aiogram Dispatcher va kerakli bot routerlariga uzatilishi.
7. Server restart’dan keyin navbat tiklanishi va tugallanmagan update’lar nazoratli qayta ishlanishi.
8. `GET /health` HTTP 200 qaytarishi; bu endpoint WSGI runtime, DB va navbat holatini tekshirishi.
9. Production’da polling umuman ishga tushmasligi.

PR #19 hozircha Draft bo‘lib qoladi: undagi kod eski `main_bot.py` routerlariga tayanadi, shuning uchun uni yakuniy Gamma/production arxitekturasiga mosligi tekshirilmasdan merge qilish mumkin emas. PR’dagi testlar yozilgan bo‘lishi CI muvaffaqiyatli o‘tganini anglatmaydi. Merge’dan oldin real CI natijasi, WSGI import testi, queue recovery, duplicate update/idempotency va Telegram smoke-test talablari yopilishi shart.

## 2. Nega aynan webhook orqali ishlash kerak?

Tez Slayd production muhiti Alwaysdata’da joylashgan. Telegram botni production’da **webhook + Python WSGI** orqali ishlatish kerak. Polling production uchun ishlatilmaydi.

### Polling va webhook farqi

- **Polling:** bot serveri Telegram’ga qayta-qayta `getUpdates` so‘rovi yuborib, yangi xabarlarni o‘zi tekshiradi.
- **Webhook:** Telegram yangi xabar kelishi bilan bizning serverimizdagi HTTPS endpointga HTTP POST yuboradi. WSGI ilovasi shu update’ni qabul qiladi va bot handlerlariga uzatadi.

Bizning holatimizda webhook tanlanishining sabablari:

1. Alwaysdata’da doimiy ishlaydigan Python WSGI web-ilova mavjud bo‘lishi kerak.
2. Telegram update’lari aniq HTTPS endpointga keladi.
3. Webhook va pollingni bir vaqtda ishlatish mumkin emas; ular `getUpdates` va webhook rejimlari bo‘yicha o‘zaro to‘qnashadi.
4. Server restart bo‘lganda botni qo‘lda terminalda ishga tushirishga bog‘liq bo‘lmaslik kerak.
5. GitHub orqali deploydan keyin WSGI saytini restart qilish va health-check bilan tekshirish mumkin bo‘lishi kerak.

**Qat’iy talab:** production’da `start_polling()`, `python main_bot.py` yoki `python -m src.main` orqali ikkinchi bot jarayonini ishga tushirmaslik. Bitta production kirish nuqtasi — `wsgi.py:application`.

### Production oqimi

```text
Foydalanuvchi Telegram’da xabar yuboradi
                |
                v
Telegram HTTPS POST yuboradi
                |
                v
https://tez-slayd-bot.alwaysdata.net/telegram/webhook
                |
                v
Alwaysdata Python WSGI (wsgi.py:application)
                |
                v
Webhook xavfsizlik tekshiruvi
                |
                v
Update SQLite navbatiga ishonchli yoziladi
                |
                v
Aiogram Dispatcher va tegishli handler
                |
                v
Buyurtma / AI generator / ma’lumotlar bazasi
                |
                v
Tayyor PPTX Telegram orqali foydalanuvchiga yuboriladi
```

## 3. Alwaysdata production konfiguratsiyasi

Mavjud saytni qayta ishlatish kerak; tasodifan ikkinchi sayt yaratib yuborilmasin.

| Maydon | Talab qilinadigan qiymat |
|---|---|
| Site type | Python WSGI |
| Application path | `/home/tez-slayd-bot/app/wsgi.py` |
| Callable | `application` |
| Working directory | `/home/tez-slayd-bot/app` |
| Virtualenv | `/home/tez-slayd-bot/app/.venv` |
| Public URL | `https://tez-slayd-bot.alwaysdata.net` |
| Webhook endpoint | `/telegram/webhook` |
| Health endpoint | `/health` |

Alwaysdata boshqaruv panelidagi Web → Sites bo‘limida amaldagi sayt konfiguratsiyasi tekshiriladi. Kodni GitHub’ga yuborish Alwaysdata panelidagi Application path yoki Site type qiymatini o‘z-o‘zidan o‘zgartirmaydi.

### Kerakli endpointlar

- `GET /health` — WSGI runtime va zarur resurslar holatini xavfsiz tekshiradi.
- `POST /telegram/webhook` — Telegram update’larini qabul qiladi.
- Noto‘g‘ri secret bilan kelgan so‘rov rad etiladi.
- Update navbatga yozilmaguncha Telegram’ga muvaffaqiyatli qabul qilindi deb javob qaytarilmaydi.
- Token, webhook secret, foydalanuvchining shaxsiy ma’lumotlari va to‘liq update payload loglarga chiqarilmaydi.

### Webhook xavfsizligi va ishonchliligi

- Telegram yuboradigan `X-Telegram-Bot-Api-Secret-Token` tekshiriladi.
- Secret taqqoslash constant-time usulida bajariladi.
- Update ID unique bo‘lishi va takroriy update ikkinchi marta navbatga qo‘shilmasligi kerak.
- Update avval persistent navbatga yoziladi, keyin HTTP 200 qaytariladi.
- Jarayon to‘xtab qolganida `processing` holatidagi update’lar tiklanishi kerak.
- Xato bo‘lgan update’lar nazoratli retry va maksimal urinish siyosatiga ega bo‘lishi kerak.
- To‘lov, balans, buyurtma yaratish va fayl yuborish kabi yon ta’sirli amallar idempotent bo‘lishi shart.
- WSGI workerlar soni, asyncio event loop va background worker hayot sikli Alwaysdata uWSGI modelida real sinovdan o‘tkaziladi.
- Health endpoint oddiy tekshiruv so‘rovi sababli runtime’ni keraksiz ishga tushirib yubormasligi, maxfiy ma’lumotlarni ko‘rsatmasligi kerak.
- WSGI jarayonida bir nechta worker ishlatilsa, navbatni parallel olib ketish va FSM holatlari bo‘yicha poyga holatlari yuzaga kelmasligi kafolatlanishi kerak.

### Muhim cheklovlar

PR #19 dagi hozirgi taklifda FSM `MemoryStorage` orqali ishlaydi. Bu WSGI jarayoni restart bo‘lganda foydalanuvchining davom etayotgan suhbat holati yo‘qolishi mumkinligini anglatadi. Production’ga chiqarishdan oldin FSM’ni persistent SQLite yoki Redis storage’ga ko‘chirish talab qilinadi.

Navbatning `at-least-once` modeli ayrim update’larni qayta ishlashga olib kelishi mumkin. Shu sababli buyurtma va to‘lov handlerlari takroriy update kelganda ikkinchi marta pul yechmasligi, balans qo‘shmasligi yoki dublikat buyurtma yaratmasligi kerak.

## 4. GitHub va deploy qoidalari

- Asosiy production branch — `main`.
- Ishlab chiqish va tuzatishlar alohida feature branchlarda bajariladi.
- `main` ga faqat testdan o‘tgan, ko‘rib chiqilgan o‘zgarishlar merge qilinadi.
- Deploy GitHub Actions orqali bajariladi.
- SSH secret nomi aynan `SSH_PRIVATE_KEY`; `SSH_PRIVATE_KEY_B64` ishlatilmaydi.
- Alwaysdata avtomatik restart uchun `ALWAYSDATA_API_KEY` va `ALWAYSDATA_SITE_ID` GitHub Secrets’da bo‘lishi mumkin. Ular bo‘lmasa, deploydan keyin Alwaysdata panelida restart qo‘lda bajariladi.
- `.env`, `.venv/`, foydalanuvchi ma’lumotlari, SQLite production bazasi, `data/`, `logs/` va dizayn aktivlari deploy paytida o‘chirib yuborilmasin yoki ustidan yozilmasin.
- GitHub’da hech qachon haqiqiy BOT_TOKEN, GEMINI_API_KEY, SSH private key yoki boshqa maxfiy qiymatlar saqlanmasin.

## 5. Botning yakuniy mahsulot talablari

### Foydalanuvchi oqimi

- Xizmat o‘zbek talabalari uchun mo‘ljallangan.
- Foydalanuvchi taqdimot yaratish uchun mavzuni kiritadi.
- Natija tahrirlash mumkin bo‘lgan PowerPoint `.pptx` formatida bo‘ladi.
- Slayd nisbati 16:9.
- Slaydlar soni 10 tadan 25 tagacha, barcha butun qiymatlar: 10, 11, 12, ... 25.
- Mazmun mavzuga mos, mantiqiy tuzilgan, o‘zbek tilida ravon va takrorlanishlardan xoli bo‘lishi kerak.
- Slaydlarda mavzuga mos rasmlar, jadvallar, diagrammalar va boshqa vizual elementlar ishlatilishi mumkin.
- Yakuniy fayl yuborilishidan oldin PPTX validatsiya qilinadi.

### Dizaynlar va PowerPoint shablonlari

- `New dizayn` papkasi va uning aktivlari dizayn bo‘yicha asosiy manba hisoblanadi.
- Mavjud dizayn fayllari, CSS, JS, preview va rasmlar ruxsatsiz almashtirilmasin yoki qayta chizilmasin.
- HTML/CSS dizaynlari alohida katalogda, PowerPoint shablonlari alohida katalogda yuritiladi.
- Yangi dizayn/shablon qo‘shilganda katalog avtomatik kengayishi kerak.
- Admin yuklagan PPTX/POTX shablonlar 20 MB gacha qabul qilinadi; kamida 10 slaydli fayllar tekshiriladi.
- Shablon tahlilida rang, shrift, fon, maket, rasm, jadval, diagramma va kompozitsiya xususiyatlari olinadi.
- Tizim asl shablonning vizual uslubini saqlagan holda yangi mavzuga mos slaydlar yaratadi.
- Placeholder markerlar: `{{MAVZU}}`, `{{MUALLIF}}`, `{{GURUH}}`, `{{XULOSA}}`, `{{ADABIYOTLAR}}`.

### Mini App

- Asosiy ko‘rinish och ko‘k va oq ranglarga tayangan, pul/balans joylarida me’yorida yashil aksent ishlatilgan bo‘lsin.
- Interfeys minimal, toza, mobilga mos va ikonkalarga tayangan bo‘lsin.
- Foydalanuvchi tanlagan tarif va dizayn aniq ko‘rinadigan tanlangan holatga ega bo‘lsin.
- Bot ichidan ochilgan Mini App noto‘g‘ri ravishda “bot ichidan oching” deb rad etilmasin.
- Admin tugmalari faqat adminlarga ko‘rinsin.
- Barcha tugmalar real backend amallariga ulangan va xatolik holatlari tushunarli bo‘lsin.

### Balans va qo‘lda tasdiqlanadigan to‘lov

- Asosiy to‘lov modeli — foydalanuvchining UZS balansini qo‘lda to‘ldirish.
- Minimal to‘ldirish: 5 000 so‘m; yuqori chegara belgilanmaydi.
- Foydalanuvchi to‘lov chekini yuboradi.
- Chek adminlarga ko‘rib chiqish uchun yuboriladi.
- Kamida bitta admin tasdiqlagandan keyingina balansga mablag‘ qo‘shiladi.
- Rad etilganda sabab foydalanuvchiga ko‘rsatiladi.
- Balansdan buyurtma summasi faqat bir marta yechiladi.
- Yetarli balans bo‘lmasa, foydalanuvchi balansni to‘ldirish oqimiga yo‘naltiriladi.
- To‘lov tasdiqlash, balansga pul qo‘shish va buyurtma yaratish idempotent bo‘lishi shart.

### Admin panel

Admin panelda kamida quyidagi bo‘limlar bo‘lsin:

- Umumiy ko‘rsatkichlar.
- Buyurtmalar.
- Foydalanuvchilar.
- Dizayn va PPTX shablonlar.
- To‘lov so‘rovlari.
- Tizim holati va xatoliklar.
- Adminlarni boshqarish.
- Qo‘llab-quvvatlash va foydalanuvchiga javob yuborish.

## 6. Majburiy bosqichma-bosqich yakunlash rejasi

### 0-bosqich — Hozirgi holatni muzlatib, audit qilish

- `main` commitini va server holatini qayd etish.
- Barcha ochiq PR va branchlarni ko‘rib chiqish.
- Qaysi arxitektura production uchun haqiqiy manba ekanini belgilash.
- `.env`, DB va dizayn aktivlarini himoyalash.
- Takroriy yoki eskirgan entrypointlarni aniqlash.

**Qabul mezoni:** production kodi va deploy manbasi aniq, ma’lumotlar yo‘qolish xavfi yo‘q.

### 1-bosqich — Webhook va WSGI muammosini to‘liq tuzatish

- PR #19 ni joriy `src/` arxitekturasiga moslashtirish.
- WSGI import va startup jarayonini tekshirish.
- Secret tekshiruvi, durable queue, retry va idempotency testlarini qo‘shish.
- Persistent FSM storage’ni joriy etish.
- Alwaysdata uWSGI bilan mosligini tekshirish.
- CI: compile, unit test va webhook testlarini muvaffaqiyatli o‘tkazish.
- PR’ni ko‘rib chiqib, keyin merge qilish.
- Alwaysdata saytini `wsgi.py:application` ga yo‘naltirish.
- Deploy, restart, `/health` va Telegram `/start` testlarini bajarish.

**Qabul mezoni:** HTTP 200 health-check, Telegram webhook to‘g‘ri URL’da, `/start` javob beradi, polling jarayoni yo‘q.

### 2-bosqich — Ma’lumotlar bazasi va buyurtma hayot sikli

- Jadvallar va migratsiyalarni audit qilish.
- Foydalanuvchi, balans, buyurtma, dizayn, shablon, to‘lov, referal va admin jadvallarini to‘g‘ri ajratish.
- Unique constraint, foreign key, indeks va tranzaksiyalarni qo‘shish.
- Buyurtma statuslari va xato holatlarini belgilash.
- Takroriy callback/update’lar uchun idempotency kalitlarini qo‘llash.

**Qabul mezoni:** parallel yoki takroriy so‘rovlarda ma’lumot buzilmaydi, pul ikki marta yechilmaydi.

### 3-bosqich — AI kontent va PPTX generator

- Gemini model konfiguratsiyasini markazlashtirish.
- API xatolari, quota, 429, 503 va timeout uchun retry/backoff.
- Mavzu bo‘yicha slayd rejasini yaratish.
- Har bir slayd uchun mazmun va vizual ko‘rsatmalar tayyorlash.
- 10–25 slaydning har bir qiymatini test qilish.
- PPTX 16:9, matn sig‘ishi, rasm mavjudligi, shrift va fayl ochilishini tekshirish.
- Xato bo‘lgan buyurtmaga qayta urinish imkoniyatini qo‘shish.

**Qabul mezoni:** 10, 15, 20 va 25 slaydli real PPTX fayllar yaratilib, validatsiyadan o‘tadi.

### 4-bosqich — Dizayn va shablon tizimi

- `New dizayn` aktivlarini saqlab qolish.
- HTML/CSS preview va render jarayonini birlashtirish.
- PPTX/POTX yuklash, tekshirish, tahlil va katalogga qo‘shishni amalga oshirish.
- Shablon uslubini qayta ishlatish mexanizmini yaratish.
- Slayd preview va yakuniy PPTX ko‘rinishini tekshirish.

**Qabul mezoni:** kamida bitta HTML/CSS dizayn va bitta foydalanuvchi/admin shabloni bilan to‘liq taqdimot yaratiladi.

### 5-bosqich — Mini App va admin panel

- Barcha sahifalarni backend API bilan ulash.
- Tanlangan dizayn/tarif holatlarini to‘g‘ri ko‘rsatish.
- Telegram WebApp initData serverda tekshirilishi.
- Admin huquqlarini server tomonda tekshirish.
- Yuklash progressi, bekor qilish va xatolarni ko‘rsatish.
- Mobil qurilmalarda real Telegram ichida test qilish.

**Qabul mezoni:** asosiy foydalanuvchi va admin oqimlari boshidan oxirigacha ishlaydi.

### 6-bosqich — Balans, to‘lov va referal

- Chek yuborish, admin tasdig‘i/rad etishi.
- Balansni tranzaksion va idempotent yangilash.
- Buyurtma uchun balansni bir marta yechish.
- Obuna, bepul imkoniyat va referal mukofotlarini hisoblash.
- Barcha pul operatsiyalarini audit jurnalida saqlash.

**Qabul mezoni:** testlarda balans noto‘g‘ri o‘zgarmaydi, takroriy tasdiq pulni takror qo‘shmaydi.

### 7-bosqich — To‘liq QA va production ishga tushirish

- Yangi foydalanuvchi oqimi.
- Eski foydalanuvchi oqimi.
- Admin oqimi.
- To‘lov va balans.
- 10–25 slayd generator.
- HTML/CSS va PPTX shablon.
- Telegram webhook restartdan tiklanishi.
- Server xatosi, Gemini quota, tarmoq uzilishi va retry.
- Fayl yuborilishi va arxiv.
- Loglar, monitoring va backup.

**Qabul mezoni:** kritik va yuqori darajadagi xatolar qolmagan, barcha asosiy end-to-end testlar muvaffaqiyatli, production health barqaror.

## 7. Production ishga tushgan deb hisoblash shartlari

Quyidagilarning barchasi tekshirilmaguncha loyiha tayyor yoki daromad olishga tayyor deb e’lon qilinmasin:

- [ ] GitHub CI muvaffaqiyatli.
- [ ] Server `main` branchdagi tasdiqlangan commitda.
- [ ] Alwaysdata Python WSGI sozlamasi to‘g‘ri.
- [ ] `/health` HTTP 200.
- [ ] Telegram webhook URL to‘g‘ri va oxirgi xato yo‘q.
- [ ] Polling jarayoni yo‘q.
- [ ] Telegram `/start` javob beradi.
- [ ] Foydalanuvchi mavzu kiritib buyurtma bera oladi.
- [ ] 10–25 slaydli PPTX yaratish sinovdan o‘tgan.
- [ ] PPTX fayl foydalanuvchiga yetib boradi.
- [ ] Balansdan pul bir marta yechiladi.
- [ ] Admin chekni tasdiqlay/rad eta oladi.
- [ ] Xatolik bo‘lgan buyurtma qayta urinilishi mumkin.
- [ ] Server restartidan keyin webhook va navbat tiklanadi.
- [ ] Backup va loglar ishlaydi.

## 8. O‘zgartirish mumkin bo‘lmagan xavfsizlik qoidalari

1. Production bazasi, `.env`, `.venv`, foydalanuvchi fayllari va dizayn aktivlarini tasdiqsiz o‘chirmaslik.
2. `main` branchga tekshirilmagan kodni bevosita yozmaslik.
3. Pollingni webhook bilan birga ishga tushirmaslik.
4. Bot tokeni, API kalitlari va SSH kalitlarini chat, log yoki GitHub’ga chiqarmaslik.
5. Testdan o‘tmagan kodni production’ga deploy qilmaslik.
6. Faqat “server ishlayapti” degan natija bilan bot tayyor deb hisoblamaslik; haqiqiy Telegram xabari va PPTX buyurtmasi bilan tekshirish.
7. Xatolikni yashirmaslik: har bir bosqichda bajarilgan, bajarilmagan va tekshirilmagan ishlar alohida qayd etilsin.

---

**Yakuniy maqsad:** Tez Slayd — Telegram webhook orqali uzluksiz ishlaydigan, o‘zbek talabalariga 10–25 slaydli sifatli PowerPoint taqdimotlarini yarata oladigan, dizayn/shablon, balans/to‘lov, admin va monitoring tizimlari to‘liq ishlaydigan, real foydalanuvchilarga xizmat ko‘rsatishga tayyor platforma bo‘lishi kerak.
