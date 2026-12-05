# Tez Slayd — 2-bosqich: Template va AI kontent arxitekturasi

Sana: 2026-12-04
Branch: `main`
Holat: 2A contract, 2B Gemini adapter, 2C contract integration, 2D bounded repair/layout mapping va 2F native editable PPTX-only export `main`ga birlashtirilgan. Order-level manifest snapshot, overflow repair, real image assets va source quality fixture’lari hali ochiq. PDF generatsiya/yuborish mahsulot talabiga kirmaydi. Production deploy Alwaysdata SSH blokatori sabab tasdiqlanmagan.

## 1. Maqsad

AI mavzudan akademik jihatdan izchil, o‘zbek tilidagi slayd kontentini ishlab chiqadi. Template/layout tizimi esa shu kontentni tanlangan dizaynning ruxsat etilgan hududlariga joylashtirish uchun strukturali ma'lumot beradi.

Bu bosqichda importer yoki final rendererning parallel/ikkinchi nusxasi yaratilmaydi. PPTX/POTX → ppttohtml.app → HTML → Tez Slayd Template Importer → normalized Template Package oqimi 3-bosqichdagi majburiy standart bo‘lib qoladi.

## 2. Qat’iy arxitektura chegaralari

- Mini App — foydalanuvchi yaratish jarayonining asosiy interfeysi. Yangi mahsulot oqimida alohida `/create` wizard qo‘shilmaydi.
- Gemini SDK `src/ai/provider.py` ichidagi provider-neutral `AIProvider` protokoli va `GeminiProvider` adapteri orqali chaqiriladi. Model va output token limiti `GEMINI_MODEL` hamda `GEMINI_MAX_OUTPUT_TOKENS` bilan boshqariladi.
- AI chiqishi faqat validatsiyalanadigan JSON contract bo‘ladi; erkin matnni to‘g‘ridan-to‘g‘ri rendererga uzatish mumkin emas.
- AI kontent yaratadi va semantic layout intent taklif qiladi. U mavjud bo‘lmagan template/layout ID’ni o‘ylab topa olmaydi.
- Layout tanlovi faqat katalogdan kelgan ruxsat etilgan ID’lar orqali bajariladi.
- Matn sig‘imi, region binding, shrift va overflow siyosati renderer/template metadata’sidan olinadi; AI ularni chetlab o‘ta olmaydi.
- Template’ning original dizayni, dekorlari, rasmlari va CSS’i AI tomonidan qayta yozilmaydi.
- O‘zbek lotin yozuvi asosiy til. Terminlar kerak bo‘lsa xalqaro nomi qavs ichida beriladi.
- Taqdimot hajmi 10–25 slayd.
- Birinchi release natijasi tahrirlash mumkin bo‘lgan PPTX. Bu bosqich PDF eksportini qo‘shmaydi.

## 3. AI kontent pipeline

```text
Mini App input
   |
   v
Request validation (topic, slide_count, optional author/group)
   |
   v
Presentation brief builder
   |
   v
AI provider adapter
   |
   v
Structured JSON response
   |
   v
Schema + academic quality validation
   |
   v
Content normalization (Uzbek Latin, references, deduplication)
   |
   v
Semantic layout intent mapping
   |
   v
Validated presentation plan
   |
   v
Stage 3 renderer/export
```

## 4. Presentation Content Contract v1

Yuqori darajadagi obyekt:

- `schema_version`: contract versiyasi.
- `language`: `uz-Latn`.
- `topic`: foydalanuvchi kiritgan mavzu.
- `slide_count`: 10–25.
- `title`: taqdimot sarlavhasi.
- `audience_level`: talaba auditoriyasi uchun daraja.
- `slides[]`: tartiblangan slaydlar.
- `sources[]`: AI foydalangan yoki tavsiya qilgan tekshiriladigan manbalar; mavjud bo‘lmagan bibliografik yozuvlarni uydirish taqiqlanadi.

Har bir slide:

- `slide_id`: deck ichida barqaror ID.
- `role`: cover, agenda, introduction, concept, process, comparison, statistic, case_study, conclusion, references yoki boshqa ruxsat etilgan semantik rol.
- `title`: qisqa sarlavha.
- `key_message`: bitta asosiy fikr.
- `body_blocks[]`: matn bloklari, ro‘yxat, quote yoki jadval ma’lumotlari.
- `visual_intent`: image, chart, table, timeline, diagram, comparison yoki none.
- `visual_data`: faqat tanlangan visual_intent uchun validatsiyalangan ma’lumot.
- `layout_intent`: katalogdagi semantic archetype.
- `speaker_notes`: taqdimotchi uchun qo‘shimcha izoh, slaydning ko‘rinadigan matnidan alohida.

AI chiqishida HTML, CSS, JavaScript yoki to‘g‘ridan-to‘g‘ri PPTX XML bo‘lmaydi.

## 5. Slaydlar tarkibi

