# Gamma dizayn tizimi — 0-bosqich arxitektura auditi

**Audit sanasi:** 2026-12-12<br>
**Repository:** `Ergashev-sh/Tez-slayd`<br>
**Tekshirilgan canonical ref:** `main`<br>
**Audit HEAD:** `59b476362c43e67d1fddf991beb39cbbd48e84d2`<br>
**Audit branch:** `docs/gamma-phase-0-architecture-audit`<br>
**Holat:** GitHub source auditi yakunlandi; production auditi kirish/DNS cheklovi sabab bloklangan. 0-bosqich production acceptance bo‘yicha to‘liq yopilmagan.<br>
**Chegara:** kod, dependency, ma'lumotlar, GitHub `main` va production o‘zgartirilmadi.

## 1. Xulosa

`main`da Mini App-only buyurtma oqimi, webhook/WSGI runtime, SQLite wallet va order ledger, durable generation queue, Gemini provider, JSON content contract, bounded repair, template catalog, layout planner va tahrirlanadigan native PPTX eksporti mavjud. Amaldagi mahsulot qarorlari: faqat Mini App orqali yaratish, 10–25 slayd, 16:9 PPTX-only, manual UZS wallet, SQLite va canonical `main`.

Gamma yo‘l xaritasidagi ayrim poydevorlar qisman mavjud bo‘lsa-da, hujjatdagi dizayn tizimi hali to‘liq amalda emas. Faol Mini App katalogida olti tema bor; boshqa legacy renderer’da 15 tema bor. AI bir so‘rovda outline va strukturalangan slayd mazmunini yaratadi; ikki bosqichli architect, Pydantic modellari, real rasm qidirish, Mini App’da yaratilgan taqdimotni inline tahrirlash/saqlash, foydalanuvchi uchun theme switcher va layout reroll mavjud emas. PPTX renderer native text/shape/table chizadi; chart’lar shape-bar, image intent esa placeholder bilan cheklangan. HTML va PPTX ko‘rinishlari bir xil layoutni chizmaydi.

## 2. Tekshiruv usuli va ishonch chegarasi

- GitHub `main` tree, commitlar, PR’lar, branch’lar va Actions holati `gh` orqali tekshirildi.
- `main` checkout’da `compileall`, Mini App JS `node --check` va `python -m unittest discover -s tests -q` bajarildi. Loyiha `requirements.txt` dependency’lari alohida, session-local virtualenv’ga o‘rnatildi; **222 test muvaffaqiyatli**.
- Test vaqtida `WEBHOOK_SECRET` bo‘lmasa bot tokenidan hosil qilingan fallback haqida runtime ogohlantirishi chiqdi. Bu mahalliy test muhiti xabari; production env qiymati tekshirilmagan.
- `tezkorslayd.alwaysdata.net` uchun xavfsiz GET tekshiruvlari DNS resolve bo‘lmagani sabab javob bermadi. SSH/Alwaysdata paneli, webhook holati, production SHA, DB/backup va live Telegram order tekshirilmadi.
- Secret, token, `.env` qiymati yoki foydalanuvchi ma'lumoti o‘qilmadi/chiqarilmadi.
- `TEZ_SLayd_MASTER_DOCUMENT.md` tekshirilgan root tree’da yo‘q.

## 3. GitHub source, branch, PR va workflow

### 3.1 HEAD, commitlar va repository

Auditdagi `main` HEAD — `59b476362c43e67d1fddf991beb39cbbd48e84d2` (`prompt`, 2026-12-12 18:00 UTC). Tree’da 96 tracked fayl bor; quyida to‘liq tree keltirilgan. Repository’da 85 branch ko‘rindi. Branch’larning katta qismi allaqachon merge qilingan bosqichlar, eski release/fix branch’lari va ochiq PR branch’laridir; faqat branch nomiga qarab merge qilish xavfsiz emas.

Oxirgi 15 commit:

| SHA | Sana (UTC) | Xabar |
|---|---|---|
| `59b4763` | 2026-12-12 18:00 | prompt |
| `52868c6` | 2026-12-12 17:01 | Add files via upload |
| `a04f7fe` | 2026-12-10 12:42 | Align outline bullet limits and slide prompt with validation tests |
| `bf35d23` | 2026-12-10 12:42 | Fix paragraph initialization in native PPTX text rendering |
| `5c40605` | 2026-12-10 12:39 | AI slayd sifati va eksport moslashuvini yaxshilash |
| `b0bccdb` | 2026-12-09 12:05 | Add regression test for stale admin order retry listing |
| `373f861` | 2026-12-09 12:05 | Fix admin order list stale-order timestamp lookup |
| `07e2240` | 2026-12-09 10:19 | Normalize uploaded template asset paths safely |
| `a26218a` | 2026-12-09 10:17 | Use queue migrations and respect active generation leases |
| `cf46f6c` | 2026-12-09 10:15 | Clarify chat-based receipt review to users |
| `74cc612` | 2026-12-09 10:14 | Complete warehouse bot identity fixture |
| `0241232` | 2026-12-09 10:13 | Restrict admin management and retry only stale orders |
| `c6eb143` | 2026-12-09 10:11 | Fix warehouse handler test fixture |
| `8339854` | 2026-12-09 10:10 | Harden admin state flows and safe order retries |
| `0cd2860` | 2026-12-09 10:09 | Test Telegram chat admin panel access and workflows |

### 3.2 Ochiq PR’lar va xavfsiz integratsiya

Audit vaqtida quyidagi ochiq PR’lar qayd etildi:

