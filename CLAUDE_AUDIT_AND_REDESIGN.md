# CLAUDE CODE — TEZ SLAYD BOT: TO‘LIQ AUDIT, XATOLAR TAHLILI VA DIZAYN YANGILASH

> **Vazifa:** Ushbu repozitoriyni shunchaki ko‘zdan kechirma. Loyihani boshidan oxirigacha tekshir, aniqlangan muammolarni tuzat, foydalanuvchi interfeysini professional darajaga olib chiq va o‘zgarishlarni mavjud arxitekturaga xavfsiz integratsiya qil. Faqat tavsiyalar ro‘yxatini yozib to‘xtama — imkon qadar kodning o‘zida tuzatishlarni amalga oshir.

## 1. Loyiha haqida

Bu — Telegram orqali ishlaydigan **Tez Slayd Bot**. Foydalanuvchi taqdimot mavzusini kiritadi, slaydlar sonini tanlaydi, oddiy dizayn yoki administrator yuklagan PowerPoint shablonidan birini tanlaydi, narxni ko‘radi, to‘lov qiladi va tayyor PPTX faylni botdan oladi.

Asosiy texnologiyalar:
- Python, Flask va Telegram bot.
- Telegram Mini App: HTML, CSS, JavaScript.
- PowerPoint/PPTX yaratish.
- SQLite va mavjud ma’lumotlar bazasi.
- Alwaysdata WSGI hosting.
- GitHub Actions orqali kodni serverga sinxronlash.

Asosiy ishchi fayllar (bular bilan cheklanib qolma):
- `bot.py`
- `storage.py`
- `src/webhook_app.py`
- `src/templates/preview.html`
- `src/static/js/slide-preview.js`
- `src/static/css/slide-themes.css`
- `src/templates/pptx_themes.py`
- `wsgi.py`
- `.github/workflows/deploy.yml`

Avval butun repozitoriy tuzilmasini o‘rgan. Fayllarni, bog‘liqliklarni, marshrutlarni, callbacklarni, ma’lumotlar oqimini va mavjud funksiyalarni tushunmasdan katta o‘zgarish kiritma.

## 2. Eng muhim maqsadlar

1. Bot va Mini App’dagi barcha funksiyalarni tekshirish.
2. Ishlamaydigan, chala, noto‘g‘ri yoki bir-biriga mos kelmaydigan qismlarni topish va tuzatish.
3. Dizaynlarni haqiqiy, to‘liq va chiroyli ko‘rsatish.
4. Mini App interfeysini zamonaviy, izchil, qulay va mobil qurilmalarga mos qilish.
5. Slaydlar soni, narx, tanlangan dizayn va yakuniy PPTX o‘rtasidagi moslikni kafolatlash.
6. Mavjud foydalanuvchilar, buyurtmalar va ma’lumotlarni yo‘qotmaslik.
7. Resursi cheklangan Alwaysdata hostingida yengil va barqaror ishlash.

## 3. To‘liq funksional audit

Quyidagi oqimni boshidan oxirigacha tekshir:

1. Foydalanuvchi botni ochadi.
2. Mini App’ga kiradi.
3. Taqdimot mavzusini kiritadi.
4. Slaydlar sonini tanlaydi.
5. Oddiy dizayn yoki PowerPoint shablonini tanlaydi.
6. Dizayn kartalarini ko‘radi va oldindan ko‘rish oynasini ochadi.
7. Ism-familiya va guruh ma’lumotlarini kiritishi mumkin.
8. Narxni ko‘radi va buyurtmani davom ettiradi.
9. To‘lov amalga oshiriladi va server callback orqali tasdiqlanadi.
10. To‘lov tasdiqlangandan keyingina PPTX yaratish boshlanadi.
11. Tayyor fayl foydalanuvchiga yuboriladi.
12. Buyurtma holati va tarixida to‘g‘ri aks etadi.

Har bir bosqichda quyidagilarni tekshir:
- Xatolik va chekka holatlar.
- Bo‘sh yoki noto‘g‘ri qiymatlar.
- Takroriy bosish va takroriy so‘rovlar.
- Telegram WebApp ma’lumotlarini tekshirish.
- Backend validatsiyasi.
- API javoblari va xatolik xabarlari.
- Tugmalar, modal oynalar, navigatsiya va qayta urinish.
- Frontend va backend o‘rtasidagi maydon nomlari hamda qiymatlar mosligi.
- Mobil ekranlarda kesilib qolish, ustma-ust tushish va scroll muammolari.
- Brauzer konsoli va server loglarida yuz berishi mumkin bo‘lgan xatolar.

