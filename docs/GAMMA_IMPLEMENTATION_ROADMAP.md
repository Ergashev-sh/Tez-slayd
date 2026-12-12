# Gamma implementation roadmap — `main` arxitekturasiga mos reja

**Asos:** `main` SHA `59b476362c43e67d1fddf991beb39cbbd48e84d2` bo‘yicha 0-bosqich source auditi.<br>
**Holati:** 1-bosqich PR #85 va 2-bosqich PR #86 alohida branchlarda bajarilgan; ikkalasi ham merge qilinmagan. 2-bosqich CI tekshiruvi muvaffaqiyatli yakunlangan (247 test va 123 subtest o'tgan).<br>
**Chegara:** foydalanuvchi tasdiqlamaguncha kod yoki production o‘zgartirilmaydi; Mini App-only generation, SQLite wallet/order/queue/FSM, manual UZS va 16:9 editable PPTX-only qarorlari saqlanadi.

## Arxitektura tamoyillari

1. `src/templates/catalog.py` va `src/templates/builtin.py` mavjud template/layout/theme identity’ning yagona manbasi bo‘lsin; ikkinchi katalog yoki theme registry yaratilmasin.
2. AI normalized content DTO ishlab chiqarsin; HTML/PPTX geometriyasini deterministic renderer tanlasin.
3. `src/ai/content_contract.py`, `universal_layout_engine.py`, `src/export/pptx_native.py` va mavjud SQLite order/queue flow kengaytirilsin; yangi subsystem faqat qabul qilingan talab isbotlasa qo‘shilsin.
4. Preview/editor va PPTX export bir xil normalized content, theme va layout version’dan foydalansin.
5. Eski template ID/order compatibility saqlansin; destructive DB migration qilinmasin.
6. Image fetch, PostgreSQL, PDF, production Chromium, cron va user project persistence faqat zarurat, xatar va mahsulot qarori tasdiqlangach ko‘rib chiqilsin.
7. Har bir PR kichik, bitta maqsadli va testli bo‘lsin; dependency faqat tanlangan yechim talab qilganda qo‘shilsin.

## Bosqichlar orasidagi bog‘liqlik

```text
0. Source audit / production evidence
  -> 1. Theme/token schema + catalog compatibility
       -> 2. AI contract + layout/repeat/capacity
            -> 3. Mini App preview/editor state
                 -> 4. PPTX parity/export quality
                      -> 5. Production benchmark/release gate
```

Production/SSH’ga o‘zgartirish kiritishdan avval release gate bajarilsin. UI/editor prototype’ni ruxsat etilgan isolated branch/preview environment’da production deploy’siz sinash mumkin.

## 1-bosqich — Theme tokens va catalog parity

**Maqsad:** Python/CSS/PPTX theme’larining ID, version va token’larini bitta catalog contract’ga bog‘lash.

**Mavjud holat:** `src/templates/builtin.py`, `New dizayn/src/static/css/slide-themes.css`, `src/export/pptx_native.py` fayllarida oltita active theme alohida belgilangan. `src/templates/pptx_themes.py` ichidagi 15 legacy theme active catalog hisoblanmaydi.

**Tegiladigan fayllar:** `src/templates/builtin.py`, `src/templates/catalog.py`, `src/export/pptx_native.py`, `New dizayn/src/static/css/slide-themes.css`, `New dizayn/src/static/css/slide-renderer.css`; tegishli testlar: `tests/test_template_catalog.py`, `tests/test_export_browser.py`, `tests/test_new_dizayn_slide_renderer_css.py`. Yangi modul faqat mavjud fayllarda schema joylashtirib bo‘lmasligi isbotlansa qo‘shiladi.

**Vazifalar:**

- `theme_id`, schema version, `bg_canvas`, `bg_card`, `bg_card_alt`, text/accent, border, typography va radius maydonlarini catalog schema’da aniqlash.
- Mavjud oltita theme natijasini compatibility fixture qilish; birinchi o‘zgarishda palette’ni almashtirmaslik.
- Schema’dan CSS yaratish yoki exact mapping test orqali CSS/PPTX token parity’ni tasdiqlash.
- Sakkiz theme talabi dolzarbligini tekshirish; yangi theme’larni validation/contrast testlari bilan alohida PR’da qo‘shish.
- `get_theme()` API’ni faqat mavjud catalog helper’lari yetarli bo‘lmasa yaratish.
- Contrast va font fallback’ni tekshirish; maqsad fontlar borligi tasdiqlanmasa web/PPTX fallback farqini hujjatlashtirish.

