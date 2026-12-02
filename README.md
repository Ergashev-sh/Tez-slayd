# Tez Slayd 🇺🇿

**Talabalar uchun sun’iy intellekt yordamida PowerPoint taqdimotlarini yaratish loyihasi.**

Tez Slayd — talabalarga taqdimot tayyorlash jarayonini yengillashtirish uchun ishlab chiqilayotgan mustaqil loyiha. Uning asosiy maqsadi — mavzuni kiritishdan boshlab mazmunni shakllantirish va tahrirlash mumkin bo‘lgan PowerPoint faylini olishgacha bo‘lgan jarayonni imkon qadar sodda qilish.

> **Loyiha holati: faol ishlab chiqilmoqda.** Repozitoriyda ishlaydigan dasturiy qismlar bilan birga tajribalar, ishlab chiqilayotgan yo‘nalishlar va kelajak rejalari ham mavjud. README’da keltirilgan barcha imkoniyatlar hozir ishlab turgan tayyor mahsulot deb tushunilmasligi kerak.

---

## Mundarija

- [Loyiha haqida](#-loyiha-haqida)
- [Hozirgi holat](#-hozirgi-holat)
- [Loyiha maqsadi](#-loyiha-maqsadi)
- [Texnologiyalar](#-texnologiyalar)
- [Ishlash tamoyili](#-ishlash-tamoyili)
- [O‘rnatish va ishga tushirish](#-ornatish-va-ishga-tushirish)
- [Muhit sozlamalari](#-muhit-sozlamalari)
- [Xavfsizlik](#-xavfsizlik)
- [Rivojlanish rejasi](#-rivojlanish-rejasi)
- [Hissa qo‘shish](#-hissa-qoshish)
- [Litsenziya](#-litsenziya)
- [Aloqa](#-aloqa)

## 📌 Loyiha haqida

Talabalar uchun taqdimot tayyorlash ko‘pincha bir nechta alohida ishni talab qiladi: mavzuga oid ma’lumotlarni izlash, ularni mantiqiy tartibga solish, slaydlar mazmunini yozish va yakuniy dizaynni tayyorlash.

Tez Slayd ushbu jarayonning ayrim bosqichlarini sun’iy intellekt va avtomatlashtirish yordamida yengillashtirishga qaratilgan. Loyiha, avvalo, o‘zbek tilida taqdimot tayyorlaydigan talabalar ehtiyojini hisobga oladi.

Tez Slayd O‘zbekistonda mustaqil ravishda ishlab chiqilmoqda. 🇺🇿

## ✅ Hozirgi holat

Quyidagi jadval repozitoriydagi hozir tekshirilgan kodga asoslanadi. Bu holat ishlab chiqarish muhitida xizmat uzluksiz ishlashini yoki barcha foydalanuvchilar uchun ochiqligini anglatmaydi.

| Qism | Holati | Izoh |
|---|---|---|
| Telegram botning asosiy buyruqlari | Mavjud | `/start`, `/help`, `/create` |
| Mavzu va slayd sonini qabul qilish | Mavjud | Bot foydalanuvchidan mavzu va slayd sonini oladi |
| AI orqali taqdimot mazmunini yaratish | Mavjud kod | Google Gemini integratsiyasi mavjud |
| PowerPoint faylini yaratish | Mavjud kod | `.pptx` fayli shakllantiriladi |
| Matn sig‘imini tekshirish | Mavjud kod | Slayddagi matn joylashuvi uchun sifat tekshiruvi bor |
| SQLite ma’lumotlar bazasi | Mavjud kod | Foydalanuvchilar va to‘lov yozuvlari saqlanadi |
| Chekni administratorga yuborish | Mavjud kod | To‘lovni qo‘lda tekshirish oqimi mavjud |
| Telegram Mini App | Ishlab chiqish jarayonida | To‘liq va barqaror holati kafolatlanmaydi |
| Shablonlar kutubxonasi | Rejada | PowerPoint shablonlarini tahlil qilish va qayta ishlatish |
| PDF eksporti | Rejada | Alohida eksport jarayoni ishlab chiqilishi kerak |

**Muhim:** asosiy bot kodi hozircha polling usulidan foydalanadi. Uni webhook rejimidagi server bilan bir vaqtda ishga tushirish Telegram yangilanishlari bo‘yicha ziddiyat keltirib chiqarishi mumkin. Ishlab chiqarish serveriga joylashtirishdan oldin amaldagi ishga tushirish konfiguratsiyasini tekshiring.

## 🎯 Loyiha maqsadi

Tez Slaydning uzoq muddatli maqsadi — mavzudan tayyor taqdimotgacha bo‘lgan jarayonni yagona va qulay tizimga birlashtirish.

Asosiy yo‘nalishlar:

1. **Mazmun yaratish** — mavzu asosida reja va slaydlar uchun izchil matn tayyorlash.
2. **Taqdimot yaratish** — mazmunni tahrirlash mumkin bo‘lgan PowerPoint formatiga joylashtirish.
3. **Dizayn** — mavzuga mos vizual uslublar va shablonlardan foydalanish.
4. **Foydalanish qulayligi** — Telegram bot va Mini App orqali sodda boshqaruv.
5. **Sifat nazorati** — matn sig‘imi, slayd chegaralari va eksport natijasini tekshirish.

## 🧰 Texnologiyalar

Repozitoriydagi asosiy bot kodi va bog‘liqliklarida quyidagi texnologiyalar ishlatiladi:

- **Python** — asosiy dasturlash tili;
- **aiogram 3** — Telegram bot bilan ishlash;
- **Google Gemini API** — taqdimot mazmunini yaratish;
- **python-pptx** — PowerPoint fayllarini yaratish va tahrirlash;
- **Flask** — veb-server qismlari uchun bog‘liqlik;
- **SQLite** — ma’lumotlarni saqlash;
- **Pillow** — tasvirlar bilan ishlash;
- **python-dotenv** — muhit o‘zgaruvchilarini yuklash.

## 🔄 Ishlash tamoyili

Hozirgi asosiy bot oqimi quyidagicha:

1. Foydalanuvchi botni ochadi va `/create` buyrug‘ini yuboradi.
2. Taqdimot mavzusini kiritadi.
3. Taklif qilingan variantlardan slaydlar sonini tanlaydi.
4. Bot to‘lov ma’lumotlarini ko‘rsatadi.
5. Foydalanuvchi to‘lov chekini yuboradi.
6. Administrator chekni tekshiradi va tasdiqlaydi yoki rad etadi.
7. Tasdiqlangan buyurtma uchun Gemini yordamida mazmun yaratiladi.
8. Dastur PowerPoint faylini tayyorlab, foydalanuvchiga yuboradi.

Jarayonning ayrim qismlari va serverga joylashtirish konfiguratsiyasi hali takomillashtirilmoqda. Shu sababli bu ro‘yxat xizmatning doimiy ishlash kafolati emas.

## 💻 O‘rnatish va ishga tushirish

### Talablar

- Python 3.10 yoki undan yuqori versiya;
- Telegram bot tokeni;
- Google Gemini API kaliti;
- Administratorning Telegram ID raqami.

### 1. Repozitoriyni yuklab olish

```bash
git clone https://github.com/Ergashev-sh/Tez-slayd.git
cd Tez-slayd
```

### 2. Virtual muhit yaratish

```bash
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\Activate.ps1
```

Linux yoki macOS:

```bash
source .venv/bin/activate
```

### 3. Kutubxonalarni o‘rnatish

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Muhit faylini tayyorlash

Loyiha ildizida `.env` nomli fayl yarating va kerakli qiymatlarni kiriting. Namunaviy nomlar [.env.example](.env.example) faylida ko‘rsatilgan.

### 5. Botni ishga tushirish

Hozirgi asosiy mustaqil bot kirish nuqtasi:

```bash
python main_bot.py
```

**Eslatma:** repozitoriyda bir nechta ishlab chiqish bosqichlariga oid kodlar bo‘lishi mumkin. Yuqoridagi buyruq aynan `main_bot.py` faylidagi polling botini ishga tushiradi. Serverga joylashtirishdan oldin konfiguratsiyani va kerakli muhit o‘zgaruvchilarini tekshiring.

## ⚙️ Muhit sozlamalari

Quyidagi qiymatlar maxfiy yoki muhitga bog‘liq sozlamalardir:

| O‘zgaruvchi | Vazifasi |
|---|---|
| `BOT_TOKEN` | Telegram bot tokeni |
| `ADMIN_ID` | Administratorning Telegram ID raqami |
| `GEMINI_API_KEY` | Google Gemini API kaliti |
| `CARD_NUMBER` | To‘lov uchun karta raqami (joriy bot kodida ishlatiladi) |
| `CARD_HOLDER` | Karta egasining ismi (joriy bot kodida ishlatiladi) |
| `DATABASE_PATH` | SQLite bazasi faylining yo‘li |
| `LOG_LEVEL` | Log yozuvlari darajasi |
| `APP_ENV` | Ilova muhiti |

Hech qachon haqiqiy token, API kaliti, karta ma’lumoti yoki parolni GitHub’ga joylamang. O‘z sozlamalaringizni faqat mahalliy `.env` faylida yoki xavfsiz muhit o‘zgaruvchilarida saqlang.

## 🔐 Xavfsizlik

Xavfsizlik bo‘yicha quyidagi qoidalarga amal qiling:

- `.env` faylini repozitoriyga yuklamang.
- Telegram bot tokeni va API kalitlarini hech kimga oshkor qilmang.
- Ochiq repozitoriydagi kodni ishga tushirishdan oldin tekshiring.
- Ishlab chiqarish muhitida foydalanishdan oldin autentifikatsiya, ruxsatlar, to‘lov oqimi va ma’lumotlarni saqlash mexanizmlarini sinovdan o‘tkazing.
- Xavfsizlik muammosini topgan bo‘lsangiz, maxfiy ma’lumotlarni Issue yoki ochiq muhokamada e’lon qilmang; loyiha muallifi bilan bevosita bog‘laning.

## 🗺️ Rivojlanish rejasi

Quyidagi bandlar loyiha yo‘nalishini ko‘rsatadi. Ular bajarilgan funksiyalar ro‘yxati emas.

- [ ] Bot va server arxitekturasini yagona, aniq ishga tushirish tartibiga keltirish
- [ ] Webhook rejimini to‘liq sinash va barqarorlashtirish
- [ ] Taqdimot yaratish jarayoniga avtomatik testlar qo‘shish
- [ ] PowerPoint eksporti sifatini yaxshilash
- [ ] PDF eksportini ishlab chiqish va tekshirish
- [ ] HTML/CSS asosidagi dizaynlar tizimini rivojlantirish
- [ ] PowerPoint shablonlarini tahlil qilish mexanizmini yaratish
- [ ] Telegram Mini App interfeysini yakunlash
- [ ] Xatolarni qayta ishlash va qayta urinish mexanizmlarini yaxshilash
- [ ] Hujjatlar va hissa qo‘shish yo‘riqnomasini kengaytirish

## 🤝 Hissa qo‘shish

Tez Slaydni yaxshilash bo‘yicha takliflar va texnik hissalar mamnuniyat bilan qabul qilinadi.

1. Repozitoriydagi kod va hujjatlar bilan tanishing.
2. Katta o‘zgarishdan oldin [Issue](https://github.com/Ergashev-sh/Tez-slayd/issues) ochib, taklifingizni muhokama qiling.
3. O‘zgarishlarni alohida branch’da bajaring.
4. Imkon qadar testlar va o‘zgarish tavsifini qo‘shing.
5. Pull Request yuboring.

Har bir taklif ko‘rib chiqilishi mumkin, ammo qabul qilinishi yoki ma’lum muddatda birlashtirilishi kafolatlanmaydi.

## 📄 Litsenziya

Ushbu loyiha [MIT litsenziyasi](LICENSE) asosida tarqatiladi. Litsenziya shartlariga muvofiq, dasturiy koddan foydalanish, nusxa ko‘chirish, o‘zgartirish, birlashtirish, nashr etish, tarqatish, sublicenziyalash va sotish mumkin. Bunda mualliflik huquqi va litsenziya matni nusxalarda saqlanishi shart.

Uchinchi tomon kutubxonalari, shriftlar, rasmlar, shablonlar va boshqa tashqi materiallar o‘z litsenziya shartlariga ega bo‘lishi mumkin. MIT litsenziyasi bunday materiallarga avtomatik ravishda tatbiq etilmaydi.

## 📬 Aloqa

- **GitHub profili:** [Ergashev-sh](https://github.com/Ergashev-sh)
- **Loyiha repozitoriysi:** [Tez-slayd](https://github.com/Ergashev-sh/Tez-slayd)
- **Telegram bot:** [@TezSlayd_roBot](https://t.me/TezSlayd_roBot)
- **Xatolar va takliflar:** [GitHub Issues](https://github.com/Ergashev-sh/Tez-slayd/issues)

---

<div align="center">

**Tez Slayd — g‘oyadan taqdimotgacha.**

*O‘zbek talabalari uchun, O‘zbekistonda ishlab chiqilmoqda.* 🇺🇿

</div>
