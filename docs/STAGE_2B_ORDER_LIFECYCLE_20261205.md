# Tez Slayd — 2-bosqich 2B: order lifecycle va generation recovery

- Sana: 2026-12-05
- Repository: `Ergashev-sh/Tez-slayd`
- PR: [#73 — harden order lifecycle and generation recovery](https://github.com/Ergashev-sh/Tez-slayd/pull/73)
- Merge commit: `b42c027425da3054d3c12bee1dc1b47ec0db0f6f`
- CI: [run #47540551992](https://github.com/Ergashev-sh/Tez-slayd/actions/runs/47540551992) — success, 195/195 tests

## Bajarilgan ishlar

1. Generation queue lease 180 soniya bo‘lib qoldi, lekin endi worker har 45 soniyada lease’ni yangilaydi.
2. `attempts` qiymati fencing token sifatida ishlatiladi: eski worker yangi attempt’ni complete/fail qila olmaydi. Lease yo‘qolsa generation task bekor qilinadi.
3. Order status transition qoidalari qo‘shildi: `queued → processing → sent`, retry uchun `processing → queued`, failure uchun `queued/processing → failed`. Terminal status qayta ochilmaydi.
4. `miniapp_order_events` append-only tarix jadvali qo‘shildi. Har bir status o‘zgarishi sabab va timestamp bilan yoziladi.
5. `_fail_and_refund()` refund ledger entry va `failed` transition’ni bir transaction’da bajaradi; takroriy chaqiruv ikkinchi refund bermaydi.
6. `/api/wallet/history` va `/api/presentation/orders` faqat initData orqali aniqlangan foydalanuvchining o‘z yozuvlarini qaytaradi. Order status API status event tarixini ham beradi.
7. `/api/presentation/create` idempotency key va request fingerprint talab qiladi. Takroriy ayni so‘rov mavjud order’ni qaytaradi; boshqa payload bilan key qayta ishlatilsa 409 qaytaradi.
8. Balans yetarli emasligi order insert’dan oldin tekshiriladi. Oldingi kodda 402 qaytgan bo‘lsa ham unpaid queued order qolishi mumkin edi; bu yo‘l bartaraf etildi.
9. Mini App buyurtma yuborishi `Telegram.WebApp.sendData` o‘rniga authenticated `/api/presentation/create` API’ga o‘tkazildi. Narx server config’dan olinadi va UI 10–25 slaydni qo‘llaydi.
10. `wallet.ensure_wallet_schema()` dan keyingi nested `BEGIN IMMEDIATE` chaqiruvlari topilib tuzatildi; top-up, receipt, admin review va refund yo‘llari mavjud transaction’ni hurmat qiladi.

## O‘zgargan asosiy fayllar

- `src/jobs/queue.py`
- `webhook_app.py`
- `miniapp_routes.py`
- `miniapp_only_router.py`
- `src/static/js/slide-preview.js`
- `src/templates/preview.html`
- `tests/test_generation_queue.py`
- `tests/test_order_lifecycle.py`
- `tests/test_template_admin_routes.py`

## Tekshiruv

- JavaScript syntax — success
- Python compile — success
- Unit/integration suite — 195/195 success
- Test DB’da unpaid order qoldirmaslik, repeated idempotent order, key misuse, private history, stale worker fencing, lease renewal va exactly-once refund sinovdan o‘tdi.

## Production release gate

Bu PR production DB yoki haqiqiy balansga tegmadi. Alwaysdata SSH hali `This account is currently not available` qaytargani sabab deploy, live `/health`, Telegram webhook va real order E2E tasdiqlanmagan.

## Qabul holati

**2B kod qismi yakunlandi.** PR #73 `main`ga squash merge qilindi. Production E2E alohida release gate bo‘lib qoladi.