| PR | Yo‘nalish | Holat / qaror |
|---|---|---|
| #76–#80 | Yangi Gamma 1–5 bosqich branch zanjiri | Ochiq, audit branch’idan alohida. Tartibi `#76 → #77 → #78 → #79 → #80`; bazalar ketma-ket ulangan. Ko‘r-ko‘rona merge qilinmasin. |
| #76 | Theme tokens | `main`ga qaratilgan. `Tests` `action_required`; Cloudflare Workers check failed. |
| #77–#80 | AI / Mini App / PPTX / production | PR `Tests` muvaffaqiyatli; har birida Workers Builds failed. Native stack #81 haqida oldingi ish qayd etgan; bu audit PR’i unga qo‘shilmaydi. |
| #62 | Gemini provider timeout | Ochiq, `main`ga qaratilgan; Gamma dizayn bosqichidan mustaqil, alohida ko‘rib chiqilsin. |
| #19 | Production Telegram webhook runtime | Ochiq, `main`ga qaratilgan; production arxitektura o‘zgarishi. |
| #14–#18 | Eski AI/Gamma/editor zanjiri | Draft/open va eski parent branch’larga bog‘liq; yangi #76–80 zanjiridan alohida, avtomatik birlashtirilmasin. |
| #1, #8, #13 | Legacy generation, redesign va wallet branch’lari | Ochiq/draft va eski base’lar; `main`da mavjud bo‘lmagan kodni sinchiklab taqqoslash kerak. |

Tegishli merge’lar: #53 Mini App-first arxitektura; #55 template catalog lifecycle; #56 AI contract; #58 bounded repair; #59 Gemini provider adapter; #61 layout ID/region metadata; #64 native editable PPTX; #65 PDF/Chromium dependency olib tashlash; #67 text auto-fit; #70 oldingi audit; #71 shared dispatcher/SQLite FSM; #72–#74 wallet/order/queue va admin integrity; #75 production readiness/legacy cleanup. Bu merge’lar yangi Gamma PR’larini tekshirishda source of truth bo‘lib qoladi.

### 3.3 Oxirgi 15 GitHub Actions run

| Run | Workflow | Ref / SHA | Natija | Sana (UTC) |
|---|---|---|---|---|
| 49005978986 | Tests (PR) | stage 5 / `7a2b4d8` | success | 2026-12-12 17:48 |
| 49005978808 | Tests (PR) | stage 2 / `f2bda73` | success | 2026-12-12 17:48 |
| 49005978750 | Tests (PR) | stage 4 / `9484481` | success | 2026-12-12 17:48 |
| 49005978731 | Tests (PR) | stage 3 / `d08ce33` | success | 2026-12-12 17:48 |
| 49005551834 | Tests (PR) | stage 1 / `927c376` | action_required | 2026-12-12 17:43 |
| 48548540207 | Deploy to Alwaysdata | `main` / `a04f7fe` | success | 2026-12-10 12:43 |
| 48548450157 | Deploy to Alwaysdata | `main` / `a04f7fe` | skipped | 2026-12-10 12:42 |
| 48548428379 | Tests (push) | `main` / `a04f7fe` | success | 2026-12-10 12:42 |
| 48548384269 | Tests (push) | `main` / `bf35d23` | cancelled | 2026-12-10 12:42 |
| 48547897671 | Deploy to Alwaysdata | `main` / `5c40605` | skipped | 2026-12-10 12:39 |
| 48547819683 | Tests (push) | `main` / `5c40605` | failure | 2026-12-10 12:39 |
| 48298194152 | Deploy to Alwaysdata | `main` / `b0bccdb` | success | 2026-12-09 12:06 |
| 48298136490 | Deploy to Alwaysdata | `main` / `b0bccdb` | skipped | 2026-12-09 12:06 |
| 48298102307 | Tests (push) | `main` / `b0bccdb` | success | 2026-12-09 12:06 |
| 48298061933 | Tests (push) | `main` / `373f861` | cancelled | 2026-12-09 12:05 |

Source tree’da `.github/workflows/tests.yml` va `deploy.yml` — ikki workflow bor; GitHub workflow run API’da ham joriy manba sifatida shu ikkisi ishlatilgan. `Tests` pull request’da ishlaydi; `main` push’da Markdown/docs-only o‘zgarishlar `paths-ignore` orqali skip qilinadi. Tests Python 3.12, JS syntax, `compileall` va unit tests’ni bajaradi. Deploy faqat `main` branch’dagi muvaffaqiyatli Tests workflow tugagach boshlanadi; Alwaysdata’da `.env`, backup, staging install, WSGI import, testlar, latest-main SHA guard va live smoke endpoint’lari tekshiriladi. 2026-12-10 dagi success faqat `a04f7fe` uchun; audit HEAD `59b4763` production’da ishlayapti degani emas.

### 3.4 To‘liq canonical tree (96 fayl)

