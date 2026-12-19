# Standart mijoz (ixtiyoriy)

`cp -r client.example data/client`, fayllarni to'ldiring va `python3 profiles/render_souls.py` ni ishga tushiring —
mijoz ma'lumoti analitik, content-maker, copywriter, designer va targetolog'ning SOUL.md iga qo'shiladi (`data/client/` git'ga tushmaydi).

- Mijoz nomi va akkaunti asosan `data/.env` da: `COMPANY_NAME`, `INSTAGRAM_USERNAME` (va `TIMEZONE`) — ular
  `client.json` dan ustun. O'zgartirgach `sh apply-env.sh`.
- `client.json` — zaxira: `name` (masalan "Texno Nasiya"), `handle` (masalan "@texnonasiya_uz"). `name` bo'sh bo'lsa,
  agentlar mijoz profilini birinchi ishda so'raydi va `client_brief` eslatmasiga saqlaydi.
- `content-maker.md`, `copywriter.md` — brend, auditoriya, xizmatlar, nima ishlaydi / ishlamaydi (har agentga o'z
  urg'usi bilan). Faqat bitta umumiy fayl kerak bo'lsa — `profile.md` qiling.
- `analitik.md` — tahlil uchun: raqobatchilar (nomi, sahifalari, shahri), raqamlarda mijoz uchun nima muhim, akkauntda
  nima ishlagan / ishlamagan.
- `targetolog.md` — reklama uchun: kim sotib oladi va qayerda, lidlar qayerga boradi (Direct / Telegram / telefon),
  sotuv iqtisodi (o'rtacha sotuv, marja, nechta chat sotuvga aylanadi → maqsadli natija narxi), byudjet, taqiqlar.
- `designer.md` — brend kit: ranglar (HEX), shriftlar, logo fayli, foto uslubi (AI rasm generatori ulanmagan — dizayner
  rang, matn va mijoz rasmlari bilan ishlaydi; mahsulot va do'kon fotolarini ham `data/client/brand/` ga qo'ying).
  Logo va brend shrifti `data/client/brand/` ga qo'yiladi (konteynerda `/opt/data/client/brand/`), keyin
  `chown -R 10000:10000 data/client`.
- Boshqa mijozlar bilan ishlaganda agentlar ularning profilini bazadagi `client_brief` eslatmasidan oladi.