- 10–25 slayd qoidasi `slide_structure.py` bilan yagona manbadan olinadi.
- Cover, agenda, introduction, conclusion, references va yakuniy slayd kabi fixed role’lar mavjud strukturaga mos keladi.
- Qolgan slaydlar mavzuga qarab mazmuniy rejalarga bo‘linadi.
- 10 slaydli mavjud formatning taqsimoti regressiyasiz saqlanadi.
- 11–25 oralig‘idagi har bir son uchun plan taqsimoti deterministik va testlangan bo‘lishi kerak.
- Takroriy mazmun, umumiy gaplar va mavzudan chetga chiqish quality gate’da aniqlanadi.

## 6. Template/layout katalogi bilan shartnoma

2-bosqich faqat katalog interfeysini belgilaydi; importerning o‘zi 3-bosqichda amalga oshiriladi.

Template metadata uchun minimal maydonlar:

- `template_id`, `version`, `status`, `source_hash`, `package_hash`;
- `name_uz`, `description_uz`, `category`, `aspect_ratio`;
- `layouts[]`: `layout_id`, `semantic_archetype`, `supported_roles[]`, `capacity`, `repeat_policy`;
- `regions[]`: `region_id`, `binding_type`, `max_chars`, `overflow_policy`;
- `assets[]` va `preview_refs[]`.

Faqat `PUBLISHED` va aktiv version’dagi template foydalanuvchi katalogiga chiqadi. Buyurtma `template_id + version + hash` snapshot’ini saqlaydi.

## 7. Quality gates

AI kontenti qabul qilinishidan oldin:

1. JSON schema valid bo‘lishi.
2. Slaydlar soni so‘ralgan songa aynan teng bo‘lishi.
3. Har bir slaydda bitta aniq asosiy fikr bo‘lishi.
4. Slayd sarlavhalari va mazmuni takrorlanmasligi.
5. O‘zbek lotin imlosi, apostrof va terminlar tekshirilishi.
6. Manbasiz statistik raqamlar olib tashlanishi yoki manbali ma'lumot bilan almashtirilishi.
7. References faqat tekshiriladigan manbalardan tuzilishi; AI manba nomi/URL’ni uydirmasligi.
8. Layout intent faqat mavjud katalog ID/archetype’lariga map qilinishi.
9. Matn sig‘imi region limitidan oshsa, matn mazmunini saqlagan holda qayta qisqartirish/reflow so‘ralishi; jimgina kesish taqiqlanadi.

## 8. Xatolar va retry

- Provider timeout/429/503: retry faqat cheklangan backoff bilan; cheksiz qayta urinish yo‘q.
- Noto‘g‘ri JSON: bir marta schema repair so‘rovi, keyin failed status va sabab.
- Yetarli bo‘lmagan kontent: quality feedback bilan qayta generatsiya.
- Takroriy order/retry: idempotency key orqali takroriy balans yechimi yoki ikki marta PPTX yuborilishi oldi olinadi.
- AI ishlamay qolsa, foydalanuvchiga tushunarli status va qayta urinish yo‘li beriladi; muvaffaqiyatsiz order muvaffaqiyatli deb belgilanmaydi.

## 9. Bosqich 2 ish paketlari

### 2A — Contract va schema
- [x] Provider-neutral Python contract validator (schema version, Uzbek Latin, 10–25 slide bounds, exact requested count, unique IDs/titles, fixed slide roles, body blocks and references).
- [x] Role, visual intent and layout archetype enums; visual payloads are validated by intent-specific shapes.
- [x] Contract archetype set is regression-tested against the production `universal_layout_engine.ARCHETYPES` set.
- [x] Deterministic boundary tests for 10, 12, 17, 20 and 25 slides.

### 2B — AI provider adapter
- [x] Provider-neutral `AIProvider` protocol va `GeminiProvider` implementatsiyasi `src/ai/provider.py` ga qo‘shildi.
- [x] Gemini model va output token limiti `GEMINI_MODEL` / `GEMINI_MAX_OUTPUT_TOKENS` orqali boshqariladi.
- [x] Google GenAI SDK chaqiruvi `main_bot.py` dan adapterga ko‘chirildi; JSON MIME output so‘raladi.
- [x] Adapter `generate_outline()` production generation pipeline’iga ulandi; mavjud bounded transient retry va 2D repair oqimi saqlandi.
- [x] Deterministic mock testlar: muvaffaqiyat, invalid config, bo‘sh javob va provider exception.

**CI dalili:** PR #59 — 170/170 test muvaffaqiyatli; PR squash merge `864472508116650edb99b2fb7a8aea3311ccd74b`. Real Gemini API chaqiruvi testlarda ishlatilmagan.

### 2C — Content generation
- [x] Uzbek-first prompt qoidalari va fixed role’lar (cover, agenda, introduction, conclusion, references, thanks).
- [x] Gemini outline natijasini `Presentation Content Contract v1` orqali eksportdan oldin validatsiya qilish.
- [x] Semantic role/archetype mapping va 10–25 slaydli parser regression testlari.
- [ ] Alohida slide plan generation va keyin slide-by-slide content generation.
- [ ] Haqiqiy references/source provenance; hozirgi references slaydi AI yozgan nomlardan iborat bo‘lishi mumkin, tashqi manba verifikatsiyasi hali yo‘q.
- [x] Schema/visual-data quality gate; noto‘g‘ri chart/table/timeline/diagram/comparison/image payload’ni rad etish.
- [x] Bir martalik bounded repair prompt; PR #58 squash merge `4d671871a8ca924559d882ebd05c2cf1052fda8d`, CI 163/163 test.

