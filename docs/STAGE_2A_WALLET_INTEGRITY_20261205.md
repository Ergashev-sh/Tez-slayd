# Tez Slayd — 2-bosqich 2A: wallet va to‘lov yaxlitligi

- Sana: 2026-12-05
- Repository: `Ergashev-sh/Tez-slayd`
- Base SHA: `5c02c7af5f5f2eb64c360945a1cb473423b1d3cb`
- Branch: `stage-2/wallet-order-integrity-20261205`
- PR: [#72 — harden wallet, receipt and ledger integrity](https://github.com/Ergashev-sh/Tez-slayd/pull/72)
- Merge commit: `568350594a26a1c1b9c216b9c8c55685e077c01b`
- CI: [run #47539077096](https://github.com/Ergashev-sh/Tez-slayd/actions/runs/47539077096) — success

## Audit xulosasi

Loyihada wallet ledger, manual top-up, payment review, order debit/refund va durable generation queue avvaldan mavjud edi. Ularni qayta yozish o‘rniga mavjud transactional contract mustahkamlandi. Order create yo‘li allaqachon `BEGIN IMMEDIATE` bilan transaction ochadi; order refund ham mavjud kodda `BEGIN IMMEDIATE` ishlatadi. Shu sabab bu qismlar keraksiz ravishda qayta yozilmadi.

## Bajarilgan ishlar

1. `attach_receipt()` transaction tashqarisidan chaqirilganda `BEGIN IMMEDIATE` ochadi. Chek ID tekshiruvi va biriktirish bir write-lock ostida bajariladi.
2. `manual_payments.receipt_file_id` va `receipt_file_unique_id` uchun partial unique index qo‘shildi. Mavjud bazada tarixiy duplicate yozuvlar bo‘lsa, migration ularni o‘chirmaydi va index yaratish uchun deployment’ni yiqitmaydi; receipt qo‘shishdagi serializatsiya yangi duplicate’larni oldini oladi.
3. Bo‘sh Telegram `file_id` rad etiladi. Unique constraint bilan to‘qnashuv `duplicate_receipt` natijasiga aylantiriladi.
4. `review_topup()` transaction tashqarisidan chaqirilganda `BEGIN IMMEDIATE` ochadi. Admin tasdig‘i, ledger credit, balance snapshot va audit yozuvi bir transaction’da qoladi.
5. `post_wallet_entry()` transaction tashqarisidan chaqirilganda `BEGIN IMMEDIATE` ochadi. Summa butun musbat integer bo‘lishi, bool qiymat bo‘lmasligi va idempotency key bo‘sh bo‘lmasligi tekshiriladi.
6. `wallet_reconciliation_report()` har bir foydalanuvchining `users.balance_uzs` snapshot’i va immutable ledger yig‘indisi o‘rtasidagi tafovutlarni qaytaradi.
7. Izolyatsiyalangan SQLite testlari receipt index’lari, noto‘g‘ri receipt, idempotency key noto‘g‘ri qayta ishlatilishi va balance drift’ni aniqlash holatlari bilan kengaytirildi.

## O‘zgargan fayllar

- `src/billing/wallet.py`
- `tests/test_wallet.py`

## Tekshiruv

GitHub Actions run #47539077096 muvaffaqiyatli yakunlandi:
- Mini App JavaScript syntax — success
- Python compile — success
- Unit test suite — success

CI natijasi production database, real Telegram payment yoki Alwaysdata deploy’ni tasdiqlamaydi.

## Hali bajariladigan 2-bosqich ishlari

- Order/payment lifecycle’ni yagona status transition qoidalari bilan audit qilish.
- User order history, wallet history va retry API’larini backend/frontend bilan to‘liq moslashtirish.
- Refund reconciliation va failed job recovery’ni end-to-end tekshirish.
- Admin adjustment, payment review va order mutation’lar uchun concurrency/integration test matritsasini kengaytirish.
- Wallet reconciliation’ni admin monitoringga ulash va faqat audit natijasiga qarab xavfsiz tuzatish oqimini belgilash.

## Production release gate

Alwaysdata SSH muammosi va live muhitga mustaqil kirish yo‘qligi sabab production backup/restore, deploy, live `/health`, Telegram webhook va real payment E2E bajarilmadi. Production deploy bajarildi deb hisoblanmaydi.

## Qabul holati

**2-bosqich 2A — kod mustahkamlash qismi yakunlandi.** PR #72 merge qilindi va CI muvaffaqiyatli. Butun 2-bosqich hali yakunlanmagan; yuqoridagi lifecycle/API/integration ishlari ochiq.