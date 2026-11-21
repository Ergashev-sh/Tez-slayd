# Tez Slayd Bot

Sun’iy intellekt (Google Gemini) yordamida rasmlar va ma’lumotlar bilan boyitilgan professional taqdimotlar (`.pptx`) fayllar tayyorlovchi Telegram bot.

## Imkoniyatlar

- 🎁 **1 ta bepul limit:** Har bir yangi foydalanuvchiga 1 ta bepul taqdimot beriladi.
- 💳 **Tariflar:**
  - Bepul limit tugagach, 1 ta taqdimot — **5 000 so‘m**.
  - Oylik obuna — **20 000 so‘m**. Obuna amal qiladigan bir oy davomida foydalanuvchi **10 ta taqdimot** tayyorlashi mumkin.
- 📊 **PowerPoint (.pptx):** 16:9 formatdagi, foydalanuvchi keyinchalik tahrirlashi mumkin bo‘lgan taqdimot fayli.
- 🖼 **Mavzuga mos rasmlar:** Muqova va har bir slaydga mavzuga mos sifatli rasmlar avtomatik joylashtiriladi.
- 👥 **Referal tizimi:** 3 ta do‘stni taklif qilish orqali bepul limitlar olish imkoniyati.
- ⚙️ **Admin boshqaruvi:** Botni boshqarish uchun administrator paneli.

## Taqdimot yaratish usuli

- Foydalanuvchi botga faqat taqdimot mavzusini matn ko‘rinishida yuboradi.
- Bot mavzu asosida Gemini yordamida taqdimot mazmunini tayyorlaydi.
- PDF, Word va tayyor PowerPoint shablonlarini yuklash imkoniyatlari boshlang‘ich versiyaga kiritilmaydi; ular keyingi bosqichlarda ko‘rib chiqiladi.

## Muhit o‘zgaruvchilari (.env)

Loyihani ishga tushirishdan oldin `.env` faylida quyidagi ma’lumotlar sozlanadi:

- `BOT_TOKEN` — @BotFather orqali olingan Telegram bot tokeni.
- `GEMINI_API_KEY` — Google AI Studio orqali olingan API kaliti.
- `ADMIN_ID` — administratorning Telegram ID raqami.
- `CARD_NUMBER` — to‘lovlarni qabul qilish uchun karta raqami.
