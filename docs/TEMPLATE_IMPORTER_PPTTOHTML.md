# Tez Slayd — PPTtoHTML Template Importer texnik qo‘shimchasi

> **Holat:** yakuniy texnik topshiriqqa qo‘shimcha  
> **Tegishli asosiy bosqich:** 3-bosqich — HTML/CSS Template Catalog  
> **Bajarilish tartibi:** 3-bosqich ichida, template catalog va admin publish oqimidan oldin  
> **Manba standarti:** https://ppttohtml.app/  
> **Tekshirilgan namuna:** `vintage-old-books-powerpoint-template (1).html` (GitHub `main` branch)

---

## 1. Maqsad va qat’iy arxitektura qarori

Tez Slayd’da HTML/CSS template’larni turli saytlardan yig‘ib, har birining turlicha DOM, CSS va JavaScript arxitekturasini to‘g‘ridan-to‘g‘ri qo‘llash mumkin emas. Bu yondashuv renderer, preview, layout planner va eksport jarayonini murakkablashtiradi.

**Barcha tashqi PPTX/POTX dizayn manbalari yagona konvertatsiya yo‘li — ppttohtml.app — orqali HTML ko‘rinishiga keltiriladi.** Keyin Tez Slayd’ning o‘z Template Importer moduli ushbu HTML’ni tahlil qiladi, tekshiradi va yagona ichki template package formatiga normalizatsiya qiladi.

Muhim farq:

- `ppttohtml.app` — konvertatsiya manbasi; u Tez Slayd’ning ichki template katalogi yoki runtime renderer’i emas.
- `Template Importer` — HTML’ni xavfsiz tahlil qiluvchi, kerakli elementlarni ajratuvchi va ichki standartga moslashtiruvchi modul.
- `Template Package` — Tez Slayd’da saqlanadigan, versiyalanadigan va manifest bilan boshqariladigan natija.
- `HTML/CSS Renderer` — barcha import qilingan template’larni yagona render pipeline orqali chiqaradi.

Barcha template’lar bir xil ichki shartnoma va renderer bilan ishlaydi, ammo ularning ranglari, shriftlari, fonlari, dekorlari, kompozitsiyalari va vizual uslubi original dizayniga mos ravishda alohida saqlanadi.

**“Bitta standart” degani barcha template’larning tashqi ko‘rinishi yoki ichki HTML DOM’i aynan bir xil bo‘lishi degani emas.** Importer qo‘llab-quvvatlanadigan turli markup variantlarini yagona ichki schema’ga moslashtiradi. Qo‘llab-quvvatlanmaydigan yoki xavfli tuzilma avtomatik ravishda publish qilinmaydi.

## 2. GitHub’dagi namuna bo‘yicha kuzatuvlar

Tekshirilgan fayl:

`vintage-old-books-powerpoint-template (1).html`

Aniqlangan xususiyatlar:

- Fayl `ppttohtml.app` generatori metama’lumotiga ega.
- Taxminan 3.65 MB HTML.
- 37 ta slayd: `slide-1` dan `slide-37` gacha.
- Sahna o‘lchami 960×540, ya’ni 16:9.
- Asosiy tashqi elementlar orasida `.pp-stage` va `.pp-slide` mavjud.
- Slaydlar ichida joylashtirilgan HTML elementlari va CSS stillari bor.
- Rasm ma’lumotlarining bir qismi base64 ko‘rinishida HTML ichiga kiritilgan.
- Player kodi, notes va animation/step ma’lumotlari ham uchraydi.

Bu namuna importer uchun boshlang‘ich adapter yaratishga yetarli. Lekin boshqa PPTX’lardan olingan barcha HTML fayllar aynan shu ichki markup’ni beradi deb taxmin qilinmasin. Har bir yuklangan fayl real parser va validator’dan o‘tishi shart.

## 3. Admin yuklash oqimi

Admin Mini App’dagi Template boshqaruvi quyidagi oqimni ta’minlasin:

1. Admin PPTX/POTX manba faylini yoki `ppttohtml.app` orqali olingan HTML faylni yuklaydi.
2. Agar PPTX/POTX berilgan bo‘lsa, interfeys admin’ga uni ppttohtml.app orqali HTML’ga aylantirish kerakligini tushuntiradi. Birinchi versiyada tashqi saytga avtomatik upload qilish shart emas.
3. HTML fayl importer’ga yuboriladi.
4. Fayl hajmi, MIME/type, encoding va HTML tuzilishi tekshiriladi.
5. Importer slaydlar soni, o‘lcham, slayd elementlari, shriftlar, ranglar, rasmlar va asset’larni tahlil qiladi.
6. Import preview va import report yaratiladi.
7. Admin preview’da slaydlarni ko‘radi, nom va kategoriya beradi, litsenziya/manba ma’lumotlarini tasdiqlaydi.
8. Admin publish qilgandagina template katalogda active holatga o‘tadi.

Upload jarayoni progress, cancel va aniq xato xabarlariga ega bo‘lsin. Bir xil fayl hash’i bilan qayta yuklash duplicate sifatida aniqlansin; mavjud package ustidan tasodifiy yozib yuborilmasin.

## 4. Importer pipeline

Importer quyidagi ketma-ketlikda ishlasin:

```text
Admin Upload
    |
    v
File Gate (size, type, encoding, hash)
    |
    v
HTML Parser (no script execution)
    |
    v
PptToHtml Adapter
    |
    v
Slide Discovery + Geometry Extraction
    |
    v
DOM / CSS / Asset Analysis
    |
    v
Internal Template Schema Mapping
    |
    v
Sanitization + Security Validation
    |
    v
Preview Render + Visual QA
    |
    v
Manifest + Package Build
    |
    v
Admin Approval
    |
    v
Template Catalog Publish
```

### 4.1. File Gate

- Ruxsat etilgan formatlar: HTML (birinchi release uchun); PPTX/POTX faqat keyinchalik alohida konvertatsiya oqimi sifatida.
- HTML fayl uchun configurable maksimal hajm; boshlang‘ich limit 20 MB, zarur bo‘lsa admin sozlamasi bilan o‘zgartiriladi.
- Fayl nomi sanitizatsiya qilinadi.
- UTF-8 va zarur encoding’lar xavfsiz aniqlanadi.
- SHA-256 hash hisoblanadi.
- Arxiv yoki HTML ichidagi path traversal urinishlari rad etiladi.
- Import vaqtida original fayl read-only tarzda saqlanadi.

### 4.2. HTML parser va adapter

- HTML oddiy parser bilan parse qilinadi; yuklangan JavaScript hech qachon import vaqtida bajarilmaydi.
- `ppttohtml.app` generator metadata’si aniqlanadi.
- Birinchi adapter `.pp-stage`, `.pp-slide` va 960×540 sahna modelini taniydi.
- Slayd identifikatorlari DOM tartibiga muvofiq olinadi; takroriy yoki bo‘sh ID’lar normalizatsiya qilinadi.
- Slaydning ichki elementlari text, image, shape, line, table/chart-like element va dekorativ element sifatida tasniflanadi.
- CSS computed style’lari faqat sandbox render muhitida o‘qiladi; import serverining global browser context’i bilan aralashtirilmaydi.
- Notes va animation metadata’lari topilsa, ular alohida metadata sifatida saqlanadi. Birinchi release’da animatsiya ijro etilishi shart emas; final slayd statik va barqaror bo‘lishi kerak.

### 4.3. Ichki schema’ga normalizatsiya

Har bir import qilingan template quyidagi ichki shartnomaga moslashtirilsin:

- `template_id`, `version`, `source_format`, `source_converter`, `source_hash`.
- `canvas.width`, `canvas.height`, `aspect_ratio`.
- `theme.tokens`: rang, shrift, fon, border, spacing va dekor.
- `layouts[]`: layout ID, semantic archetype, preview, content regions, capacity va repeat policy.
- `elements[]`: type, bounds, style, z-index, text/image binding va editable region.
- `assets[]`: asset ID, MIME, hash, dimensions, source/origin va license metadata.
- `compatibility[]`: qo‘llab-quvvatlanadigan content intent’lar.
- `import_report`: topilgan, moslashtirilgan, tashlab ketilgan va ogohlantirilgan elementlar.
- `quality_report`: preview/render va accessibility tekshiruvlari.