Faqat mavjud kodga tayangan holda xulosa qil. Ishlamaydigan funksiyani ishlaydi deb ko‘rsatma.

## 4. Dizayn auditi va yangi dizayn konsepsiyasi

Hozirgi dizaynni tanqidiy ko‘rib chiq. Quyidagilarni alohida tekshir:

- Bosh sahifa va Mini App umumiy kompozitsiyasi.
- Dizayn katalogi va kartalar.
- Oddiy dizaynlarning preview oynasi.
- Administrator yuklagan PPTX shablonlarining preview oynasi.
- Slaydlar sonini tanlash.
- Narx ko‘rsatkichlari.
- Ism-familiya va guruh maydonlari.
- Modal oynalar, tugmalar, ikonlar, loader va xabarlar.
- Mobil va desktop ko‘rinishlari.
- Ranglar, shriftlar, radiuslar, soyalar, oraliqlar va vizual ierarxiya.

### Dizayn bo‘yicha talablar

- Professional, zamonaviy va ishonchli ko‘rinish.
- Bir xil vizual til: rang, shrift, radius, tugma va ikon o‘lchamlari izchil bo‘lsin.
- Ortiqcha bezak, keraksiz gradient, kuchli glow va ko‘zni charchatuvchi animatsiyalarni ishlatma.
- Muhim amallar aniq ajralib tursin.
- Mobil ekran birinchi o‘rinda: 320px dan boshlab kichik ekranlarda ham qulay ishlasin.
- Tugmalar bosilishi oson, matnlar o‘qilishi ravshan bo‘lsin.
- Yuklanish, bo‘sh holat, xato va muvaffaqiyat holatlari ham chiroyli ko‘rsatilsin.
- Animatsiyalar yengil bo‘lsin; past quvvatli qurilmalarda interfeysni sekinlashtirmasin.
- Keraksiz yangi kutubxonalar va og‘ir frameworklarni qo‘shma.

### Yangi dizayn g‘oyasi

Amaldagi interfeysni baholab, undan yaxshiroq konsepsiya ishlab chiq. Dizayn katalogini oddiy ro‘yxatga o‘xshatib qo‘yma: foydalanuvchi dizaynni ko‘rishi, farqini anglashi va ishonch bilan tanlashi kerak.

Har bir oddiy dizayn kartasida:
- Haqiqiy 16:9 slayd ko‘rinishidagi miniatura.
- Dizayn nomi.
- Qisqa tavsif yoki uslub belgisi.
- Tanlangan/tanlanmagan holati.

Dizayn preview oynasida:
- Slayd 16:9 nisbatda va imkon qadar katta ko‘rinsin.
- Oldingi/keyingi slayd tugmalari ishlasin.
- Slayd raqami va umumiy soni ko‘rsatilsin.
- Birinchi, reja, kirish, asosiy qism, xulosa, adabiyotlar va rahmat slaydlarining ko‘rinishi alohida tekshirilsin.
- Klaviaturadagi chap/o‘ng tugmalar bilan ham o‘tish mumkin bo‘lsin (desktopda).
- Mobil qurilmada swipe yoki qulay navigatsiya ishlasin.
- Preview oynasidan dizaynni tanlash oson bo‘lsin.

**MUHIM:** Soxta preview yasama. Kartadagi miniatura va preview dizaynning haqiqiy ranglari, tipografiyasi, joylashuvi va slayd tuzilishini aks ettirsin. HTML preview va yakuniy PPTX imkon qadar bir xil ko‘rinsin. Agar yuklangan PPTX shablonida faqat bitta preview rasmi mavjud bo‘lsa, uni ko‘p slaydli preview deb ko‘rsatma — mavjud imkoniyatni halol ko‘rsat.

## 5. PPTX yaratish va slaydlar soni — alohida tekshiruv

Foydalanuvchi hozir **10 dan 20 tagacha slayd** tanlay oladi. Faqat 10, 15 va 20 emas, 11, 12, 13, 14, 16, 17, 18 va 19 slaydlar ham xatosiz yaratilishi kerak.

Har bir son uchun:
- PPTX yaratish muvaffaqiyatli tugasin.
- Slaydlar soni aynan tanlangan songa teng bo‘lsin.
- Reja va asosiy bo‘limlar mantiqan taqsimlansin.
- Xulosa adabiyotlardan oldin joylashsin.
- Adabiyotlar slaydidan keyin yakuniy “E’tiboringiz uchun rahmat” slaydi bo‘lsin.
- Matnlar slayd chegarasidan chiqib ketmasin.
- Shriftlar, ranglar va elementlar buzilmasin.
- Bo‘sh yoki takroriy slaydlar bo‘lmasin.

