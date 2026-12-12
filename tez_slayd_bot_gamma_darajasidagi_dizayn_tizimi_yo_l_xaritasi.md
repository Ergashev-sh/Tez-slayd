# 🚀 TEZ SLAYD BOT — Gamma Darajasidagi Dizayn va Arxitektura Yo‘l Xaritasi

> **0-bosqich audit eslatmasi (2026-12-12):** Quyidagi asl bosqich tavsiflari va acceptance criteria tarixiy mazmuni saqlangan. Ularni `main`ga tekshirmasdan to‘g‘ridan-to‘g‘ri qo‘llash mumkin emas: amaldagi ustuvor qarorlar `YAKUNIY_TEXNIK_TOPSHIRIQ.md` va koddir. 2026-12-12 `main` HEAD `59b476362c43e67d1fddf991beb39cbbd48e84d2` bo‘yicha audit: `docs/GAMMA_PHASE_0_FULL_AUDIT.md`; joriy arxitekturaga mos bajarish rejasi: `docs/GAMMA_IMPLEMENTATION_ROADMAP.md`. Audit source hujjatlarini tayyorladi, lekin production server SHA/backup/live test DNS/SSH cheklovi sabab tasdiqlanmadi. Shu sabab 0-bosqich to‘liq yopilmagan va 1-bosqich hali boshlanmagan.
>
> **Ustuvorlik:** Mini App-only generation; 10–25 slayd, 16:9 native editable PPTX-only; manual UZS wallet/admin review; webhook runtime, SQLite wallet/order/queue/FSM, AI contract va template catalog saqlanadi. PDF, headless Chromium, PostgreSQL JSONB migration, real image fetching, user-project persistence va cron cleanup’ni auditdan tashqari avtomatik qo‘shmang. Eski talablar o‘chirilmaydi; ziddiyat sababi va qarori audit/roadmap’da qayd etilgan.

> **AI Agent uchun ko‘rsatma:** Ushbu hujjat **Tez Slayd Bot** loyihasining slayd dizayni, tuzilishi va eksport sifatini Gamma.app darajasiga olib chiqish uchun mo‘ljallangan bosqichma-bosqich texnik qo‘llanmadir. Har bir bosqichni (Phase) ketma-ket bajaring, avvalgi bosqich to‘liq test qilinib barqaror ishlagandan so‘ng keyingisiga o‘ting.

---

## 🎯 Asosiy Arxitektura Tamoyillari

1. **AI HTML/Dizayn chizmaydi:** Sun'iy intellekt (Gemini) faqat slayd mazmuniga mos **Layout ID** ni tanlaydi va qat'iy belgi limiti (Character Budget) asosida strukturalangan JSON qaytaradi.
2. **Modulli Karta Tizimi (Layout + Theme):** Dizayn ikki mustaqil qatlamga ajratiladi:
   - **Layouts (8–10 ta):** Slaydning geometrik tuzilishi (`cover`, `split_image`, `bento_3`, `timeline`, `big_stats`, `comparison`, `quote_hero`, `bullet_cards`).
   - **Themes (10–15 ta):** Ranglar, shriftlar, soyalar va burchak radiuslari to‘plami (CSS `:root` o‘zgaruvchilari va Python `ThemeConfig` obyektlari).
3. **AlwaysData Resurs Optimallashtiruvi:** Serverda og‘ir headless brauzerlar (Playwright/Chromium) ishlatilmaydi. Veb-ko‘rinish (Preview) mijoz brauzerida (Telegram Mini App) render qilinadi, `.pptx` fayl esa kam RAM (`< 60 MB`) sarflaydigan nativ `python-pptx` + `Pillow` generatori orqali yaratiladi.
4. **Anti-Repetition (Takrorlanishni bloklash):** Ketma-ket ikkita slayd bir xil `layout_type` ga ega bo‘lmasligi shart.

---

## 📋 BOSQICH 1: Dizayn Tokenlari va Mavzular Tizimi (Design Tokens & Themes)

**Maqsad:** Ranglar va shriftlarni koddan ajratish, bitta klik bilan butun taqdimot uslubini o‘zgartirish imkonini yaratish.