Original template’ning ko‘rinishini saqlash uchun import qilingan slaydlarning CSS va asset’lari package ichida izolyatsiya qilinadi. Global bot CSS’i yoki boshqa template stillari bilan to‘qnashuv bo‘lmasin.

### 4.4. Layout’larni ajratish va semantik belgilash

Importer har bir original slaydni alohida layout nomzodi sifatida ko‘rib chiqadi. Lekin 37 ta slaydning barchasini avtomatik ravishda 37 xil universal layout deb e’lon qilmasin.

- Vizual jihatdan o‘xshash slaydlar guruhlanishi mumkin.
- Har bir layout uchun title/body/image/table/chart kabi content region’lar aniqlanadi.
- Region aniqligi yetarli bo‘lmasa, admin qo‘lda belgilashi yoki layout “fixed/background-only” sifatida qoldirilishi mumkin.
- Semantic archetype AI yordamida taklif qilinishi mumkin, lekin faqat schema validation’dan keyin saqlanadi.
- AI mavjud bo‘lmagan element yoki region’ni bor deb uydirmasligi kerak.
- Cover, agenda, comparison, timeline, process, statistic, chart, table, quote, conclusion va references kabi intent’lar bilan moslik confidence score bilan saqlansin.

### 4.5. Matn va element binding

Template qayta ishlatilganda faqat original slayddagi matnni o‘zgartirish bilan cheklanib qolmasligi kerak.

- Importer o‘zgartirilishi mumkin bo‘lgan text region’larni aniqlaydi.
- Region’lar `{{TITLE}}`, `{{BODY}}`, `{{IMAGE}}` kabi xavfsiz internal binding ID’lariga bog‘lanadi; bu placeholder’lar original HTML’ga bevosita ishonib qabul qilinmaydi.
- Har bir region uchun maksimal matn sig‘imi, font-size chegarasi va overflow policy belgilanadi.
- Dekorativ matn, logotip va fon elementlari default holatda locked bo‘lishi mumkin.
- AI faqat ruxsat berilgan binding’larni to‘ldiradi.
- Matn sig‘masa, shrink/reflow yoki mos boshqa layout tanlanadi; matnni jimgina kesib tashlash taqiqlanadi.

### 4.6. Asset va font boshqaruvi

- Base64 rasmlar ajratilib, alohida fayllarga yoziladi.
- MIME, fayl signature, dimensions, decode va SHA-256 tekshiriladi.
- Juda katta, buzilgan, bo‘sh yoki takroriy asset’lar aniqlanadi.
- Tashqi URL’lardan keladigan asset’lar default holatda avtomatik yuklab olinmaydi; SSRF va tracking xavfini oldini olish kerak.
- External fonts ro‘yxatga olinadi; font license va mavjudligi tekshiriladi.
- Font serverda mavjud bo‘lmasa, fallback font tanlanadi va admin report’da ko‘rsatiladi.
- Asset path’lar package root’dan tashqariga chiqmasligi shart.
- Har bir asset original template va license metadata’si bilan bog‘lanadi.

## 5. Xavfsizlik talablari

Yuklangan HTML ishonchsiz input hisoblanadi.

- Import vaqtida script, iframe, object, embed, event-handler attribute’lar va xavfli URL scheme’lar bajarilmasin.
- `javascript:`, noma’lum `data:`, tashqi tracking va remote script’lar bloklansin.
- HTML preview alohida sandbox/container/browser context’da ishlasin.
- Renderer’da network access default holatda o‘chirilgan bo‘lsin; faqat package ichidagi asset’lar ochilsin.
- Chromium process timeout, memory va CPU limit bilan ishlasin.
- Har bir template boshqa template’dan CSS/JS state yoki global variable meros qilib olmasin.
- Import xatosi worker yoki butun web ilovani yiqitmasin.
- Admin permission server-side tekshirilsin; upload endpoint Telegram initData/session’ni tekshirsin.
- Original upload va normalized package audit log’da qayd etilsin.

