# Targetolog skill'lari

Faqat targetolog ko'radi (`skills.external_dirs: [/opt/marketolog/skills/targetolog]`), standart (bundled) skill'lar yo'q.

| Skill | Vazifasi |
|---|---|
| `ads-analysis` | O'z reklama kabineti natijalari (`ads_report`): maqsadli natija narxi (TCPR), qaror tartibi — ma'lumot chegarasi 3 × TCPR, 7-kun yetkazish tekshiruvi, to'xtatish / davom / kreativ almashtirish / +20% kengaytirish, charchoq (frequency, CTR, CPM), learning, halollik qoidalari, `ads_log` |
| `ads-launch` | Post / Reels boost'i (`ads_boost_prepare` — faqat reja; kampaniya foydalanuvchining Telegram tugmasidan keyin yaratiladi, yoqilgan yoki pauzada — o'zi aytadi): post tanlash, maqsad, auditoriya va joy, byudjet va kunlar, preview; Ads Manager'da yangi kampaniya rejasi |

Manba: qaror tizimi, tahlil qoidalari va Meta strategiyasi PhotoBuy loyihasining targetolog playbook'laridan
moslashtirildi — ular [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) (MIT,
`LICENSE-marketingskills`; `skills/ads`: meta-decision-system, audit-guardrails, audience-targeting) dan olingan;
audit-guardrails o'zi [claude-ads](https://github.com/AgriciDaniel/claude-ads) (Daniel Agrici, MIT) asosida. B2B lead
ko'rsatkichlari (TCPL) Instagram bizneslari uchun maqsadli natija narxiga (TCPR) va kichik byudjetlarga moslandi.