```text
.env.example
.github/workflows/deploy.yml
.github/workflows/tests.yml
.gitignore
0-bosqichprompt.md
LICENSE
New dizayn/README.md
New dizayn/src/rasm/logo.jpg
New dizayn/src/static/css/miniapp.css
New dizayn/src/static/css/slide-renderer.css
New dizayn/src/static/css/slide-themes.css
New dizayn/src/static/js/miniapp-bridge.js
New dizayn/src/static/js/slide-preview.js
New dizayn/src/templates/preview.html
README.md
YAKUNIY_TEXNIK_TOPSHIRIQ.md
backups/.gitkeep
content_quality.py
data/.gitkeep
design_system.py
docs/STAGE_0_FULL_AUDIT_20261205.md
docs/STAGE_1_FINAL_AUDIT.md
docs/STAGE_1_INTEGRATION_20261205.md
docs/STAGE_2A_WALLET_INTEGRITY_20261205.md
docs/STAGE_2B_ORDER_LIFECYCLE_20261205.md
docs/STAGE_2C_CONCURRENCY_MONITORING_20261205.md
docs/STAGE_2_TEMPLATE_AI_ARCHITECTURE.md
docs/TEMPLATE_IMPORTER_PPTTOHTML.md
layout_engine.py
logs/.gitkeep
main_bot.py
miniapp_only_router.py
miniapp_routes.py
quality_engine.py
requirements.txt
scripts/backup_production.py
slide_structure.py
src/__init__.py
src/ai/content_contract.py
src/ai/provider.py
src/billing/__init__.py
src/billing/wallet.py
src/bot/__init__.py
src/bot/admin_chat.py
src/bot/middlewares/.gitkeep
src/bot/storage.py
src/core/.gitkeep
src/export/__init__.py
src/export/browser.py
src/export/pptx_native.py
src/jobs/__init__.py
src/jobs/queue.py
src/services/.gitkeep
src/static/css/.gitkeep
src/static/images/.gitkeep
src/static/js/.gitkeep
src/templates/.gitkeep
src/templates/builtin.py
src/templates/catalog.py
src/templates/pptx_themes.py
src/templates/slide_renderer.py
src/web/__init__.py
src/web/routes/.gitkeep
tests/test_admin_chat.py
tests/test_ai_contract_integration.py
tests/test_ai_provider.py
tests/test_canonical_runtime.py
tests/test_content_contract.py
tests/test_content_quality.py
tests/test_design_system.py
tests/test_export_browser.py
tests/test_export_payload.py
tests/test_fsm_storage.py
tests/test_generation_queue.py
tests/test_layout_engine.py
tests/test_main_bot_outline.py
tests/test_miniapp_frontend_contract.py
tests/test_miniapp_generation_task.py
tests/test_miniapp_init_data_validation.py
tests/test_miniapp_only_entrypoint.py
tests/test_new_dizayn_html_renderer.py
tests/test_new_dizayn_slide_renderer_css.py
tests/test_order_lifecycle.py
tests/test_outline_repair_prompt.py
tests/test_polling_guard.py
tests/test_production_backup.py
tests/test_template_admin_routes.py
tests/test_template_catalog.py
tests/test_universal_layout_engine.py
tests/test_wallet.py
tests/test_webhook_secret.py
tests/test_webhook_startup_guard.py
tez_slayd_bot_gamma_darajasidagi_dizayn_tizimi_yo_l_xaritasi.md
universal_layout_engine.py
webhook_app.py
wsgi.py
```

Audit branch’iga qo‘shiladigan yangi hujjatlar bu `main` tree snapshot’idan keyin yaratiladi.

## 4. Amaldagi runtime va backend arxitekturasi

```text
Telegram Mini App
  -> wsgi.py / webhook_app.py (Flask + webhook, bitta runtime)
  -> miniapp_routes.py (Telegram initData auth, config/catalog, create/status APIs)
  -> SQLite transaction (wallet debit + idempotent order + generation job)
  -> src/jobs/queue.py (durable claim/lease/retry)
  -> main_bot.generate_outline() -> src/ai/provider.py -> Gemini
  -> content contract + bounded repair + layout planning/catalog resolution
  -> src/export/browser.py -> src/export/pptx_native.py
  -> Telegram send_document(PPTX only)
  -> order sent yoki terminal failure + exactly-once refund
```

| Modul | Haqiqiy vazifa va bog‘lanish | Test / cheklov |
|---|---|---|
| `wsgi.py`, `webhook_app.py` | Bitta Flask WSGI `application`, Telegram webhook, Mini App routes, bot runtime va SQLite FSM/queue wiring. | `test_canonical_runtime.py`, `test_webhook_*`; live WSGI server tasdiqlanmagan. |
| `miniapp_only_router.py`, `src/bot/storage.py` | Chat’dan presentation generation olib tashlangan; durable SQLite FSM storage. | `test_miniapp_only_entrypoint.py`, `test_fsm_storage.py`. |
| `miniapp_routes.py` | Authenticated Mini App endpoint’lari, catalog/config, idempotent order yaratish, debit/queue, generation delivery, status/admin flows. | `test_miniapp_*`, `test_order_lifecycle.py`; yaratish faqat Mini App. |
| `main_bot.py` | Settings/DB, Telegram dispatcher, `generate_outline`, legacy helper’lar. `build_presentation` bor, ammo production task yo‘li uni chaqirmaydi. | Outline/quality/runtime testlari. |
| `src/ai/provider.py` | Gemini’ni provider adapter ortiga ajratadi, timeout/error handling. | `test_ai_provider.py`; ikkinchi AI architect bosqichi yo‘q. |
| `src/ai/content_contract.py` | Standard-library validator; normalized 10–25 slide model, role, blocks, visual intent/data. | `test_content_contract.py`, `test_ai_contract_integration.py`; Pydantic emas. |
| `universal_layout_engine.py`, `layout_engine.py` | Semantic intent/archetype tanlash, uploaded PPTX geometriya bilan moslash va controlled source reuse. `src/templates/catalog.py` bilan stable layout ID/region/capacity yechimi. | `test_universal_layout_engine.py`, `test_layout_engine.py`; repeat policy metadata enforcement yo‘q. |
| `src/templates/builtin.py`, `catalog.py` | Olti built-in CSS theme, manifest, layout ID, region/capacity/repeat policy, active lifecycle, upload/admin catalog. | `test_template_catalog.py`, `test_template_admin_routes.py`; order-level immutable manifest snapshot yo‘q. |
| `src/templates/slide_renderer.py`, `src/export/browser.py` | Semantic outline’ni HTML ko‘rinishga normalizatsiya/validatsiya; `browser.py` HTML’ni PPTX’ga embed qilmaydi, native builder’ga uzatadi. | renderer/export testlari; browser/Playwright production renderer emas. |
| `src/jobs/queue.py`, `src/billing/wallet.py` | Durable queue lease/retry/fencing; idempotent wallet ledger; fail/refund recovery. | `test_generation_queue.py`, `test_wallet.py`, order/concurrency tests. |
| `src/bot/admin_chat.py`, `miniapp_routes.py` | Telegram admin chat, admin API, wallet/top-up review, pricing, catalog, reconciliation. | `test_admin_chat.py`, `test_template_admin_routes.py`. |
| `design_system.py`, `slide_structure.py`, `layout_engine.py`, `quality_engine.py`, `content_quality.py` | Eski/umumiy layout, quality, document-structure helper’lari. Ularning hammasi active Mini App export pipeline’da ishlatilishini tasdiqlovchi to‘liq call chain topilmadi; alohida e’lon qilmasdan o‘chirmaslik kerak. | `test_design_system.py`, `test_content_quality.py`, `test_layout_engine.py`; legacy/public API riskini tekshirish kerak. |