## 6. Preview va sifat nazorati

Publish’dan oldin importer quyidagilarni tekshiradi:

- Slaydlar soni kamida bitta va maksimal import limitidan oshmagan.
- Barcha slaydlar bir xil yoki qo‘llab-quvvatlanadigan canvas o‘lchamida.
- 16:9 bo‘lmagan manba bo‘lsa, crop/letterbox policy aniq belgilanadi; jim turib deformatsiya qilinmaydi.
- Matn, rasm va shape’lar canvas chegarasidan chiqib ketmagan.
- Missing asset/font aniqlangan.
- HTML/CSS parse xatosi yo‘q.
- Preview render vaqtida script yoki tashqi network dependency talab qilinmaydi.
- Bo‘sh slayd, takroriy slayd va ko‘rinmay qolgan elementlar haqida report beriladi.
- Kamida cover, content, image-heavy va boshqa aniqlangan layout turlaridan preview yaratiladi.
- Preview va final export aynan bir xil renderer versiyasidan foydalanadi.

Importer har bir elementni 100% tahrirlanadigan qilib olishni kafolatlamaydi. Agar manba slayd murakkab kompozitsiya yoki raster fon bo‘lsa, u background/static layer sifatida saqlanishi mumkin. Bunday holat import report’da ochiq ko‘rsatiladi.

## 7. Package katalogi va versiyalash

Tavsiya etilgan ichki package:

```text
templates/
  imported/
    vintage-old-books/
      manifest.json
      source/
        original.html
      theme/
        theme.css
        scoped.css
      layouts/
        layout-001.html
        layout-002.html
      assets/
        images/
        fonts/
      preview/
        contact-sheet.webp
        slide-001.webp
      reports/
        import-report.json
        quality-report.json
```

- Original HTML o‘zgarmas source sifatida saqlanadi.
- Normalized output alohida saqlanadi.
- Har bir qayta import yangi version yaratadi; oldingi version order’larda ishlatilgan bo‘lsa o‘chirilmaydi.
- Template ID barqaror, version semver yoki monoton raqam bo‘lsin.
- Har bir order ishlatilgan template ID va version/hash’ni snapshot sifatida saqlaydi.
- Unpublish yangi order’larda template tanlanishini to‘xtatadi, lekin eski order arxiviga ta’sir qilmaydi.

## 8. Template Importer’ning asosiy modullari

Mavjud loyiha tuzilishiga moslashtirib quyidagi modullar yaratiladi:

- `templates/importer/file_gate.py` — fayl va hash tekshiruvi.
- `templates/importer/html_parser.py` — HTML parse va xavfsiz DOM tahlili.
- `templates/importer/adapters/ppttohtml.py` — ppttohtml.app markup adapter’i.
- `templates/importer/slide_extractor.py` — slayd va elementlarni ajratish.
- `templates/importer/style_extractor.py` — CSS va theme token’larni ajratish.
- `templates/importer/asset_extractor.py` — rasm/font ajratish va tekshirish.
- `templates/importer/normalizer.py` — ichki schema’ga moslashtirish.
- `templates/importer/sanitizer.py` — xavfsiz HTML/CSS policy.
- `templates/importer/preview.py` — preview va contact sheet.
- `templates/importer/validator.py` — manifest va quality gate.
- `templates/importer/publisher.py` — version yaratish va katalogga publish.

Bu nomlar tavsiya etilgan modul chegaralari; mavjud repository arxitekturasi tekshirilgach, mos joyga joylashtiriladi. Bir xil vazifali ikkinchi importer yoki parallel renderer yaratilmasin.

## 9. 3-bosqich ichidagi bajarish tartibi

### 3A — Importer kontrakti va test fixture

- [ ] Ichki template schema va manifest JSON Schema belgilanadi.
- [ ] GitHub’dagi 37 slaydli ppttohtml.app namunasi test fixture sifatida olinadi.
- [ ] Kichik, katta, base64 asset’li, notes’li va noto‘g‘ri HTML test fixture’lari tayyorlanadi.
- [ ] Importer input/output contract testlari yoziladi.

