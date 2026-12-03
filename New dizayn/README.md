# Tez Slayd — Telegram Mini App

Tez Slayd Mini App foydalanuvchiga Telegram ichida taqdimot mavzusini kiritish, dizayn va slayd sonini tanlash, balansni tekshirish hamda haqiqiy PPTX buyurtmasini yuborish imkonini beradi.

## Dizayn fayllari

- `src/templates/preview.html` — Mini App sahifasi.
- `src/static/css/miniapp.css` — asosiy dizayn tizimi.
- `src/static/css/slide-themes.css` — dizayn kartalari va preview.
- `src/static/css/slide-renderer.css` — 16:9 HTML slaydlar uchun alohida print/render uslublari; Mini App interfeys CSS’iga aralashmaydi.
- `src/static/js/slide-preview.js` — wizard, dizayn tanlash va navigatsiya.
- `src/static/js/miniapp-bridge.js` — Telegram sessiyasi, haqiqiy balans va server buyurtmalari.

## Foydalanuvchi oqimi

1. Foydalanuvchi Telegram bot ichidan Mini App'ni ochadi.
2. Telegram `initData` imzosi serverda tekshiriladi.
3. Foydalanuvchi mavzu, dizayn va 10–25 slayd oralig‘idagi sonni tanlaydi.
4. Server narxni o‘zi hisoblaydi: 10 slayd — 4 000 so‘m, har qo‘shimcha slayd — 500 so‘m.
5. Yetarli balans bo‘lsa, mablag‘ tranzaksiya ichida bir marta yechiladi va buyurtma yaratiladi.
6. Gemini mazmunni yaratadi, PowerPoint fayli quriladi va Telegram chatga yuboriladi.
7. Generatsiya xatosida buyurtma xato holatiga o‘tadi va yechilgan summa balansga bir marta qaytariladi.

Tanlangan dizayn PPTX rang aksentini belgilaydi. Taqdimot 16:9 formatda yaratiladi.

## Balansni to‘ldirish

1. Mini App ichidagi Balans sahifasidan **Balansni to‘ldirish** tugmasi bosiladi.
2. Bot kamida 5 000 so‘m miqdorni so‘raydi va sozlangan karta rekvizitlarini ko‘rsatadi.
3. Foydalanuvchi to‘lov chekini rasm ko‘rinishida yuboradi.
4. Bot chekni adminlarga tasdiqlash uchun yuboradi.
5. Admin tasdiqlasa balans oshiriladi; rad etsa balans o‘zgarmaydi.

Karta rekvizitlari `.env` ichidagi `CARD_NUMBER` va `CARD_HOLDER` qiymatlaridan olinadi. Ular sozlanmagan bo‘lsa, bot placeholder karta ko‘rsatmaydi.

## HTML/CSS slayd rendereri

`src/templates/slide_renderer.py` 10–25 slaydli HTML hujjatni yaratadi. U Mini App’dagi mavjud 6 ta dizayn ID’sini qabul qiladi va layout planner metadata’sidan foydalanadi. Hozircha renderer alohida modul sifatida mavjud; u buyurtma generatoriga ulanmagan va PPTX/PDF eksportni yoqmaydi.

## API

Barcha foydalanuvchi API so‘rovlari `X-Telegram-Init-Data` sarlavhasi bilan yuboriladi.

- `GET /api/miniapp/me` — profil, haqiqiy balans va blok holati.
- `POST /api/presentation/create` — balansdan haqiqiy buyurtma yaratish.
- `GET /api/presentation/status/{order_id}` — buyurtma holatini tekshirish.
- `GET /api/admin/me` — admin huquqini tekshirish.

Buyurtmalar `miniapp_orders` jadvalida saqlanadi. Balans uchun mavjud `users.balance_uzs` ustuni ishlatiladi. Balans to‘ldirish so‘rovlari `miniapp_topups` jadvalida saqlanadi. Mavjud foydalanuvchilar, balanslar va tarixiy buyurtmalar o‘chirilmaydi.

## Xavfsizlik va cheklovlar

- Narx brauzerdan qabul qilinmaydi, serverda qayta hisoblanadi.
- Telegram sessiyasi serverda HMAC orqali tekshiriladi.
- Foydalanuvchi faqat o‘z buyurtmasi holatini ko‘ra oladi.
- Bir foydalanuvchiga bir vaqtning o‘zida faqat bitta faol generatsiya ruxsat etiladi.
- Admin panelining demo boshqaruv tugmalari hozircha o‘chirib qo‘yilgan; admin to‘lov cheklarini botdagi tasdiqlash tugmalari orqali ko‘rib chiqadi.
- Telegram webhook rejimi saqlanadi; production serverda polling jarayoni ishga tushirilmaydi.

## Lokal ko‘rish

Loyihada build tizimi yo‘q. Statik fayllarni lokal ko‘rish uchun:

```bash
cd "New dizayn/src"
python -m http.server 4173
```

Telegram autentifikatsiyasi va buyurtma APIlari faqat backend bilan ishlaydi; oddiy lokal brauzerda ochish haqiqiy generatsiyani ishga tushirmaydi.
