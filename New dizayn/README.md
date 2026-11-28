# Tez Slayd — Telegram Mini App Frontend

Zamonaviy Premium EdTech / AI SaaS uslubida qayta ishlangan Telegram Mini App interfeysi.

## Fayllar tuzilmasi
- `src/templates/preview.html` — Asosiy Mini App sahifasi (Bosh sahifa, 3 bosqichli Wizard, Shablonlar katalogi, Balans va Tariflar, Admin Boshqaruvi)
- `src/static/css/miniapp.css` — Light/Dark rejimli yagona dizayn tizimi (CSS variables)
- `src/static/css/slide-themes.css` — Shablon kartochkalari va Preview modal uchun slayd mavzulari
- `src/static/js/slide-preview.js` — Wizard, narx hisob-kitobi, % generatsiya jarayoni, Telegram WebApp `sendData` va Admin panel boshqaruvi

## Loyihaning ishchi oqimi

Telegram Mini App quyidagi sahifalardan iborat:

1. **Bosh sahifa** — mavzu kiritiladi, slayd shabloni tanlanadi, slayd soni gorizontal slayder orqali 10–25 oralig‘ida belgilanadi.
2. **Shablonlar** — mavjud taqdimot shablonlari kategoriya bo‘yicha ko‘rsatiladi va preview orqali ko‘riladi.
3. **Balans** — to‘lovlar, oylik obuna tariflari va balans ko‘rsatiladi.
4. **Admin** — Statistika, Narxlar, Obunalar va Foydalanuvchilar alohida tablarda boshqariladi.

## Taqdimot narxlash mantig‘i

- Barcha asosiy taqdimotlarni 10 slaydgacha yaratish narxi: 4000 so‘m.
- 10 slayddan keyingi har bir qo‘shimcha slayd uchun 500 so‘m qo‘shiladi.
- Misol: 15 slayd narxi `4000 + (15 - 10) * 500 = 6500 so‘m`.
- Narxlar Admin → Narxlar bo‘limida bazaviy narx va har qo‘shimcha slayd narxi sifatida sozlanadi.

## Oylik obuna mantig‘i

Obuna 30 kun amal qiladi va taqdimot soni chegarasi bilan birga beriladi.

- Standart, Pro va Maksimal tariflar alohida boshqariladi.
- Har tarif uchun taqdimotlar soni, oy narxi, bitta taqdimotdagi maksimal slaydlar soni va chegirma foizi belgilanadi.
- Obuna limitiga yetmaguncha taqdimotlar obuna limiti hisobidan yaratiladi.
- Taqdimot limiti tugaganda obuna bekor qilinmaydi; qolgan 30 kun muddatida qo‘shimcha taqdimotlar tarifga biriktirilgan chegirmali narxda yaratiladi.
- Muddat tugaganda obuna avtomatik bekor qilinadi.
- Muddat yoki limit tugashi foydalanuvchiga bildirishnoma sifatida qayta ishlanishi kerak.

## Obuna sotib olish oqimi

1. Foydalanuvchi Balans sahifasidagi tarif kartasini bosadi.
2. Tarif haqida modal ochiladi: narx, muddat, taqdimot limiti, maksimal slaydlar soni va limitdan keyingi chegirma ko‘rsatiladi.
3. **Obuna olish** bosilganda `@TezSlayd_roBot` Telegram botiga o‘tadi.
4. Bot karta raqamini ko‘rsatadi va foydalanuvchidan to‘lov cheki yuborishni so‘raydi.
5. Admin to‘lovni tekshirgach obuna faollashtiriladi.
6. 30 kunlik muddat va taqdimot limiti obuna berilgan kundan boshlanadi.

## Admin panel

Admin sahifasi heading ostida tezkor tablarga ega:

