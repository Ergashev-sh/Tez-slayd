# Tez Slayd — 1-bosqich integratsiya hisoboti

- Sana: 2026-12-05
- Branch: `stage-1/shared-dispatcher-fsm-20261205`
- Base: `74e4891258eadc3a7b24fba31d1e5c1582593778`
- Maqsad: Telegram runtime, dispatcher, router va FSM saqlash yo‘lini birxillashtirish.

## Audit natijasi

1. Canonical production yo‘li `wsgi.py → webhook_app.py`; Mini App route’lari shu Flask app’ga ulanadi.
2. Production dispatcher faqat `miniapp_only_router` router’ini ro‘yxatdan o‘tkazadi.
3. Local polling ham Mini App-only router’dan foydalanadi va production’da guard bilan bloklangan.
4. Eski parallel `src.main`, `src.generator`, `src.database` prototype modullari olib tashlangan; canonical runtime regression testi buni tekshiradi.
5. Production avval `SQLiteStorage`, local polling esa `MemoryStorage` ishlatgan. Bu ikki yo‘lning FSM xulqi farq qilgan.

## Ushbu branch’da bajarilgan o‘zgarishlar

- `main_bot.create_dispatcher()` yagona dispatcher factory sifatida qo‘shildi.
- Factory yagona `miniapp_only_router` va `SQLiteStorage(_db_connection)` ni ro‘yxatdan o‘tkazadi.
- `webhook_app.py` endi dispatcher/router/FSM’ni mustaqil yig‘maydi; factory’ni chaqiradi.
- Local `run_bot()` ham shu factory’dan foydalanadi.
- Local rejimdagi `MemoryStorage` importi va ishlatilishi olib tashlandi.
- `tests/test_canonical_runtime.py` dispatcher factory’ni tekshiradigan regression test bilan kengaytirildi.
- Yakuniy texnik topshiriqdagi 1-bosqich bandlari joriy arxitekturaga mos ravishda yangilandi.

## Xavfsizlik va data integrity

- Production polling default holatda bloklangan.
- Wallet schema migration eski balansni `opening_balance` ledger yozuvi sifatida bir marta saqlaydi.
- Webhook queue migration eski queue jadvalini backup nomi bilan saqlaydi.
- Production DB yoki server fayllariga ushbu branch’dan hech qanday bevosita o‘zgartirish kiritilmadi.
- Secret qiymatlar kod, test yoki hujjatga yozilmadi.

## Tekshiruvlar

CI run #47538351363 da compile bosqichi muvaffaqiyatli bo‘ldi, lekin eski `test_miniapp_only_entrypoint.py` assertion’i router ro‘yxatdan o‘tishini `run_bot()` ichidan qidirgani uchun 1 ta test yiqildi. Assertion yangi `create_dispatcher()` contract’iga moslandi. Tuzatilgan branch CI run #47538437934 da JavaScript syntax, Python compileall va **180/180 unit test** muvaffaqiyatli o‘tdi. Asosiy tegishli testlar:
- `tests/test_canonical_runtime.py`
- `tests/test_polling_guard.py`
- `tests/test_webhook_startup_guard.py`
- `tests/test_fsm_storage.py`
- `tests/test_wallet.py`
- `tests/test_generation_queue.py`

## Ochiq release gate

- Alwaysdata SSH login blokatori sabab live WSGI import, production backup/restore va Telegram E2E ushbu bosqichda bajarilmadi.
- CI success production deployment yoki Telegram real ishlashini isbotlamaydi.

## Qabul holati

**1-bosqich kod integratsiyasi yakunlandi.** CI run #47538437934 — success, 180/180 test; PR #71 main’ga birlashtirildi. Live Telegram E2E, backup/restore va Alwaysdata deploy alohida production release gate bo‘lib qoladi.
