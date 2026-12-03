# Tez Slayd — 1-bosqich yakuniy audit

Sana: 2026-12-04
Audit manbasi: GitHub `main` branchidagi tekshirilgan fayllar.

## Natija

**1-bosqich hozircha rasman yopilmadi.** Sabab: repository `main` dagi amaldagi mahsulot oqimi va hujjatlar yakuniy kelishilgan arxitekturaga to‘liq mos emas. Bu audit bosqichni sun’iy ravishda “done” deb belgilamaslik uchun yozildi.

## Tasdiqlangan holatlar

- GitHub repository: `Ergashev-sh/Tez-slayd`, default branch: `main`.
- GitHub Actions test workflow mavjud: `.github/workflows/tests.yml`.
- Test workflow Python 3.12 muhitida dependency install, `compileall` va `unittest discover -s tests -v` bajaradi.
- Deploy workflow `.github/workflows/deploy.yml` faqat Tests workflow muvaffaqiyatli tugagandan keyin ishlaydi.
- Deploy secret nomi `SSH_PRIVATE_KEY`; production path `/home/tez-slayd-bot/app`.
- Billing wallet moduli `src/billing/wallet.py` mavjud; unda ledger, manual payment, idempotency va admin/audit jadvallari uchun schema bor.
- Slayd soni qoidalari `slide_structure.py` da 10–25 diapazoniga belgilangan.
- PPTtoHTML importer bo‘yicha texnik qo‘shimcha `docs/tez-slayd-final-technical-brief-20261202` branchida mavjud; u hozircha `main` ga qo‘shilmagan.

## Yopishdan oldingi bloklovchi nomuvofiqliklar

1. `main_bot.py` hanuz bitta faylli legacy bot oqimini tavsiflaydi va `/create → mavzu → slayd soni → karta → chek → admin tasdig‘i` oqimini ko‘rsatadi. Bu Mini App markazidagi yangi arxitektura va balansdan bir marta yechish qaroriga mos emas.
2. `README.md` ham `/create`, karta raqami va chek oqimini amaldagi mahsulot oqimi sifatida hujjatlashtiradi.
3. `main_bot.py` da eski to‘lov sozlamalari (`CARD_NUMBER`, `CARD_HOLDER`) mavjud; manual UZS wallet oqimi bilan yagona entrypoint darajasida integratsiya isbotlanmagan.
4. GitHub test workflow mavjudligi testlar o‘tganini anglatmaydi. Joriy `main` commit uchun muvaffaqiyatli Actions run va test natijalari tekshirilishi shart.
5. `docs/TEMPLATE_IMPORTER_PPTTOHTML.md` faqat alohida hujjat branchida; yakuniy hujjatlar `main` da yagona source of truth sifatida birlashtirilmagan.

## 1-bosqichni yopish uchun aniq DoD

- [ ] Yakuniy texnik MD va importer qo‘shimchasi `main` ga birlashtirilgan.
- [ ] `main` dagi README va runtime entrypoint yangi Mini App-first arxitektura hamda manual wallet talablariga mos.
- [ ] Wallet to‘lovida balans faqat admin tasdiqlagan top-up’dan keyin oshadi; order boshlanishida yetarli balansdan aynan bir marta yechiladi.
- [ ] Bot/webhook/worker ishga tushirish modeli yagona va hujjatlashtirilgan.
- [ ] `main` dagi joriy commit uchun GitHub Actions testlari muvaffaqiyatli.
- [ ] Deploy faqat shu tekshirilgan commitni oladi va rollback yo‘li saqlanadi.
- [ ] Secrets, ombor Telegram group va vaqtinchalik fayllar siyosati production konfiguratsiyasida tasdiqlangan.

## Qaror

1-bosqich “auditdan o‘tdi” emas, **“yakunlash uchun aniq bloklovchilar topildi”** holatida. 2-bosqich dizayn/AI kontrakt ishlari alohida branchda boshlanishi mumkin, lekin production integratsiyasi 1-bosqich bloklovchilari yopilmaguncha `main` ga kiritilmaydi.

## 2-bosqich branch

`stage-2/template-ai-foundation`