**Xatarlar:** eski theme ID’lar, rang contrast’i, browser va PowerPoint render farqlari.<br>
**Testlar:** active ID’larning barchasi schema/CSS/PPTX’da mavjud; oltita eski palette regression snapshot; noma’lum ID fail-closed.<br>
**Qabul mezoni:** joriy 222 testda regression yo‘q; token mismatch testda aniqlanadi; theme version catalog’da qayd etiladi.<br>
**PR/Deploy:** avval catalog/schema compatibility PR; qo‘shimcha theme’lar katta o‘zgarish bo‘lsa alohida PR. Deploy shart emas; testdan o‘tish merge ruxsati emas.

## 2-bosqich — AI contract, layout mapping, repeat/capacity

**Maqsad:** joriy bir-response AI oqimini buzmasdan Gamma semantic layout’larini versioned layout catalog bilan bog‘lash.

**Tegiladigan fayllar:** `main_bot.py`, `src/ai/content_contract.py`, `src/ai/provider.py`, `universal_layout_engine.py`, `src/templates/builtin.py`, `src/templates/catalog.py`, `src/export/browser.py`. Testlar: `test_content_contract.py`, `test_ai_contract_integration.py`, `test_outline_repair_prompt.py`, `test_universal_layout_engine.py`, `test_template_catalog.py`.

**Vazifalar:**

- `cover`, `split_image`, `bento_3`, `bento_4`, `timeline_steps`, `big_stats`, `comparison`, `chart_insight` layout’larini joriy archetype/content-data bilan aniq bog‘lash. To‘liq render qilinmaydigan layout’ni supported deb belgilamaslik.
- Character budget va region word capacity’ni `report/reject/repair` natijalari bilan uyg‘unlashtirish. `report` overflow’ni sifatli export kafolati sifatida ko‘rsatmaslik.
- Catalog’dagi `repeat_policy`’ni barcha planlarda amalda enforce qilish; policy buzilsa boshqa layout tanlash yoki aniq fallback/error qaytarish.
- Deterministic/property testlar: ketma-ket takrorlanishga taqiq, `max_per_deck`, yetarli layout bo‘lmagandagi fallback, 10/25 slayd chegarasi.
- Generation’ni ikki AI call’ga ajratishdan oldin latency, cost, error recovery va JSON consistency’ni o‘lchab, mahsulot tasdig‘ini olish. Hozirgi bir call + bounded repair vaqtincha saqlanadi.
- Image search qo‘shmaslik; contract faqat image intent/alt descriptor’ni saqlashi mumkin.

**Xatarlar:** prompt output drift, repair cost, planner qo‘llamaydigan user template, hamma policy’ni qondira olmaslik.<br>
**Testlar:** deterministic fixture, invalid JSON → bounded repair → terminal error, capacity crossing, repeat policy, provider timeout.<br>
**Qabul mezoni:** noma’lum layout yoki catalog’siz model render qilinmaydi; policy violation tushuntiriladi; asosiy testlar o‘tadi.<br>
**PR/Deploy:** contract/mapping va repeat enforcement alohida PR qilinadi. #76–80 branch’lari audit branch’iga merge qilinmaydi. Production deploy yo‘q.

## 3-bosqich — Mini App preview va editor state

**Maqsad:** catalog sample preview’dan user yaratgan normalized deck preview’ga xavfsiz o‘tish; preview va PPTX bir xil model ishlatadi.

**Tegiladigan fayllar:** `New dizayn/src/templates/preview.html`, `New dizayn/src/static/js/slide-preview.js`, `New dizayn/src/static/js/miniapp-bridge.js`, `New dizayn/src/static/css/miniapp.css`, `New dizayn/src/static/css/slide-renderer.css`, `miniapp_routes.py`, joriy renderer/catalog.

**Mahsulot qarori:** user generation’dan oldin faqat theme tanlaydimi yoki yaratilgan slaydning content/layout’ini ham tahrirlaydimi? Tahrir faqat browser session’da qoladimi yoki serverda project history sifatida saqlanadimi? Persistence auth, retention, schema va API talab qilgani sababli, tasdiqsiz DB table qo‘shilmaydi.

**Vazifalar:**

- Feature flag yoki alohida route/component bilan joriy order bridge va Telegram initData auth’ni saqlash.
- Preview normalized deck state’dan foydalansin; theme/layout tanlovi va content edit state’ga qayd etilsin.
- Serverda saqlash tanlansa authenticated owner/order binding, validation, size limit, idempotency, version/conflict policy belgilanadi; browser JSON export input sifatida ishonchli deb olinmaydi.
- Sakkiz layout’ni phone/tablet/desktop, minimum/maximum text, empty/image/chart fallback holatlarida tekshirish.
- `contenteditable` ishlatilsa HTML injection yo‘q; content sanitize/validate qilinadi.