### 2D — Template compatibility mapping
- [x] Template catalog ichida explicit layout compatibility resolver (`resolve_layout_compatibility`).
- [x] Semantic archetype → built-in manifestdagi barqaror `template_id:archetype:v1` layout ID mapping.
- [x] Har layout uchun region ID, binding type, CSS selector va max-word metadata.
- [x] Region limitlari yig‘indisi va umumiy capacity consistency validation.
- [x] Renderer HTML'iga layout ID, region IDs, capacity va overflow flag uzatiladi; overflow log qilinadi.
- [ ] DB'dagi active manifest versiyasini order yaratilganda snapshot qilish va eksportga aynan shu snapshot'ni uzatish.
- [ ] `report` overflow siyosatini bounded content repair yoki xavfsiz rejection bilan yakunlash.

**CI dalili:** PR #61 — 177/177 test muvaffaqiyatli. Built-in package version 1.1.0.

### 2E — Test fixtures va regression
- [x] 10 va 25 slaydli Gemini contract integration fixture; umumiy contract testlarida 10/12/17/20/25 chegaralari.
- [ ] Uzbek Latin glyph/apostrophe va termin fixture’larini kengaytirish.
- [x] Noto‘g‘ri chart/table/visual type va fixed role regression fixture’lari.
- [ ] Hallucinated source va real overflow repair/rejection fixture.
- [x] Provider exception propagation fixture; transient retry mapping hali `generate_outline()` darajasida, real 429/503 bilan live API test qilinmagan.
- [x] Template word-capacity overflow marker fixture; hozircha faqat report qilinadi, kontent avtomatik qisqartirilmaydi.

## 10. Qabul mezonlari

- [ ] Har bir qo‘llab-quvvatlanadigan slayd soni uchun aynan shu miqdorda slide object hosil bo‘ladi.
- [ ] Barcha AI natijalari schema validation’dan o‘tadi.
- [ ] AI mavjud bo‘lmagan layout ID’ni ishlata olmaydi.
- [ ] O‘zbekcha matn tabiiy, izchil va takrorlanishdan holi.
- [ ] Manbasiz statistika yoki uydirma bibliografiya qabul qilinmaydi.
- [ ] Matn sig‘imi oshishi aniqlanadi va yashirilmaydi.
- [ ] Provider xatosi order/balans holatini buzmaydi.
- [ ] Testlar tashqi AI API chaqirmasdan deterministic fixture’lar bilan bajariladi.

## 11. 1-bosqich va production bilan bog‘liqlik

1-bosqich Mini App-only runtime kodi GitHub `main`ga birlashtirilgan. HTML/CSS katalogi ham 3-bosqich sifatida `main`ga birlashtirildi. Biroq Alwaysdata deploy SSH login bosqichida `This account is currently not available` javobi bilan to‘xtamoqda; shu sabab production source SHA va real Telegram oqimi hali tasdiqlanmagan. Ushbu SSH blokatori AI contract ishlab chiqishiga to‘sqinlik qilmaydi, lekin hech qanday kod production’da ishga tushdi deb hisoblanmaydi.

2A contract validator `main`ga birlashtirilgan va 2C orqali amaldagi `main_bot.generate_outline()` parseriga ulangan. 2B Gemini adapteri production generation oqimida ishlatiladi. 2D bounded repair va built-in template layout ID/region mapping ham `main`ga birlashtirilgan. Hozirgi layout resolver code-defined built-in manifestdan foydalanadi; order-level DB manifest version/hash snapshot hali bajarilmagan. Capacity overflow log/HTML metadata sifatida report qilinadi, lekin avtomatik repair/reject qilinmaydi. Source provenance va production deploy hali ochiq.


### 2F — Native editable PPTX output

- [x] Full-slide screenshot PPTX export olib tashlandi.
- [x] Native PowerPoint text box, shape, table, comparison card, sequence diagram va chart bar renderer.
- [x] Telegram delivery faqat bitta tahrirlash mumkin bo'lgan PPTX yuboradi; PDF yaratilmaydi.
- [x] PPTX integrity, exact slide count, text extraction, native table va zero picture-shape regression test.
- [x] Har bir text box va table cell uchun PowerPoint native TEXT_TO_FIT_SHAPE auto-fit.
- [x] Playwright/pypdf dependencies, CI Chromium install va deploy Chromium download/cache bosqichlari olib tashlandi.

**CI dalili:** PR #64 va #65 — 179/179 test muvaffaqiyatli.

**Chegaralar:** image intent hozir vector placeholder bilan ifodalanadi; chart native PowerPoint shape bars, native chart object emas. HTML/CSS gradientlar native solid-color palette bilan yaqinlashtiriladi. PowerPoint desktop/LibreOffice visual QA va overflow font fitting hali bajarilmagan.

**Output contract:** faqat editable 16:9 PPTX. PDF yaratish yoki yuborish yo'q.