SQLite asosiy persistent store: user/wallet/ledger, orders/events, queue jobs, FSM, template/catalog va admin state. To‘lov modeli manual UZS top-up va admin review; payment confirmation’ni karta/Stars checkout deb qabul qilmaslik kerak. Queue terminal failure’da ledger orqali refund qiladi. DB mavjud foydalanuvchi/ma'lumotlari migratsiya va backup talabisiz ko‘chirilmasin.

## 5. Design tokens, theme va catalog auditi

| Sirt | Hozirgi holat | Cheklov |
|---|---|---|
| Python active PPTX palette | `src/export/pptx_native.py`: 6 ID — `academic-blue`, `business-pro`, `minimalist-light`, `tech-cyan`, `emerald-edu`, `royal-indigo`; bg/accent/text/muted/card/border. | Gamma’dagi 8 ID va to‘liq token schema yo‘q. |
| CSS active | `New dizayn/src/static/css/slide-themes.css` va `slide-renderer.css`: shu 6 theme class/palette. | Python/CSS token parity generated/validated contract emas. |
| Built-in catalog | `src/templates/builtin.py`: olti template, layout manifest, CSS class, versioned IDs, regions, capacity, overflow va repeat metadata. | Catalog layout metama’lumoti CSS geometry bilan har theme uchun boshqacha emas. |
| Legacy Python theme | `src/templates/pptx_themes.py`: 15 ta legacy theme/builder. | Active generation `export_deck` call chain’ida ishlatilishi ko‘rsatilmagan; faqat katalog soniga qo‘shib hisoblamaslik kerak. |
| Design API | `design_system.py` bor, lekin canonical `get_theme(theme_id)` va yagona theme registry manbasi emas. | Naming/schema/version parity yo‘q. |
| Mini App UI theme control | `slide-preview.js`-dagi tugma root `data-theme` atributi orqali app’ning dark/light rejimini o‘zgartiradi. | Bu taqdimot theme switcher’i emas; foydalanuvchining inline theme holati export’ga uzatilmaydi. |

Prompt’dagi `bg_canvas`, `bg_card`, `bg_card_alt`, `text_primary`, `text_secondary`, `accent_primary`, `accent_soft`, `border_color`, font pair va border radius token’lari unified source’da yo‘q. Ranglar renderer CSS/Python’da hard-coded palette/style’larda takrorlanadi. Catalog’da version, stable `theme:archetype:v1` layout ID, region, word capacity, `report/reject` overflow policy, `draft/active/archived` lifecycle va admin/preview API mavjud; yangi tizim catalog’ni chetlab o‘tmasin.

## 6. Layout holati

| Gamma layout | AI contract / planner | HTML va PPTX | Mini App / test | Xulosa |
|---|---|---|---|---|
| `cover` | `cover` role mavjud; planner `title`/`hero` semantic archetype’ga yaqinlaydi. | Umumiy title role va native text. | Catalog sample preview; contract/render tests. | Qisman; aynan Gamma layout ID/schema emas. |
| `split_image` | `visual_intent=image` va `visual_story` mavjud. | HTML’da image intent/placeholder; PPTX’da real asset emas, placeholder/shape. | Yaratilgan deck’ni editor preview’da ko‘rsatmaydi. | Qisman; rasm fetch yo‘q. |
| `bento_3` | `cards` list yoki `bento_3` contract archetype mavjud emas. | Umumiy renderer’da aynan bento card layout yo‘q. | Gamma-specific real preview yo‘q. | Yo‘q. |
| `bento_4` | `bento_4` contract archetype mavjud emas. | Aynan 4-kartali grid yo‘q. | Gamma-specific real preview yo‘q. | Yo‘q. |
| `timeline_steps` | Timeline/diagram data va `process`/`timeline` semantic archetype bor. | HTML/PPTX umumiy semantic list/shape darajasida. | Yaratilgan slide uchun tahrir preview yo‘q. | Qisman. |
| `big_stats` | `statistic`, `chart`, `kpi_stats` semantik nomlari bor, ammo Gamma `metrics[3]` contract yo‘q. | Umumiy statistic/chart bars; tayyor stat-card layout emas. | Faol Mini App deck editor’da yo‘q. | Qisman. |
| `comparison` | Contract ikki side’ni tekshiradi; planner `comparison` bor. | HTML/native shape/text ko‘rinishi mavjud. | Preview design samples; behavior testlari. | Eng yaqin qisman/funksional semantik moslik. |
| `chart_insight` | Chart values/labels contract va `chart` archetype bor. | HTML CSS bar; PPTX editable native bar-shape’lar. Native Office chart yoki pie chart emas. | Yaratilgan deck preview/editor yo‘q. | Qisman. |

`quote_hero`, `bullet_cards`, `bento_3/4` kabi nomlar roadmap’ning umumiy tamoyillari va 8-layout ro‘yxati o‘rtasida ham farq qiladi. Shu sabab ID mapping’ni yangi contract/catalog version bilan barqarorlashtirib, nomlarni hozircha o‘zgartirmasdan tafovutni bartaraf etish kerak.

Anti-repetition хоёр механизм хоорондоо ялгаатай:

1. `universal_layout_engine._global_assignment()` source slide’ni reuse qilishga kichik penalty bilan qo‘shimcha slotlar yaratib ruxsat beradi; bu ketma-ket bir xil archetype chiqmasligiga qat’iy kafolat emas.
2. Built-in manifest’dagi `repeat_policy` catalog’da tekshiriladi va `resolve_layout_compatibility()` natijasida metadata sifatida uzatiladi, lekin resolver `max_per_deck/min_gap`ni planda enforcement qilib tekshirmaydi. Active entry’lar uchun ushbu policy’ni runtime’da ishlaydi deb hisoblamang.

## 7. AI generation ба quality pipeline

1. Mini App `/api/presentation/create` endpoint’iga Telegram initData bilan tasdiqlangan so‘rov va idempotency key yuboradi.
2. SQLite transaction wallet debit, order va queue job’ni birgalikda yaratadi; worker job’ni claim/lease orqali oladi.
3. `main_bot.generate_outline(topic, slide_count)` Gemini provider’dan bitta completion ichida slide outline/bullets va semantic visual data oladi. Bu alohida outline tasdiqlash va keyingi content generation emas.
4. `src/ai/content_contract.py` modelni normalize/validate qiladi; fixed fields, 10–25 slides, visual intent/data constraints va limits’ni tekshiradi. Provider output yaroqsiz bo‘lsa `main_bot.py` bounded repair prompt’ni bir marta qo‘llashi mumkin. Pydantic dependency/model yo‘q.
5. Layout planner intent’ga mos archetype tanlaydi va catalog manifest’dan `layout_id`, region/capacity/repeat metadata oladi. Active overflow behavior — `report`; ortiqcha matn avtomatik AI’ga yuborilib tuzatilmaydi.
6. `src/export/browser.py` semantic outline’ni native PPTX builder’ga beradi. Telegram’ga faqat PPTX yuboriladi.
7. Gemini/provider, invalid output yoki delivery xatosi terminal order lifecycle’da qayd etilib refund recovery ishlatiladi; tasdiqlanmagan local fallback text/deck yaratilmaydi.

| Savol | Xulosa |
|---|---|
| Hozirgi AI faqat title’li outline yaratadimi? | Yo‘q; title/bullet blocks va visual data’ni bitta response’da beradi, ammo mustaqil rich slide JSON/layout architect emas. |
| Layout хаанаас сонгогдох вэ? | Semantic role/visual intent → universal planner → built-in/selected manifest compatibility. |
| Manifest ishlatiladimi? | Ha; stable ID/region/capacity oladi. |
| Character/capacity budget? | Contract-ийн text limits болон manifest word capacity байдаг; overflow нь active policy дээр report/metadata, засвар биш. |
| JSON noto‘g‘ri bo‘lsa? | Parse/contract reject; bounded repair; keyin ham muvaffaqiyatsiz bo‘lsa order failed/refund. |
| Gemini fallback/provider? | Gemini adapter va timeout bor; boshqa provider/local model tasdiqlanmagan. |
| Qat’iy anti-repeat bormi? | Yo‘q; reuse penalty — preference, repeat policy runtime enforcement qilinmaydi. |
| Haqiqiy rasm bormi? | Image retrieval/cache yo‘q; alt text va placeholder bor. |
| Sources/references? | References slide role mavjud; URL/source provenance va factual verification yo‘q. |

## 8. Mini App frontend аудиты

Entry point `New dizayn/src/templates/preview.html`; JS нь `slide-preview.js`, authenticated order bridge нь `miniapp-bridge.js`; app CSS `miniapp.css`, slide render CSS/theme `slide-renderer.css` ба `slide-themes.css`.

| Funksiya | Mavjudmi? | Fayl / API | Test va cheklov |
|---|---|---|---|
| Telegram WebApp, authentication | Ha | `preview.html`, `miniapp-bridge.js`, Mini App APIs | `test_miniapp_init_data_validation.py`; server initData auth tekshiradi. |
| Katalog tanlash, preview navigation | Ha | `slide-preview.js`, `/api/design-catalog` | Frontend contract test. Preview — catalog sample/iframe, foydalanuvchi yaratgan real deck emas. |
| Order create/status/error/loading | Ha | bridge, `/api/presentation/create`, `/api/presentation/status/*` | `test_miniapp_frontend_contract.py`, order tests; idempotency key ishlatiladi. |
| Responsive Mini App form | Qisman | `miniapp.css` | 8-layout deck uchun real mobile overflow test yo‘q. |
| Theme toggle | Cheklangan | root `data-theme` light/dark | App rang rejimi; presentation theme emas. |
| User presentation theme switch | Yo‘q | — | Deck JSON/export state’da theme editing yo‘q. |
| Layout reroll | Yo‘q | — | — |
| Inline edit/contenteditable | Yo‘q | — | — |
| Presentation edit state persistence | Yo‘q | SQLite’da order/job bor; project JSON/editor save API yo‘q | — |
| Catalog/admin lifecycle | Ha | admin APIs/routes/catalog | catalog tests. |

`slide-renderer.css` 13.333333in × 7.5in o‘lchamdagi qat’iy slide canvas’dan foydalanadi; browser sample preview iframe ichida scroll mumkin. Bu 8-layout Mini App editor’ining responsive/bounds kafolati emas.

## 9. Native PPTX export

