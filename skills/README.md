# Skill'lar — har profil o'z papkasini ko'radi

| Papka | Kim ko'radi | Skill'lar |
|---|---|---|
| `analitik/` | analitik | bo'limlar: instagram-analytics (shaxsiy akkaunt), competitor-analysis (raqobatchilar), ads-history (target tarixi), social-media-research (trendlar va video), weekly-report (haftalik hisobot) |
| `content-maker/` | content-maker | content-plan, video-script, ai-video-prompt |
| `copywriter/` | copywriter | content-copywriting, sales-copywriting |
| `designer/` | designer | design-idea, static-ad-formats, composition, typography, color, instagram-formats, image-prompt, image-models, text-layer, design-review |
| `targetolog/` | targetolog | ads-analysis, ads-launch |
| `omborchi/` | omborchi | ox-write-limits, promo-candidates |
| `marketolog/` | Marketolog (default) | instagram-publishing, marketing-plan |
| `shared/` | analitik, content-maker, copywriter (har profil `skills.disabled` da keraksizini o'chiradi) | knowledge-library (content-maker, copywriter), video-deep-analysis (analitik, content-maker), product-price-monitor (analitik — raqobatchi narxlari, o'zimiznikini omborchidan so'raydi; `price_watch` eslatmasi) |

Konteynerga `/opt/marketolog/skills` sifatida (faqat o'qish) ulanadi. Har profil `config.yaml` da faqat o'z papkasini
(va kerak bo'lsa `shared/` ni) `skills.external_dirs` ga yozadi. Yangi skill — kerakli profil papkasiga; ikkala
ishchiga kerak bo'lsa — `shared/` ga (nusxa qilmang, ikki nusxa vaqt o'tib bir-biridan farqlanib ketadi).