### Vazifalar:
1. `design_system/themes.py` va Mini App uchun `static/css/themes.css` fayllarini yarating.
2. Kamida **8 ta professional mavzu** (Theme) konfiguratsiyasini tuzing:
   - `midnight_tech` (To‘q ko‘k-qora fon, neon ko‘k aksent, zamonaviy IT uslubi)
   - `minimal_editorial` (Oq/qaymoqrang fon, qora matn, jiddiy biznes va akademik uslub)
   - `corporate_royal` (To‘q ko‘k va oltin/moviy aksentlar, rasmiy taqdimotlar uchun)
   - `emerald_growth` (Yumshoq yashil va oq kartalar, moliya/ekologiya/startap uchun)
   - `warm_terracotta` (Issiq qum rang va to‘q jigarrang, ijodiy va ta'lim mavzulari uchun)
   - `cyber_violet` (To‘q binafsha gradyent, sun'iy intellekt va innovatsiyalar uchun)
   - `clean_slate` (Och kulrang fon, oq bento kartalar, Apple Keynote uslubi)
   - `sunset_pitch` (Oq fon, to‘q sariq-qizil aksent, pitch-deck va marketing uchun)
3. Har bir mavzu quyidagi **Design Token** larni o‘z ichiga olishi shart:
   - `bg_canvas`: Asosiy slayd foni (HEX)
   - `bg_card`: Karta foni (HEX)
   - `bg_card_alt`: Ikkinchi darajali karta foni (HEX)
   - `text_primary`: Asosiy sarlavha rangi (HEX)
   - `text_secondary`: Tavsif va qo‘shimcha matn rangi (HEX)
   - `accent_primary`: Asosiy urg‘u rangi — ikonkalar, raqamlar, chiziqlar uchun (HEX)
   - `accent_soft`: Aksentning 15% shaffof foni (ikonka doiralari uchun)
   - `border_color`: Karta chegarasi rangi (HEX)
   - `font_heading` va `font_body`: Shrift juftliklari (masalan: `Montserrat` + `Inter`)
   - `border_radius`: Burchak yumaloqligi (`12px` / `16px`)

### Tekshirish mezoni (Acceptance Criteria):
- CSS faylda `:root[data-theme="midnight_tech"]` ko‘rinishida barcha o‘zgaruvchilar mavjud.
- Python’da `get_theme(theme_id)` funksiyasi RGB/HEX qiymatlarni to‘g‘ri qaytaradi.

---

## 🧠 BOSQICH 2: Ikki Bosqichli AI Generatsiya va Qat'iy JSON Sxema

**Maqsad:** Gemini’dan "matn devori" emas, balki vizual boyitilgan (ikonkali, raqamli, rasmli) strukturalangan slayd ma'lumotlarini olish.

### Vazifalar:
1. `services/ai_architect.py` modulini yarating va jarayonni **2 bosqichga** ajrating:
   - **1-qadam (`generate_outline`):** Foydalanuvchi mavzusi va slaydlar soniga qarab avval taqdimot rejasini (Outline) tuzish. Har bir slayd uchun sarlavha, qisqa maqsad va tavsiya etilgan `layout_type` ni qaytarish.
   - **2-qadam (`generate_slides_content`):** Tasdiqlangan reja asosida har bir slaydning to‘liq JSON kontentini yaratish.
2. **8 ta asosiy `layout_type` uchun qat'iy JSON va Belgi Limiti (Character Budget) qoidalarini promptga kiriting:**
   - `cover`: `title` (max 55 belgi), `subtitle` (max 110 belgi), `tag` (max 25 belgi), `image_query` (inglizcha 2-3 so‘z).
   - `split_image`: `title` (max 50), `body` (max 220), `highlights` (max 3 ta qisqa punkt, har biri 45 belgi), `image_position` (`left` yoki `right`), `image_query`.
   - `bento_3`: `title` (max 50), `cards` (aniq 3 ta obyekt: `icon` [Lucide ikonka nomi], `card_title` [max 35], `card_text` [max 110]).
   - `bento_4`: `title` (max 50), `cards` (aniq 4 ta obyekt: `icon`, `card_title` [max 30], `card_text` [max 90]).
   - `timeline_steps`: `title` (max 50), `steps` (3 yoki 4 ta bosqich: `step_num` ["01", "02"...], `step_title` [max 35], `step_desc` [max 100]).
   - `big_stats`: `title` (max 50), `metrics` (3 ta katta ko‘rsatkich: `value` [masalan: "87%", "$2.4M", "3.5x"], `label` [max 35], `subtext` [max 70]).
   - `comparison`: `title` (max 50), `left_col` (`header` [max 30], `points` [3-4 ta, max 65 belgi]), `right_col` (`header` [max 30], `points` [3-4 ta, max 65 belgi]).
   - `chart_insight`: `title` (max 50), `insight_text` (max 180), `chart_type` (`bar` yoki `pie`), `labels` (4-5 ta), `values` (raqamlar ro‘yxati).
3. **Anti-Repetition Validator:** AI javobini qabul qilgandan so‘ng Python kod orqali tekshiring — agar `slides[i].layout_type == slides[i-1].layout_type` bo‘lsa, avtomatik ravishda mos muqobil layoutga o‘zgartiring yoki qayta formatlang.
4. **Rasm Integratsiyasi (`services/image_fetcher.py`):** `image_query` maydoni bor slaydlar uchun Unsplash yoki Pexels API orqali mos (16:9 yoki 4:3) yuqori sifatli rasm URL’ini yuklang va keshlang.

### Tekshirish mezoni:
- Gemini javobi Pydantic (`pydantic.BaseModel`) sxemasi orqali 100% validatsiyadan o‘tadi.
- Hech bir slaydda matn belgilangan limitdan oshib ketmaydi va ketma-ket bir xil layout chiqmaydi.

---

## 🎨 BOSQICH 3: Mini App Uchun Modulli HTML/CSS Render Tizimi

**Maqsad:** Telegram Mini App ichida foydalanuvchiga haqiqiy Gamma darajasidagi interaktiv ko‘rinish va jonli tahrirlash imkonini berish.

### Vazifalar:
1. `templates/layouts/` papkasida har bir `layout_type` uchun alohida toza, semantik HTML komponent yarating (`16:9` nisbatli konteyner ichida CSS Grid va Flexbox bilan).
2. **Vizual Boyitish qoidalari (Visual Polish):**
   - Matnlarni hech qachon bo‘sh fonga tashlamang — ularni yumaloq burchakli, nozik chegarali (`1px solid var(--border-color)`) va yengil soyali kartalar ichiga joylang.
   - `bento_3` va `bento_4` kartalarining yuqori chap qismida `var(--accent-soft)` fonli yumaloq kvadratcha ichida **Lucide Icons** SVG ikonkalarini chiqaring.
   - `big_stats` slaydida raqamlarni katta shriftda (`48px–64px`, `font-weight: 800`, `color: var(--accent-primary)`) ko‘rsating.
3. **Interaktiv Funksiyalar (Mini App UI):**
   - **Live Theme Switcher:** Pastki panelda mavzular palitrasi tugmalari — bosilganda `<html data-theme="...">` atributi o‘zgarib, dizayn 0.1 soniyada yangilansin.
   - **Card Layout Re-roll:** Har bir slayd burchagida *"Layoutni o‘zgartirish"* tugmasi — masalan, `bento_3` ni `timeline_steps` ga yoki `split_image` ni boshqa ko‘rinishga o‘tkazish imkoni.
   - **Inline Editing:** Barcha sarlavha va matn bloklariga `contenteditable="true"` qo‘shing, tahrirlangan matn JSON holatida saqlansin.

### Tekshirish mezoni:
- Barcha 8 ta layout mobil ekranda (Telegram WebView) hech qanday gorizontal scroll yoki matn kesilishisiz (overflow) chiroyli ko‘rinadi.

---

## 📊 BOSQICH 4: Yuqori Sifatli Nativ `.pptx` Eksport Dvigateli

**Maqsad:** Mini App’dagi chiroyli dizaynni AlwaysData serverining kam RAM resursida (`< 60 MB`) 100% tahrirlanadigan PowerPoint faylga aylantirish.

### Vazifalar:
1. `services/pptx_engine/` papkasida modulli generator yarating:
   - `primitives.py`: Yumaloq to‘rtburchak kartalar (`MSO_SHAPE.ROUNDED_RECTANGLE`), soya effektlari, avtomatik matn sig‘dirish (word-wrap va shrift o‘lchamini dinamik moslash) funksiyalari.
   - `icon_renderer.py`: Lucide SVG ikonkalarini `cairosvg` yoki `Pillow` yordamida kerakli `accent_primary` rangida shaffof PNG ga aylantirib, xotirada (`BytesIO`) keshlovchi modul.
   - `chart_builder.py`: `chart_insight` slaydlari uchun `python-pptx` ning nativ `add_chart()` funksiyasi orqali haqiqiy, tahrirlanadigan ustunli (`COLUMN_CLUSTERED`) va doiraviy (`PIE`) diagrammalar chizish.
   - `layout_drawers.py`: Har bir `layout_type` (`draw_cover`, `draw_bento_3`, `draw_split_image`, `draw_timeline`, `draw_big_stats`, `draw_comparison`, `draw_chart`) uchun aniq koordinatali chizish funksiyalari.
2. **Shrift va O‘lcham Xavfsizligi:**
   - Slayd o‘lchami qat'iy Widescreen 16:9 (`13.333 inches x 7.5 inches`).
   - Matn qutisi ichidagi belgilar soniga qarab shrift o‘lchamini avtomatik moslovchi `fit_text()` yordamchi funksiyasini yozing — matn hech qachon karta chegarasidan chiqib ketmasligi kerak.
   - Har bir slayd pastki o‘ng burchagiga nozik slayd raqami (`01`, `02`...) va taqdimot kolontitulini qo‘shing.

### Tekshirish mezoni:
- Yaratilgan `.pptx` fayl Microsoft PowerPoint, LibreOffice va Google Slides’da ochilganda barcha kartalar, ikonkalar, rasmlar va diagrammalar joyida va tahrirlanadigan holatda bo‘ladi.

---

## ⚙️ BOSQICH 5: AlwaysData Optimizatsiya va Ishlab Chiqarishga Tayyorlash

**Maqsad:** Server barqarorligini ta'minlash va xotira to‘lib qolishining oldini olish.

### Vazifalar:
1. **Xotira boshqaruvi (`gc` va `BytesIO`):**
   - Rasmlar va ikonkalar bilan ishlaganda vaqtinchalik fayllarni diskka yozmasdan `io.BytesIO` xotira oqimidan foydalaning va har bir taqdimot yaratilgandan so‘ng `gc.collect()` chaqiring.
   - Yuklangan rasmlarni `Pillow` orqali maksimum `1280x720` o‘lchamgacha kichraytirib (compress) qo‘ying, shunda `.pptx` fayl hajmi 2–4 MB dan oshmaydi va Telegram’da bir zumda yuklanadi.
2. **Ma'lumotlar bazasi:**
   - Taqdimot JSON loyihalarini (foydalanuvchi keyinchalik qayta tahrirlashi va mavzusini o‘zgartira olishi uchun) AlwaysData **PostgreSQL** bazasida `JSONB` ustunida saqlang.
3. **Avtomatik tozalash (Cron / Scheduled Task):**
   - Diskda vaqtinchalik saqlangan eksport fayllarini har 1 soatda tozalovchi `cleanup.py` skriptini yozing.

---

## 🤖 AI Agent Uchun Ishlash Qoidalari

1. **Bir vaqtda faqat bitta bosqichni bajaring.** Har bir bosqich yakunida nimalar qilinganini qisqacha hisobot bering va keyingi bosqichga o‘tish uchun tasdiq so‘rang.
2. **Hardcode qilmang:** Hech bir rang kodi (`#FFFFFF`) yoki shrift nomi HTML/Python layout fayllariga to‘g‘ridan-to‘g‘ri yozilmasin — faqat `Theme` o‘zgaruvchilaridan olinsin.
3. **Xatolarni ushlash (Fallback):** Agar Unsplash rasm topa olmasa yoki ikonka nomi noto‘g‘ri kelsa, tizim to‘xtab qolmasin — avtomatik ravishda mavzuga mos geometrik placeholder yoki standart ikonka qo‘yilsin.

## Auditdan keyingi hujjat o‘zgarishi

Asl talablar yuqorida to‘liq saqlanadi; ushbu izoh ularni o‘chirmaydi, balki joriy qarorlar bilan qanday bajarilishini belgilaydi:

- 1-bosqich: avval mavjud olti active theme ID uchun catalog/theme token parity; sakkiz theme talabi kengaytma sifatida qoladi va yangi schema/legacy mapping bilan bajariladi.
- 2-bosqich: `src/ai/content_contract.py` va amaldagi bir-so‘rov generation’ni saqlab mapping/validation/repeat policy’ni mustahkamlash; Pydantic yoki ikkinchi Gemini call audit/product qarorisiz shart emas.
- 3-bosqich: catalog sample preview’ni generated-deck preview/editor bilan tenglashtirish uchun alohida UI/state work; rasm/inline editing persistence darhol mavjud deb qaralmaydi.
- 4-bosqich: mavjud `src/export/pptx_native.py`-ni bir xil normalized model/theme/layout’ga moslashtirish; native editable bar-shape’lar native Office chart degani emas.
- 5-bosqich: faqat o‘lchangan storage/RAM muammosi uchun optimizatsiya; hozirgi PPTX `BytesIO`; user deck JSON/PostgreSQL va scheduled cleanup avtomatik scope emas.

Aniq fayl, test, xavf, acceptance va PR chegaralari `docs/GAMMA_IMPLEMENTATION_ROADMAP.md`da; batafsil joriy holat `docs/GAMMA_PHASE_0_FULL_AUDIT.md`da.