**Xatarlar:** XSS, boshqa user order’ini tahrirlash, preview/export farqi, kichik ekranda overflow, stale state.<br>
**Testlar:** frontend contract/unit, auth-negative va owner mismatch, mobile viewport screenshot/bounds; Telegram WebView/browser E2E’ni CI imkoniga qarab baholash.<br>
**Qabul mezoni:** preview state saqlanadi, export ayni revision’dan foydalanadi; sakkiz layout’da horizontal overflow/clipping testlari o‘tadi.<br>
**PR/Deploy:** UI shell/preview → edit state → persistence tarzida kichik PR’lar; production release emas.

## 4-bosqich — Native PPTX parity va export quality

**Maqsad:** normalized model asosida PPTX typography, geometry, theme/layout xatti-harakatini browser preview’ga zarur darajada yaqinlashtirish va barcha elementlarni editable saqlash.

**Tegiladigan fayllar:** `src/export/pptx_native.py`, `src/export/browser.py`, `src/templates/slide_renderer.py`, `quality_engine.py`; testlar `test_export_browser.py`, `test_export_payload.py`, `test_new_dizayn_slide_renderer_css.py`.

**Vazifalar:**

- PPTX renderer’ga ayni `theme_id`, `layout_id`, content state/version uzatish.
- Gamma layout’larini native shapes/text/tables bilan chizish; `add_chart()` native chart talab qilinsa alohida qaror/PR.
- Text fit, bounds, overflow, max/min content’ni silent crop emas, quality result sifatida qaytarish.
- Gradient va PPTX qo‘llamaydigan CSS effect uchun solid/native fallback belgilash; pixel parity va’da qilmaslik.
- 10, 15, 25 slayd va turli content density’da PPTX ZIP integrity/slide count/object bounds; target Office/LibreOffice open/repair smoke test.
- Theme/layout cross-product vakillik fixture’larida RAM, duration va artifact size’ni o‘lchash.

**Xatarlar:** PowerPoint font substitution, shape overflow, app interoperability, template ID compatibility.<br>
**Testlar:** export fixture corpus; LibreOffice/PowerPoint tekshiruvini CI/manual release evidence’ga bog‘lash.<br>
**Qabul mezoni:** valid editable PPTX; qo‘llab-quvvatlanadigan holatda full-slide raster yo‘q; structural/visual threshold o‘lchanadi.<br>
**PR/Deploy:** renderer capability’larini kichik alohida PR qilish; keraksiz image embedding/native chart qo‘shmaslik. Deploy gate shart.

## 5-bosqich — Production optimization va release

**Maqsad:** faqat o‘lchangan bottleneck’ni tuzatish, backup va test-gated deploy uchun dalil yig‘ish.

**Tegiladigan fayllar:** `.github/workflows/tests.yml`, `.github/workflows/deploy.yml`, `scripts/backup_production.py`, `src/jobs/queue.py`, `src/export/pptx_native.py`, README/deploy docs — faqat zarurat bo‘lsa.

**Vazifalar:**

- SSH/login shell/DNS, WSGI path, account quota’ni vakolatli operator tekshiradi; audit agent production’da o‘zgarish qilmaydi.
- Exact main SHA uchun test run; production backup readable/restore-verify; staged WSGI/tests/health/Mini App smoke pass.
- Queue/job lease, SQLite concurrency, disk/inode/memory, PPTX generation duration/size metric’larini secret/PII’siz yig‘ish.
- Temporary export/image fayllari diskda paydo bo‘lsa scoped root, TTL, allowlist, dry-run va backup policy bilan cleanup qo‘shish. Hozirgi `BytesIO` eksportiga cron sun’iy qo‘shilmaydi.
- SQLite → PostgreSQL faqat o‘lchangan concurrency/reliability/hosting bottleneck, migration ADR, schema map, backup va rollback rehearsal mavjud bo‘lsa.
- Deploy gate fail bo‘lsa oldingi verified source’ga rollback; secret qiymatlarini log qilmaslik.