- Production order worker `miniapp_routes._generate_and_deliver()` → `main_bot.generate_outline()` → `src.export.browser.export_deck()` → `src/export/pptx_native.py` yo‘li orqali PPTX yuboradi. `main_bot.build_presentation()` va `src/templates/pptx_themes.py` legacy builder’larini bu yo‘l bilan adashtirmang.
- Slayd 16:9; native PowerPoint text boxes/shapes/tables; text auto-fit va zip/slide-count/integrity tekshiruvlari mavjud. Fayl `BytesIO`da saqlanib Telegram’ga yuboriladi; headless Chromium/Playwright/PDF runtime dependency yo‘q.
- Faol PPTX renderer palette CSS’dagi olti theme ID’dan foydalanadi, ammo token’larni CSS’dan avtomatik olmaydi. HTML gradient PPTX’da solid fill/palette’ga aylanadi.
- Contract’dagi chart data HTML’da CSS bar, PPTX’da tahrirlanadigan bar shape sifatida chiziladi; native `add_chart()` yoki pie chart emas.
- AI image intent uchun `image_alt` berishi mumkin, ammo image URL/assets fetch/embed pipeline yo‘q. Renderer placeholder ishlatishi mumkin.
- Native table/editable shape’larni tahrirlash mumkinligi layout/visual parity’ni isbotlamaydi. 25 slaydli real deck Office/LibreOffice/Google Slides’da ochilib repair talab qilishi tekshirilmagan.
- RAM <60MB va .pptx 2–4MB kabi Gamma roadmap threshold’lari production trace/benchmark bilan tasdiqlanmagan. Hozirgi BytesIO export uchun temp cleanup cron kerak emas; asset/temp fayllar qo‘shilsa qayta baholash kerak.
- Export testlari generated archive, slide count va output content/object’larni tekshiradi; production user file PowerPoint GUI’da ochib ko‘rilmagan.

## 10. Test, quality, security coverage

Audit virtualenv’dagi real natijalar:

```text
python -m unittest discover -s tests -q  -> Ran 222 tests, OK
python -m compileall -q .                -> success
node --check New dizayn/src/static/js/slide-preview.js -> success
node --check New dizayn/src/static/js/miniapp-bridge.js -> success
```

Test suite AI contract/provider/repair, layout engine, template catalog/admin, renderer/export, Mini App initData/order, FSM/queue/wallet, webhook secret/startup, backup va admin chat’ni qamrab oladi. 29 test module mavjud. Visual regression/browser end-to-end, real Telegram webhook/order, PowerPoint app interop, RAM/file size threshold, image failure/cache, user editing/theme/layout state persistence va anti-repeat property uchun acceptance testlar yo‘q. Source’da security behavior regression testlari bor, ammo bu penetration/security certification emas.

## 11. Production / deploy

- So‘nggi ko‘ringan muvaffaqiyatli Deploy run `48548540207`, SHA `a04f7fe`, 2026-12-10. Bu audit HEAD `59b4763` production’ga deploy bo‘lganini tasdiqlamaydi.
- Deploy workflow main `Tests` muvaffaqiyatli bo‘lganda ishga tushadi va production backup, staging WSGI/import/tests hamda source SHA guard’ni tekshiradi; activation’dan so‘ng `/health`, `/miniapp`, static assets va JSON API’da live smoke bajaradi.
- `YAKUNIY_TEXNIK_TOPSHIRIQ.md` va oldingi `docs/STAGE_0_FULL_AUDIT_20261205.md` Alwaysdata SSH login `This account is currently not available` blocker’ini qayd etgan. 2026-12-12 auditda serverga ulanib blocker’ni qayta tekshirib bo‘lmadi.
- Ushbu auditda production host’ga faqat GET so‘rovlari yuborildi; DNS resolve bo‘lmadi. SSH, restart, webhook mutation yoki deploy bajarilmadi.
- Server SHA, amaldagi WSGI path/callable, `.env` variable mavjudligi, webhook status, disk/quota, SQLite data/backup, runtime logs va live Mini App/order tasdiqlanmadi.
- Shu sabab production 2026-12-12 HEAD’da deb aytib bo‘lmaydi. Deploy acceptance ochiq.

## 12. Hujjat va kod o‘rtasidagi ziddiyatlar, qarorlar va ta’siri

