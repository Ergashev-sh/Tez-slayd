# Tez Slayd — 2-bosqich 2C: concurrency va wallet monitoring

- Sana: 2026-12-05
- Repository: `Ergashev-sh/Tez-slayd`
- PR: [#74 — monitor wallet integrity and verify concurrent billing](https://github.com/Ergashev-sh/Tez-slayd/pull/74)
- Merge commit: `4fb6b255375b71a6c71c31f7ee9cc052ee645bc3`
- CI: [run #47540873098](https://github.com/Ergashev-sh/Tez-slayd/actions/runs/47540873098) — success, 199/199 tests

## Bajarilgan ishlar

1. Parallel Mini App order submit sinovi: turli idempotency key bilan bir vaqtda kelgan ikki so‘rovdan faqat bittasi order/debit/job yaratadi; ikkinchisi active-order conflict oladi.
2. Parallel manual payment approval sinovi: bir payment uchun ikki admin approval urinishidan faqat bittasi `approved` va bitta wallet credit yaratadi; ikkinchisi `already_reviewed` oladi.
3. Admin-only `GET /api/admin/wallet/reconciliation` endpoint qo‘shildi. U `users.balance_uzs` snapshot’i va wallet ledger yig‘indisi farqini ko‘rsatadi.
4. Admin dashboard `wallet_reconciliation_issues` hisoblagichini qaytaradi.
5. Reconciliation read-only: tizim foydalanuvchi balansini avtomatik tuzatmaydi; mismatch admin tekshiruvi uchun ko‘rsatiladi.
6. `post_wallet_entry()` idempotency key’ni to‘liq biznes identifikatori bilan tekshiradi: user, summa, yo‘nalish, reason, reference type/id va actor. Boshqa transaction uchun kalit qayta ishlatilsa ValueError.

## O‘zgargan asosiy fayllar

- `miniapp_routes.py`
- `src/billing/wallet.py`
- `tests/test_template_admin_routes.py`
- `tests/test_wallet.py`

## Tekshiruv

- Mini App JavaScript syntax — success
- Python compile — success
- Unit/integration suite — 199/199 success
- Concurrent order, concurrent top-up approval, wallet reconciliation admin API va full idempotency identity testlari o‘tdi.

## Production release gate

Testlar faqat vaqtinchalik SQLite DB va test foydalanuvchilarida bajarildi. Production DB, haqiqiy foydalanuvchi balansi yoki haqiqiy to‘lov ishlatilmadi. Alwaysdata SSH blokatori sabab deploy va live E2E hali bajarilmadi.

## Qabul holati

**2C kod va test qismi yakunlandi.** PR #74 `main`ga squash merge qilindi. 2-bosqichning kod/CI acceptance mezonlari bajarildi; production deploy/live E2E mustaqil release gate bo‘lib qoladi.