**Qabul mezoni:** importer qanday input qabul qilishi va qanday normalized package chiqarishi aniq va test bilan tasdiqlangan.

### 3B — ppttohtml.app adapter

- [ ] `.pp-stage` va `.pp-slide` aniqlanadi.
- [ ] 960×540 canvas va 16:9 ratio olinadi.
- [ ] Slayd tartibi va ID’lari ajratiladi.
- [ ] Base64 image extraction ishlaydi.
- [ ] CSS va element bounds’lari olinadi.
- [ ] Script’lar bajarilmasdan notes/metadata imkon qadar ajratiladi.

**Qabul mezoni:** namunadagi 37 slayd to‘g‘ri aniqlanadi, slayd tartibi saqlanadi va asset’lar validatsiyadan o‘tadi.

### 3C — Normalizer va security

- [ ] Universal internal schema’ga mapping ishlaydi.
- [ ] CSS scoping va asset path normalization ishlaydi.
- [ ] Xavfli tag, attribute va URL’lar bloklanadi.
- [ ] Unsupported markup import report’da qayd etiladi.
- [ ] Import worker timeout/memory limit bilan ishlaydi.

**Qabul mezoni:** bir xil input hash bir xil normalized package beradi; zararli HTML bajarilmaydi; unsupported elementlar yashirilmaydi.

### 3D — Preview, admin review va publish

- [ ] Admin import progress va cancel’ni ko‘radi.
- [ ] Preview contact sheet va individual slide preview ko‘rsatiladi.
- [ ] Admin template nomi, kategoriya, license/source va publish status’ni belgilaydi.
- [ ] Import report va quality warnings ko‘rinadi.
- [ ] Faqat admin tasdiqlagan valid package catalog’ga chiqadi.
- [ ] Versioning va rollback ishlaydi.

**Qabul mezoni:** admin Mini App’dan template import qilib, tekshirib, publish/unpublish qila oladi; noto‘g‘ri package production catalog’ga kira olmaydi.

### 3E — Layout Planner va Renderer integratsiyasi

- [ ] Planner faqat published normalized package’larni ko‘radi.
- [ ] Har bir layout intent/capacity/repeat policy bilan catalog’ga qo‘shiladi.
- [ ] AI faqat internal layout ID’larni tanlaydi.
- [ ] Renderer template CSS’ini izolyatsiyada qo‘llaydi.
- [ ] Preview, PPTX va PDF bir xil renderer’dan foydalanadi.
- [ ] Import qilingan template bilan 10, 17 va 25 slaydli deck sinovdan o‘tadi.

**Qabul mezoni:** kamida bitta import qilingan template to‘liq order pipeline’da ishlaydi; preview/PPTX/PDF ko‘rinishi mos va boshqa template’lar CSS’i bilan to‘qnashmaydi.

## 10. Xatolik va fallback siyosati

- Import parse xatosi: package publish qilinmaydi, admin’ga aniq xato beriladi.
- Ayrim elementlar unsupported: import davom etishi mumkin, lekin warning va preview’da ko‘rsatiladi.
- Asset buzilgan: faqat o‘sha asset fallback qilinadi; original fayl saqlanadi.
- Font topilmagan: fallback font qo‘llanadi va warning beriladi.
- Slayd canvas mos emas: admin tasdiqlamaguncha publish qilinmaydi.
- Template’ning barcha layoutlari yaroqsiz: catalog’ga qo‘shilmaydi.
- Renderer xatosi: buyurtma failed holatiga o‘tadi, retry/refund siyosati asosiy texnik topshiriq bo‘yicha ishlaydi.
- Importer xatosi mavjud published template’larning ishlashiga ta’sir qilmasligi shart.

## 11. Release checklist’ga qo‘shiladigan bandlar