| # | Ziddiyat | Amaldagi kod/dalil | Ustuvor qaror va keyingi qadam |
|---|---|---|---|
| 1 | Eski docs/roadmap’da PDF + rasmli PPTX deyilgan | `main` faqat editable PPTX chiqaradi | PDF qayta qo‘shilmasin; 16:9 native PPTX saqlansin. |
| 2 | Theme soni 10–15, 8 va 6 deb turlicha berilgan | Active catalog/PPTX/CSS = 6; legacy builder = 15 | Hozirgi asos — 6 active theme. 8 theme kengaytmasi versioned schema/test bilan taklif qilinadi. |
| 3 | Layout nomi va soni barqaror emas | Contract’da 19 semantic archetype; Gamma’ning 8 nomi birma-bir yo‘q | ID mapping/version va acceptance’ni avval tasdiqlash; catalog yagona manba bo‘lsin. |
| 4 | Har bir deck uchun AI’ni ikki bosqichli qilish talabi | Bitta Gemini response + bounded repair | Hozirgi contract’ni saqlash; ikkinchi bosqichni latency/cost/consistency benchmark’dan keyin hal qilish. |
| 5 | Pydantic majburiy deb ko‘rsatilgan | Production pipeline standard-library validator ishlatadi | Dependency qo‘shish zarurati isbotlanmagan; avval mavjud contract’ni yaxshilash. |
| 6 | Qat’iy anti-repeat talab qilingan | Source reuse penalty va enforcement qilinmaydigan manifest metadata bor | Policy’ni planner compatibility qatlamida amalda bajarish va deterministic test qo‘shish. |
| 7 | Unsplash/Pexels real image fetch talab qilingan | Image intent alt/placeholder bor | URL fetch’ni SSRF/license/privacy/cache/file-size threat model va tasdiqlangan manba bo‘lmaguncha o‘chirilgan holda qoldirish. |
| 8 | CSS/Python theme tizimi birlashtirilgan deb ko‘rsatilgan | Oltita palette ikki joyda takrorlanadi; 15 legacy palette alohida | Bitta registry/schema’dan CSS/PPTX yaratish yoki parity test qo‘shish; legacy mapping’ni saqlash. |
| 9 | Mini App editor/theme/reroll mavjud deb taxmin qilingan | Catalog sample va order create/status bor; editor state yo‘q | Preview va yuboriladigan artifact bitta normalized model ishlatsin; save/reload alohida scope. |
| 10 | HTML preview PPTX’ga aylanadi deb qaralgan | Browser module semantic input’dan native Python object yaratadi | Bitta normalized model, ikki renderer; pixel-identical parity va’da qilinmasin. |
| 11 | Editable chart deb tushunilishi mumkin | PPTX bar’lari editable shape, native chart emas | Joriy feature’ni “editable shapes” deb atash; native chart’ni faqat real ehtiyoj bo‘lsa qo‘shish. |
| 12 | AI image/file bytes export’ga tayyor deb qaralgan | Asset manager yo‘q, placeholder bor | Asset pipeline’ni alohida security/license acceptance bilan rejalash. |
| 13 | PostgreSQL JSONB majburiy deb ko‘rsatilgan | Runtime/business data, queue/ledger/FSM SQLite’da | Bevosita ko‘chirmaslik; o‘lchangan migration case bo‘lsa ADR/backup/dual-run rejalash. |
| 14 | User deck project saqlanadi va qayta tahrirlanadi deb qaralgan | SQLite order/log saqlaydi; project JSON/edit API yo‘q | Editor persistence talabini schema/retention/access-control bilan hal qilgach DB schema qo‘shish. |
| 15 | Cron cleanup/temp export kerak deb qaralgan | PPTX `BytesIO`; deploy workflow vaqtinchalik worktree’ni tozalaydi | Diskka asset yozish boshlangan taqdirdagina scoped TTL cleanup qo‘shish; hozir speculative cron yaratmaslik. |
| 16 | Deploy workflow success production holatini tasdiqlaydi deb qaralgan | Oxirgi run `a04f7fe`; server GET DNS ishlamadi; oldingi SSH blocker bor | Release status’ni faqat server SHA, backup va live smoke dalili bilan tasdiqlash. |
| 17 | Cloudflare failed check `main` runtime xatosi deb qaralishi mumkin | #76–80 PR’larda Workers Builds alohida failed; bu main Tests failure emas | External check egasi, maqsadi va required status’ni PR bo‘yicha tekshirish. |
| 18 | `TEZ_SLayd_MASTER_DOCUMENT.md` source of truth sifatida ko‘rsatilgan | Fayl repository tree’da yo‘q | Mavjud bo‘lmagan hujjatni manba qilmaslik; canonical technical task’dan foydalanish. |

`YAKUNIY_TEXNIK_TOPSHIRIQ.md` hujjatining eng so‘nggi “AMALDAGI QARORLAR” qismi va `main` source eski matn, PR branch hamda Gamma roadmap’dan ustun. 2026-12-05 hisobot tarixiy audit bo‘lib, hozirgi HEAD auditi emas.

## 13. Eng muhim 10 ta topilma

1. Production source’ni tasdiqlagan so‘nggi deploy SHA joriy `main`dan eski; live server DNS/SSH orqali tekshirilmagan.
2. Gamma’ning 1–5-bosqich PR stack’i ochiq; #76–80 o‘zgarishlari `main`ga kirmagan.
3. Active user-facing theme 6 ta, legacy builder theme 15 ta; yagona registry yo‘q.
4. Design-token schema/parity va to‘liq `get_theme()` API yo‘q.
5. Gamma’ning sakkiz layout’i contract→planner→HTML→PPTX→Mini App zanjirida to‘liq ishlamaydi.
6. Manifest repeat policy uzatiladi, lekin runtime’da enforcement qilinmaydi; ketma-ket takrorlanmaslik kafolati yo‘q.
7. AI bitta structured response va bitta bounded repair ishlatadi; Pydantic, two-stage authoring, source verification yo‘q.
8. Real image search/fetch/embed yo‘q; image-led layout’larda placeholder ishlatiladi.
9. Mini App preview — template sample, presentation editor emas; user theme/layout/edit state saqlanmaydi.
10. PPTX editable object ishlatadi, ammo chart native chart emas; HTML/theme parity va target Office visual smoke test yetishmaydi.

## 14. Eng ustuvor 10 ta tavsiya

1. **0-bosqich release gate:** Alwaysdata SSH/DNS/account access’ni tiklab, live SHA + backup + health/Mini App smoke test’ni dalillash.
2. Mavjud catalog’ni template/theme/layout identity’ning yagona manbasi sifatida belgilab, versioned normalized schema tasdiqlash.
3. Oltita active theme uchun regression qilmaydigan parity testlar qo‘shish; yangi theme’dan oldin token schema/contrast/font fallback’ni aniqlash.
4. Gamma’ning sakkiz layout’ini joriy archetype’lar bilan aniq bog‘lash; unsupported holatni template resolver’da fail-closed qilish.
5. `repeat_policy`’ni selected plan’da amalda bajarish va consecutive/max-per-deck/property testlar yozish.
6. Contract character/capacity natijasini repair/reject/accept policy bilan uyg‘unlashtirish; `report` overflow’ni sifatli natija deb ko‘rsatmaslik.
7. Browser preview va PPTX renderer’ni bitta normalized slide model hamda token/layout data’ga bog‘lash.
8. Avval non-persistent preview/edit prototype bilan cheklanish; edit state API/storage/owner access/retention qarorisiz user data saqlamaslik.
9. Real image ingestion’ni source license, outbound URL/SSRF guard, byte/pixel limits, caching/privacy va no-image fallback testlari bilan alohida milestone qilish.
10. Native PPTX interoperability, 10/15/25 slide, max content, theme/layout cross-product va memory/size’ni benchmark qilish; dalilsiz RAM/file-size target e’lon qilmaslik.