Mavjud 10, 15 va 20 slaydlik tuzilmalarning hozirgi mantiqini avval o‘rgan va foydalanuvchi kutgan tartibni saqla. Oraliq sonlar uchun mantiqiy, muvozanatli taqsimot ishlab chiq. Yangi algoritm mavjud ishlaydigan variantlarni buzmasin.

## 6. Narxlar va hisob-kitob

Hozirgi tasdiqlangan narxlash qoidasi:
- Oddiy dizayn: 10 slayd — 4 000 so‘m.
- PowerPoint shabloni: 10 slayd — 5 000 so‘m.
- 10 slayddan keyingi har bir qo‘shimcha slayd uchun +500 so‘m.

Shunga ko‘ra:
- Oddiy: `4000 + max(0, slayd_soni - 10) * 500`
- Shablon: `5000 + max(0, slayd_soni - 10) * 500`

Frontend va backend hisob-kitobi bir xil bo‘lsin. Faqat frontenddagi narxga ishonma; server narxni o‘zi hisoblasin. Foydalanuvchi yuborgan narx qiymatini ishonchli deb qabul qilma.

## 7. To‘lov xavfsizligi

Click integratsiyasi mavjud bo‘lsa, uni to‘liq tekshir:
- Prepare va Complete imzo tekshiruvlari.
- Buyurtma identifikatori va summa mosligi.
- Callbacklar takror kelganda idempotent ishlash.
- Bitta buyurtma uchun ikki marta fayl yaratilib ketmasligi.
- To‘lov tasdiqlanmasdan PPTX yaratilmasligi.
- Muvaffaqiyatsiz to‘lovdan keyingi holat.
- Xatolik yuz berganda buyurtma holatining izchilligi.

Agar Click integratsiyasi hali to‘liq bo‘lmasa, mavjud koddan tashqarida tayyor deb ko‘rsatma va soxta to‘lov muvaffaqiyati yaratma. Yetishmayotgan qismlarni aniq qayd et.

## 8. Ma’lumotlar bazasi va mavjud ma’lumotlarni himoya qilish

- Mavjud SQLite bazasini o‘chirib yuborma.
- Jadvalni qayta yaratib, foydalanuvchi yoki buyurtma ma’lumotlarini yo‘qotma.
- Migratsiyalar faqat additive va xavfsiz bo‘lsin.
- Mavjud ustunlar va jadvallarni tekshirmasdan o‘zgartirma.
- Migratsiya bir necha marta ishga tushganda ham xato bermasin.
- Mavjud foydalanuvchi va buyurtmalar bilan orqaga moslik saqlansin.

## 9. Hosting va ishlash tezligi

Hosting Alwaysdata va WSGI muhitida ishlaydi. Quyidagilarga qat’iy rioya qil:
- Botni alohida background polling jarayoniga aylantirma.
- `nohup`, cheksiz background worker, `pkill` yoki doimiy ishlaydigan agent qo‘shma.
- WSGI/webhook arxitekturasini saqla.
- CPU, RAM, disk I/O va bandwidth sarfini kamaytir.
- Har bir sahifa uchun keraksiz katta fayllar va takroriy API chaqiruvlarini kamaytir.
- Preview rasmlari va statik fayllarni oqilona optimallashtir.
- Bir xil ma’lumotni qayta-qayta hisoblashni kamaytir.
- Sekin yoki bloklovchi amallarni aniqlab, xavfsiz optimallashtir.

## 10. Xavfsizlik

- Token, parol, API kalit, Click secret va boshqa maxfiy ma’lumotlarni kodga yozma.
- `.env` va maxfiy fayllarni commit qilma.
- Loglarda maxfiy ma’lumotlarni chiqarmagin.
- Foydalanuvchi kiritgan matnlarni HTML ichiga joylashda escape qil.
- Telegram WebApp initData tekshiruvini backendda bajar.
- Admin endpoint va funksiyalarni ruxsatsiz foydalanuvchidan himoya qil.
- Fayl yuklashda format, hajm va ruxsat etilgan turini tekshir.
- SQL so‘rovlarida parametrizatsiyadan foydalan.
- Xatoliklarda token yoki ichki server ma’lumotlarini foydalanuvchiga ko‘rsatma.

## 11. Kod sifati va testlar