- [ ] Barcha import template’lar ppttohtml.app conversion standard’dan o‘tgan.
- [ ] Tez Slayd Template Importer normalized schema’ga moslashtiradi.
- [ ] Import vaqtida yuklangan JavaScript bajarilmaydi.
- [ ] HTML/CSS sanitization va asset isolation testlari o‘tgan.
- [ ] Original HTML, normalized package, hash va version saqlanadi.
- [ ] Admin preview/report orqali publish’dan oldin tekshira oladi.
- [ ] Layout planner faqat valid published template’larni ishlatadi.
- [ ] Import qilingan template preview, PPTX va PDF’da bir xil chiqadi.
- [ ] Unsupported elementlar va conversion limitations admin’ga ko‘rsatiladi.
- [ ] Eski order’lar ishlatgan template version’lari o‘chirilmaydi.

## 12. Yakuniy qaror

Tez Slayd’da template’lar uchun yagona yo‘l:

**PPTX/POTX → ppttohtml.app → HTML → Tez Slayd Template Importer → normalized Template Package → Layout Catalog → yagona HTML/CSS Renderer → PPTX + PDF.**

Admin Mini App yangi template’larni shu oqim orqali qo‘shadi. Tizim original dizaynning vizual tilini saqlaydi, lekin texnik boshqaruvni yagona schema, yagona katalog va yagona renderer orqali bajaradi.

Bu qo‘shimcha asosiy texnik topshiriqdagi **3-bosqich — HTML/CSS Template Catalog** tarkibida bajariladi. Importer va uning xavfsizlik/preview testlari tugamasdan admin template publish funksiyasi production’da yoqilmasin.


## 13. O‘zbek tilidagi namunaviy taqdimot (majburiy talab)

Tez Slayd’ning asosiy auditoriyasi o‘zbek tilida ta’lim oladigan talabalar bo‘lgani uchun katalogdagi birinchi namuna faqat inglizcha matn bilan qoldirilmasin. Template’ning vizual dizayni saqlangan holda, foydalanuvchiga ko‘rinadigan demo matnlar tabiiy, imloviy jihatdan to‘g‘ri o‘zbek tilida bo‘lsin.

### 13.1. Birinchi demo mavzusi

**Mavzu: “Sun’iy intellekt va uning ta’limdagi qo‘llanilishi”.**

Bu mavzu tanlanishining sababi — u talabalarga tanish, zamonaviy va turli slayd kompozitsiyalarini namoyish qilishga qulay. Demo quyidagi mazmuniy turlarni ko‘rsatsin:

- titul va taqdimot rejasi;
- mavzuga kirish va asosiy tushunchalar;
- sun’iy intellektning ishlash tamoyillari;
- ta’limdagi amaliy qo‘llanishlar;
- afzalliklar va xavf/xatarlarni taqqoslash;
- jarayon yoki vaqt jadvali;
- statistik ma’lumot/diagramma (faqat manbasi aniq bo‘lsa);
- amaliy misol;
- xulosa va foydalanilgan adabiyotlar.

### 13.2. Til va matn sifati

- Demo slaydlarning asosiy tili — o‘zbek lotin yozuvi.
- Atamalar birinchi qo‘llanganda sodda o‘zbekcha izoh bilan berilsin; zarur bo‘lsa xalqaro atama qavs ichida saqlansin.
- Matnlar talaba taqdimotida og‘zaki tushuntirishga qulay, tabiiy va akademik uslubda yozilsin.
- Inglizcha lorem ipsum, tasodifiy placeholder yoki mazmunsiz matn qolmasin.
- Shaxs, universitet, guruh va muallif ma’lumotlari soxta haqiqiy ma’lumot sifatida ko‘rsatilmasin; kerak bo‘lsa “Talaba F.I.Sh.” va “Guruh” kabi aniq to‘ldiriladigan maydonlar ishlatilsin.
- Imlo va tinish belgilari tekshirilsin; o‘zbekcha apostrof belgilarining yagona yozilishi saqlansin.
- Matn hajmi original layout sig‘imiga moslashtirilsin. Dizaynni saqlash uchun matnni ko‘r-ko‘rona kichraytirish yoki kesish mumkin emas.
- Ilmiy da’vo, raqam va statistik ma’lumotlar manbasiz kiritilmasin. Demo uchun tekshirilmagan raqamlar o‘rniga sifatli izoh yoki manbali ma’lumot ishlatilsin.