## 15. Tavsiya etilayotgan 12 qatlamli arxitektura

```text
Gemini provider
  -> AI payload
  -> Content Contract / normalization
  -> semantic Layout Planner
  -> versioned Template Catalog (layout ID, regions, capacity, policy)
  -> Theme resolver (catalog theme ID, tokens)
  -> HTML/CSS renderer -> Mini App preview/editor
  -> Native PPTX renderer
       ↑ optional, guarded Asset/Image Manager
  -> Quality Validator
  -> order/job storage (existing SQLite)
  -> Telegram delivery
```

| Qatlam | Fayl/vazifa, kirish → chiqish | Xavfsizlik va kerakli test |
|---|---|---|
| Theme system | `src/templates/builtin.py` / catalog orqali versioned palette → canonical token object | ID validation, CSS/PPTX parity, contrast, legacy mapping. |
| Layout registry | `src/templates/catalog.py` archetype/layout ID, region, capacity, policy → compatible layout | Stable IDs, unknown layout reject, schema/lifecycle tests. |
| AI architect/provider | `main_bot.py`, `src/ai/provider.py`; prompt + topic → candidate JSON | Timeout, bounded response, no secret logging, fixture/provider failure tests. |
| Content Contract | `src/ai/content_contract.py`; raw JSON → normalized 10–25 slide DTO | Field/budget/shape/URL size bounds, invalid repair and reject tests. |
| Universal planner | `universal_layout_engine.py`; normalized slides + manifest → plan | Deterministic fit, repeat enforcement, unsupported-data fallback tests. |
| Template Catalog | `src/templates/catalog.py`, `src/templates/builtin.py`; admin lifecycle → active versioned manifest | Existing lifecycle/access controls preserve, pinned order snapshot requirement is decision-gated. |
| HTML/CSS renderer | `src/templates/slide_renderer.py`, `New dizayn/src/static/css/`; model + theme/layout → preview markup | Escape all AI/user text, semantics, mobile/overflow visual tests. |
| Mini App editor | `New dizayn/src/static/js/slide-preview.js`, bridge, `miniapp_routes.py`; selected presentation → preview edits | Telegram auth, CSRF/origin policy, unsaved-state UX; persistence scope gate. |
| Native PPTX renderer | `src/export/pptx_native.py`; same model/theme/layout → 16:9 PPTX bytes | ZIP validity, shape/text bounds, native object count, interop smoke, size/RAM benchmark. |
| Asset/Image Manager | Image feature tasdiqlansagina yangi `src/assets/`; approved descriptor → bounded bytes | SSRF denylist, HTTPS/provider allowlist, license/provenance, decompression/pixel/size limits, cache expiry. |
| Storage | `src/jobs/queue.py`, `src/billing/wallet.py`, SQLite; order/job/ledger → durable status | Mavjud transaction/idempotency/backup; user project persistence uchun schema/retention qarori kerak. |
| Quality Validator | `quality_engine.py` va export checks; plan/deck → errors/warnings | Muvaffaqiyatni soxta ko‘rsatmaslik; overflow, bounds, 10/15/25 slayd va rendering testlari. |
| Test/release layer | `tests/`, `.github/workflows/tests.yml`, `deploy.yml` | Unit + integration + visual/interop; backup, WSGI, smoke; dalilsiz production claim qilmaslik. |

Mini App foydalanuvchisi o‘zgartirgan theme/layout/content preview normalized model’idagi state bo‘ladi; export ayni state/version’ni tekshirib PPTX renderer’ga uzatadi. Joriy pipeline’da editor state yo‘q, shuning uchun avval contract va product UX qarori kerak.

## 16. Keyingi bosqichlar va bog‘liqlik

```text
0 audit/release evidence
  -> 1 theme + catalog tokens
  -> 2 contract + planner/repeat/capacity
  -> 3 HTML preview/editor + edit-state decision
  -> 4 PPTX parity + quality/interop
  -> 5 production optimization/release gate
```

Fayllar, xatarlar, testlar, acceptance va PR rejasi: [`GAMMA_IMPLEMENTATION_ROADMAP.md`](GAMMA_IMPLEMENTATION_ROADMAP.md). Bu audit tavsiyasi; 0-bosqich tugagandan keyin ham foydalanuvchining aniq ruxsatisiz 1-bosqich **boshlanmaydi**.

## 17. Ochiq xatarlar va acceptance checklist

- [x] `main` HEAD va repository tree (audit-time snapshot) qayd etildi.
- [x] So‘nggi 15 commit, open PR va tegishli merged PR’lar tekshirildi.
- [x] Branch count, ochiq Gamma chain va legacy chain xatarlari qayd etildi.
- [x] Backend, AI, catalog, frontend, PPTX va SQLite flow hujjatlashtirildi.
- [x] 222 test, compile va JS syntax check real bajarildi.
- [x] CI/deploy trigger va so‘nggi 15 run qayd etildi.
- [x] Source code/dependency o‘zgartirilmadi; production action bajarilmadi.
- [x] Gamma roadmap joriy cheklovlarga moslandi.
- [ ] Production server SHA, `.env` mavjudligi (qiymatlarsiz), webhook, WSGI/runtime va live order smoke’ni tasdiqlash — DNS/SSH blocker.
- [ ] Production backup restoreability, storage/quota va runtime log’larni tasdiqlash — access blocker.
- [ ] Theme/layout visual regression va PowerPoint/LibreOffice/Google Slides interoperability test — test harness/production sample yo‘q.
- [ ] Audit docs PR merge bo‘lishi — hali merge qilinmagan.

**0-bosqich xulosasi:** source/documentation auditi tugadi; production verification imkoni bo‘lmagani sabab prompt talabiga ko‘ra 0-bosqichni 100% tugallangan deb belgilab bo‘lmaydi. Deploy qilinmadi. 1-bosqich boshlanmadi.