**Xatarlar:** SSH account, backup/rollback dalili, quota, DB corruption, queue duplicate processing, stale deployment.<br>
**Testlar:** backup restore, staged WSGI import, full tests, API smoke, exact SHA check, rollback failure test; live smoke’ni vakolatli operator bajaradi.<br>
**Qabul mezoni:** server SHA = tested/main SHA; backup restore dalili; `/health`, `/miniapp`, catalog/config va vakolatli test order pass; secret qiymati oshkor bo‘lmaydi.<br>
**PR/Deploy:** workflow/config/docs o‘zgarishi bitta maqsadli; production gate tasdiqlanmaguncha auto-merge/deploy permission ochilmaydi.

## Hozircha amalga oshirilmaydigan talablar

- PostgreSQL/JSONB migration — SQLite data/queue/ledger uchun migration asoslanmagan.
- PDF creation/delivery — PPTX-only release qaroriga zid.
- Playwright/Chromium production rendering — runtime/deployment qaroriga zid; browser E2E test vositasini alohida baholash mumkin.
- Unsplash/Pexels direct fetch — allowlist/SSRF/license/privacy/cache guard hal qilinmagan.
- Background cleanup cron — temp export hozir yo‘q, eksport `BytesIO` ishlatadi.
- 2-stage AI calls — output quality, latency, cost benchmark va product qarori yo‘q.
- User project/history persistence — retention, edit ownership, DB/API design tasdiqlanmagan.

## Audit bilan bog‘liq keyingi qadam

0-bosqich source audit tugadi, lekin production’dan dalil olish imkoni bo‘lmagani sababli umumiy 0-bosqich yopilmadi. Birinchi operational dependency — Alwaysdata/production access’ni tiklab server SHA, backup, WSGI, webhook va live smoke evidence olish. 1-bosqich alohida user approval bo‘lmaguncha boshlanmaydi.


## Amalga oshirish qaydi — 2026-12-13

### 1-bosqich — PR #85
- Branch: `feat/gamma-stage-1-theme-token-parity`.
- Oltita amaldagi theme uchun versioned token schema va CSS/native PPTX parity.
- PR ochiq; `main` ga merge qilinmagan va production'ga deploy qilinmagan.

### 2-bosqich — PR #86
- Branch: `feat/gamma-stage-2-ai-layout-capacity`; base: 1-bosqich branchi.
- Planner va contract faqat 15 ta builtin layout catalog'ida region/capacity hamda deterministic renderer yo'li mavjud archetype'larni qabul qiladi.
- Gamma semantic layout mapping: `cover → title`, `split_image → visual_story`, `bento_3 → single_focus`, `bento_4 → two_column`, `timeline_steps → timeline`, `big_stats → chart`, `comparison → comparison`, `chart_insight → chart`.
- Image intent faqat `image_alt` descriptor'ini saqlaydi; tashqi rasm fetch qilinmaydi.
- Planner catalog'dagi `min_gap`, `max_per_deck`, `variant_group` qoidalarini har bir plan uchun qo'llaydi; mos muqobil bo'lmasa deterministic `single_focus` fallback izoh bilan qaytariladi.
- Catalog capacity natijasi `capacity_ratio` va `repair_required` bilan ochiq ko'rsatiladi; AI generation oqimida mavjud bitta call + bitta bounded repair saqlanadi, sig'im oshganda qisqartirish ko'rsatmasi beriladi.
- SQLite, Mini App-only, 10–25 slayd, 16:9 native editable PPTX o'zgartirilmaydi.
- PR #86 ochiq; GitHub Actions run #1209 natijasi: node --check PASS, python -m compileall -q . PASS, pytest -q tests/ — 247 passed, 123 subtests passed. Merge va production deploy bajarilmagan.


## Amalga oshirish qaydi — 3-bosqich (PR #87)

- Branch: `feat/gamma-stage-3-miniapp-preview-editor`; base: `feat/gamma-stage-2-ai-layout-capacity`.
- `slide-preview.js` umumiy normalized deck state holder beradi; `miniapp-bridge.js` theme/layout/text revision'larini boshqaradi.
- Oltita theme CSS tokenlari orqali live yangilanadi; bitta slayd uchun mavjud visual data'ga mos layout variantlari ko'rsatiladi; title/body oddiy input/textarea orqali tahrirlanadi.
- Preview serverdagi `render_deck_html` orqali qayta chiziladi; foydalanuvchi matni serverda HTMLParser bilan active markup'dan tozalanadi va renderer tomonidan escape qilinadi.
- Native export ayni `revision`, `theme_id`, `selected_archetype`, `layout_id` va content state'ni qayta tekshiradi; `build_editable_pptx` orqali 16:9 editable PPTX yaratadi.
- Preview/export route'lari `_authenticated_user` Telegram initData HMAC'ni ishlatadi va order'ni `id + telegram_id` bo'yicha tekshiradi.
- User project history uchun DB jadvali yoki migration qo'shilmagan. Editor deck faqat cheklangan process-memory cache'da turadi; process restart bo'lsa preview session tugaydi, mavjud order va Telegram'da yuborilgan PPTX saqlanadi.
- Responsive preview CSS'da mobile breakpoint, word wrapping, table scroll fallback va overflow/clipping himoyasi qo'shilgan.
- PR #87 ochiq; GitHub Actions run #1223 muvaffaqiyatli: node --check PASS, python -m compileall -q . PASS, pytest — 256 passed, 123 subtests passed. Merge va production deploy bajarilmagan.