### 13.3. Inglizcha manbadan o‘zbekcha demo yaratish tartibi

- Original inglizcha HTML fayl `source/original.html` sifatida o‘zgarmas saqlansin.
- Uning ustidan bevosita yozib yuborilmasin.
- Importer layout, text region va locked dekorativ elementlarni ajratgandan keyin, o‘zbekcha demo matnlar faqat ruxsat etilgan text binding’larga joylashtirilsin.
- O‘zbekcha matn bilan yangi localized variant/package yaratiladi; original source bilan alohida version/hash bog‘lanadi.
- Preview’da o‘zbekcha apostrof, o‘/g‘ harflari, shrift glyph’lari, satrga bo‘linish va matn sig‘imi alohida tekshirilsin.
- Admin original va o‘zbekcha preview’ni yonma-yon ko‘ra olsin.
- Birinchi release’da o‘zbekcha lotin majburiy; keyinchalik o‘zbek kirill va boshqa tillar alohida localization sifatida qo‘shilishi mumkin.

**Qabul mezoni:** birinchi demo template’da foydalanuvchiga ko‘rinadigan barcha asosiy matnlar o‘zbek lotin yozuvida, mazmunli va imloviy tekshirilgan bo‘lishi; original dizayn buzilmasligi; source HTML esa o‘zgarmas saqlanishi shart.


## 14. Publish qilingan shablonning foydalanuvchilar katalogiga avtomatik qo‘shilishi

**Asosiy talab:** admin yuklagan va muvaffaqiyatli tekshiruvdan o‘tgan shablon publish qilingach, foydalanuvchilarning Mini App/Bot ichidagi **“Shablonlar”** oynasida avtomatik ko‘rinishi kerak. Admin uni ikkinchi marta qo‘lda katalogga kiritmasin.

### 14.1. Yagona publish oqimi

```text
Admin uploads template
        |
        v
Importer validates + normalizes
        |
        v
Preview + Uzbek title/description/category
        |
        v
Admin reviews and presses Publish
        |
        v
Template status = PUBLISHED
        |
        v
Public Template Catalog is updated
        |
        v
Users see it in “Shablonlar”
        |
        v
User selects template -> order stores template_id + version
```

### 14.2. Statuslar va ko‘rinish qoidasi

Template quyidagi statuslardan o‘tsin:

- `UPLOADING` — fayl yuklanmoqda; foydalanuvchilarga ko‘rinmaydi.
- `PROCESSING` — import, tahlil va preview tayyorlanmoqda; ko‘rinmaydi.
- `REVIEW_REQUIRED` — admin ko‘rib chiqishi kerak; ko‘rinmaydi.
- `PUBLISHED` — validatsiya va admin tasdig‘idan o‘tgan; foydalanuvchilarga ko‘rinadi.
- `REJECTED` — rad etilgan; ko‘rinmaydi, sabab admin jurnalida saqlanadi.
- `UNPUBLISHED` — katalogdan yashirilgan; avvalgi buyurtmalar tarixiga ta’sir qilmaydi.
- `ARCHIVED` — yangi buyurtmalar uchun ishlatilmaydi, lekin eski buyurtmalar versiyasi saqlanadi.

Faqat `PUBLISHED` statusidagi va aktiv version’ga ega template public catalog API’dan qaytarilsin. Faqat upload tugagani yoki parser xatosiz ishlagani template’ni avtomatik ommaga chiqarish uchun yetarli emas: birinchi importda admin preview’ni ko‘rib Publish tasdig‘ini beradi. Shundan keyin katalogga qo‘shilish avtomatik bajariladi.

### 14.3. Foydalanuvchi oynasidagi ma’lumotlar

Har bir katalog kartasida quyidagilar ko‘rsatilsin:

- o‘zbekcha nom va qisqa tavsif;
- template preview/cover rasmi;
- kategoriya yoki uslub belgisi;
- slayd formati (masalan, 16:9);
- mavjud layout/slayd turlari haqida qisqa ma’lumot;
- bepul yoki pullikligi va narxi (agar tarif tizimida belgilangan bo‘lsa);
- “Tanlash” amali.

Foydalanuvchi preview’ni ochib, tanlashdan oldin bir nechta slayd ko‘rinishini ko‘ra olsin. Katalog mobil ekranda tez ochilsin; preview rasmlari optimallashtirilsin va lazy-load qilinsin.

### 14.4. API, ma’lumotlar bazasi va kesh

- Admin publish amali bitta transaction ichida template statusi va active version’ni yangilaydi.
- Publish muvaffaqiyatli tugagach katalog cache’i invalidation qilinadi yoki versiyali cache key yangilanadi.
- Public API faqat `PUBLISHED` template’larni qaytarsin; admin-only source HTML, import report va ichki fayl yo‘llari public response’da berilmasin.
- Katalog kartasi uchun alohida safe DTO ishlatilsin: `id`, `version`, `name_uz`, `description_uz`, `category`, `preview_url`, `aspect_ratio`, `price`, `is_available`.
- User template tanlaganda server template statusi va versiyasini qayta tekshiradi; client yuborgan narx yoki admin statusiga ishonilmaydi.
- Buyurtma yaratilganda `template_id`, `template_version` va `template_hash` snapshot sifatida saqlanadi. Keyinchalik template yangilansa ham avvalgi buyurtma aynan tanlangan versiya bilan render qilinadi.
- Unpublish yoki archive qilingan template yangi buyurtmalar ro‘yxatidan darhol yo‘qoladi, ammo mavjud order’larning render/retry jarayoniga zarar yetkazmaydi.
- Katalog API pagination, category filter va deterministic sorting’ni qo‘llasin.

### 14.5. Avtomatik publish’dan oldingi qat’iy tekshiruvlar

Publish tugmasi faqat quyidagi shartlar bajarilganda yoqilsin:

- normalized package va manifest schema valid;
- kamida bitta yaroqli layout mavjud;
- preview/contact sheet muvaffaqiyatli yaratilgan;
- kerakli asset va font xatolari hal qilingan yoki admin tasdiqlagan warning sifatida qayd etilgan;
- xavfsizlik tekshiruvlari o‘tgan;
- o‘zbekcha nom va tavsif kiritilgan;
- litsenziya/manba maydoni to‘ldirilgan;
- template boshqa package bilan ID yoki version bo‘yicha to‘qnashmaydi.

Agar shartlardan biri bajarilmasa, Publish bloklanadi va admin’ga tuzatish kerak bo‘lgan bandlar ko‘rsatiladi.

### 14.6. Qabul va QA mezonlari

- [ ] Admin yangi HTML template yuklay oladi.
- [ ] Import tugagach preview, o‘zbekcha nom/tavsif va report ko‘rinadi.
- [ ] Admin Publish qilgach template public “Shablonlar” oynasida avtomatik paydo bo‘ladi.
- [ ] Admin qo‘shimcha qo‘lda katalog yozuvi yaratmaydi.
- [ ] Draft, processing, rejected va unpublished template oddiy foydalanuvchiga ko‘rinmaydi.
- [ ] Foydalanuvchi template preview’ni ochib tanlay oladi.
- [ ] Tanlangan template ID/version buyurtmaga bog‘lanadi.
- [ ] Template keyin yangilansa yoki unpublish qilinsa, eski order snapshot’i buzilmaydi.
- [ ] Cache yangilanishidan keyin yangi template katalogda kechikishsiz ko‘rinadi.
- [ ] Public API source HTML, admin ma’lumotlari yoki maxfiy asset yo‘llarini oshkor qilmaydi.

**Yakuniy qoida:** “Admin yukladi → importer tekshirdi → admin bir marta Publish qildi → shablon foydalanuvchilar katalogida avtomatik paydo bo‘ldi.” Bu talab 3-bosqichdagi Template Importer, Admin Template Management va Public Template Catalog uchun majburiy qabul mezoni hisoblanadi.