- **Statistika** — kunlik slaydlar, daromad, oylik foydalanuvchilar va faol obunalar.
- **Narxlar** — bazaviy va qo‘shimcha slayd narxlari.
- **Obunalar** — tarif narxi, 30 kunlik taqdimot limiti, maksimal slaydlar soni va alohida chegirma foizi.
- **Foydalanuvchilar** — IDlar, aloqa ma’lumotlari, balans, obuna holati va bloklash.

Foydalanuvchi ro‘yxatida obuna belgisi:

- **◆** — faol obuna.
- Foydalanuvchi bloklanmaganida ham obuna ma’lumotlari alohida ko‘rinishi mumkin.
- Ma’lumot tugmasi oddiy ID, Telegram ID, username, telefon, ro‘yxatdan o‘tgan sana, balans va obuna holatini ochadi.

## Foydalanuvchi ma’lumotlari

Har foydalanuvchi ikkita IDga ega bo‘ladi:

- **Oddiy ID** — sayt ichida ishlatiladigan ichki identifikator.
- **Telegram ID** — Telegram foydalanuvchi identifikatori.

Qidiruv oddiy ID, Telegram ID, ism yoki username bo‘yicha ishlashi kerak.

## Lokal ishga tushirish

Loyihada package manager yoki build tizimi yo‘q. Statik fayllarni oddiy HTTP server orqali ochish mumkin:

```bash
cd "tez-slayd-miniapp-frontend"
python -m http.server 4173
```

Keyin brauzerda:

```text
http://127.0.0.1:4173/src/templates/preview.html
```

ochiladi.

## Backend bilan integratsiya nuqtalari

Frontend hozircha demo ma’lumotlar bilan ishlaydi. Backend ulanganda quyidagi APIlar ishlatiladi:

- `GET /api/design-catalog` — shablonlar katalogini qaytaradi.
- `GET /api/admin/me` — Telegram init-data orqali admin huquqini tekshiradi.
- `POST /api/presentations/create` — mavzu, shablon, slayd soni va narx bilan taqdimot yaratishni boshlaydi.
- `GET /api/admin/users` — foydalanuvchilar ro‘yxati va obuna holatini qaytaradi.
- `POST /api/admin/users/{id}/balance` — balansni to‘ldirish yoki ayirish.
- `POST /api/admin/users/{id}/block` — foydalanuvchini bloklash yoki blokdan chiqarish.
- `POST /api/admin/users/{id}/subscription` — obuna tarifini berish, o‘zgartirish yoki bekor qilish.
- `POST /api/admin/subscriptions/plans` — tarif narxlari, taqdimot limiti, maksimal slaydlar va chegirma foizlarini saqlaydi.
- `POST /api/subscriptions/purchase` — obuna sotib olish so‘rovini yaratadi.
- `POST /api/subscriptions/payment-proof` — karta raqami orqali to‘lov cheki/ma’lumotini qayd qiladi.
- `POST /api/admin/subscriptions/approve` — foydalanuvchi to‘lovini tasdiqlab 30 kunlik obunani faollashtiradi.

Har bir API Telegram foydalanuvchi identifikatorini, server tomonida init-data imzosini tekshirishni va admin huquqini serverda tasdiqlashni talab qiladi.

## Telegram Mini App integratsiyasi

Telegram WebApp JavaScript API qayta ulanish orqali ishlatiladi:

- `Telegram.WebApp.ready()` — sahifa tayyorligini bildiradi.
- `Telegram.WebApp.expand()` — Mini App oynasini kengaytiradi.
- `Telegram.WebApp.sendData()` — to‘liq taqdimot yaratish parametrlari botga yuboriladi.
- `openTelegramLink()` — to‘lov, obuna va balans oqimlari uchun bot chatiga o‘tadi.

## Muhim frontend elementlari

- `src/templates/preview.html` — sahifa va modal markup’i.
- `src/static/css/miniapp.css` — umumiy dizayn, admin, balans, slayder va modal stillari.
- `src/static/css/slide-themes.css` — shablon preview mavzulari.
- `src/static/js/slide-preview.js` — barcha demo holat, hisob-kitob, navigatsiya va interaktiv boshqaruv.