## Amalga oshirish qaydi — 4-bosqich (Native PPTX parity va export quality)

- Branch: `feat/gamma-stage-4-pptx-parity-quality`; base: 3-bosqich PR #87 branchi.
- Native renderer 15 archetype identity'sini `selected_archetype` / `layout_plan` orqali ustuvor qabul qiladi; agenda ikki ustunli raqamlangan karta, introduction, single-focus, comparison/two-column, process/timeline, data table, chart, visual story, quote, conclusion va references uchun editable native shapes/text/table kompozitsiyalari chiziladi.
- `quality_engine.apply_quality_pass` barcha text frame'larda `TEXT_TO_FIT_SHAPE` o'rnatadi; slayd/shakl soni, text overflow, minimal font violation, near-bounds va out-of-bounds natijalarini strukturaviy report sifatida qaytaradi.
- `build_editable_pptx(..., return_quality_report=True)` hamda `ExportedDeck.quality_report` orqali quality natijasi eksport natijasiga qo'shiladi; odatiy bytes API backward-compatible.
- Preview markup'da schema version va revision metadata saqlanadi; CSS faqat browser preview uchun, native eksport esa solid theme token ranglaridan foydalanadi.
- 10/15/25 slayd, sparse/dense fixture, ZIP integrity, 16:9, no-picture, bounds, text-fit va `tracemalloc` peak allocation <60 MB / export duration threshold regression testlari qo'shildi.
- PR ochilishidan oldin GitHub Actions'da `node --check`, `python -m compileall -q .` va `pytest -q tests/` natijalari tekshiriladi. Merge va production deploy alohida tasdiqsiz bajarilmaydi.


## Amalga oshirish qaydi — 5-bosqich (Production optimization va release gate)

- Branch: `feat/gamma-stage-5-production-release-gate`; base: 4-bosqich PR #88 branchi.
- Backup utility SQLite online snapshot uchun `PRAGMA integrity_check` va jadval/qator sonlarini oladi; `.tar.gz` arxivni xavfsiz vaqtinchalik papkaga ochib, SQLite nusxasini qayta tiklaydi va jadval/qator sonlari mosligini tekshiradi. Restore dalili maxfiy bo‘lmagan manifest maydonlarida qayd etiladi.
- Deploy staging tekshiruvi umumiy CI bilan bir xil `python -m pytest -q tests/` oqimidan foydalanadi; `node --check` va `python -m compileall -q .` ham bajariladi. Live smoke ro‘yxatiga `slide-renderer.css` va `slide-themes.css` qo‘shiladi.
- `TARGET_SHA == origin/main` tekshiruvi va post-switch xatoda `OLD_SHA` ga `rollback_if_needed` saqlanadi. Deploy workflow faqat `main` branchdagi muvaffaqiyatli Tests workflow_run’dan keyin ishlaydi; Stage 5 PR branchini deploy qilmaydi.
- Queue telemetry lease/status/expired lease, generation retry urinishlari va SQLite lock/busy hodisalarini strukturali JSON loglarda beradi; PPTX eksporti duration_ms va output_bytes qayd etadi.
- `_safe_generation_error` faqat exception class nomini qaytaradi; exception matni, foydalanuvchi prompti va credential qiymatlari log yoki queue error diagnostic’iga yozilmaydi.
- `docs/RELEASE_GATE_STAGE_5.md` vakolatli operator uchun SSH/WSGI, backup restore evidence, Telegram 10/25 slaydli live order va WSGI worker RSS <60 MiB checklist’ini beradi.
- Agent production SSH’ga ulanmagan va live deploy qilmagan. Backup/restore avtomatik testlarda vaqtinchalik papkada bajariladi; live host backup va Telegram smoke sinovi operator tomonidan release vaqtida bajariladi.