- Takrorlangan yoki ishlatilmaydigan kodlarni aniqlab, xavfsiz tozala.
- Noto‘g‘ri importlar, nomuvofiq funksiyalar, noto‘g‘ri marshrutlar va JS xatolarini tuzat.
- Python sintaksisini tekshir.
- JavaScript sintaksisini tekshir.
- Mavjud testlarni ishga tushir va zarur joylarda test qo‘sh.
- Narx hisoblash uchun barcha 10–20 qiymatlarni tekshir.
- Slayd soni va slayd tartibi uchun test yoz.
- To‘lov callbacklari uchun idempotentlik testlarini qo‘shish imkonini bahola.
- Ishlab bo‘lmaydigan tashqi servis testlarini soxta muvaffaqiyat bilan almashtirma.

## 12. Ishlash tartibi

Quyidagi tartibda ishlagin:

**1-bosqich — Audit**
- Repozitoriy va asosiy oqimni to‘liq o‘rgan.
- Topilgan muammolarni jiddiylik bo‘yicha ajrat: Critical, High, Medium, Low.
- Har bir muammo uchun fayl, sabab, foydalanuvchiga ta’sir va taklif etilgan yechimni qayd et.

**2-bosqich — Tuzatish**
- Critical va High muammolarni birinchi tuzat.
- Keyin dizayn va UX kamchiliklarini bartaraf et.
- So‘ng qolgan xatolar va optimallashtirishlarni bajar.
- Har bir o‘zgarish mavjud ishlaydigan funksiyalarni saqlasin.

**3-bosqich — Tekshiruv**
- Sintaksis va testlarni ishga tushir.
- Barcha 10–20 slayd sonlarini tekshir.
- Oddiy dizayn va PPTX shablon yo‘llarini alohida tekshir.
- Frontend-backend integratsiyasini tekshir.
- Testdan o‘tmagan joylarni yashirma.

**4-bosqich — Yakuniy hisobot**
- Nimalar tekshirildi.
- Qanday xatolar topildi.
- Qaysi xatolar tuzatildi.
- Qanday dizayn g‘oyasi tanlandi va nima o‘zgardi.
- Qaysi testlar bajarildi va natijasi.
- Qaysi ishlar tashqi credential yoki serverga kirish talab qilgani sababli bajarilmadi.
- O‘zgartirilgan fayllar ro‘yxati.

## 13. O‘zgartirish mumkin bo‘lmagan chegaralar

- Ishlayotgan botni buzma.
- Mavjud foydalanuvchi ma’lumotlarini yo‘qotma.
- Foydalanuvchi tasdiqlamagan yangi to‘lov provayderini qo‘shma.
- Narxlarni o‘zboshimchalik bilan o‘zgartirma.
- Hozircha real pulga aloqasi bo‘lmagan bonus, referral yoki yangi monetizatsiya tizimini qo‘shma.
- Admin va oddiy foydalanuvchi huquqlarini aralashtirma.
- Faqat chiroyli ko‘rinadigan, ammo ishlamaydigan demo yoki mock funksiyalar yaratma.
- Katta o‘zgarishdan oldin mavjud arxitekturani tushun.
- Keraksiz dependency qo‘shma.
- Serverga deploy bo‘ldi deb da’vo qilma: kodni o‘zgartirish va hostingda ishga tushirish alohida jarayon.

## 14. Yakuniy sifat mezoni

Ish tugagan deb hisoblash uchun:
- Mini App chiroyli ko‘rinishi bilan birga barcha asosiy tugmalari ishlashi kerak.
- Har bir oddiy dizaynning preview’i haqiqiy slayd maketini ko‘rsatishi kerak.
- 10–20 oralig‘idagi har bir slayd soni PPTX’da to‘g‘ri yaratilishi kerak.
- Frontend ko‘rsatgan narx backend hisoblagan narx bilan teng bo‘lishi kerak.
- To‘lov va fayl yaratish jarayoni takroriy callbacklarda ham xavfsiz bo‘lishi kerak.
- Eski ma’lumotlar saqlanishi kerak.
- Hostingga mos, yengil kod bo‘lishi kerak.
- Test natijalari va bajarilmagan ishlar ochiq yozilishi kerak.

**Asosiy qoida:** Maqsad shunchaki yangi ranglar qo‘shish emas. Maqsad — Tez Slayd Bot’ni foydalanuvchi ishonch bilan ishlata oladigan, dizayni professional, funksiyalari izchil va xatolarga chidamli mahsulotga aylantirish. Avval tushun, keyin o‘zgartir, oxirida tekshir.