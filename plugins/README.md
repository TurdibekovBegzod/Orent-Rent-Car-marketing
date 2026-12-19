# Pluginlar — har ishchi profil o'z papkasida

| Papka | Plugin | Profil |
|---|---|---|
| `analitik/analitik/` | `analitik` | analitik — shared'dan: `social_media/` (o'z akkaunt — `instagram_insights`, rasmiy API; boshqa akkauntlar, YouTube, `meta_ads` — Apify), `ads/` dan faqat `ads_report` (o'qish), `video/`, content, documents |
| `content-maker/content_maker/` | `content_maker` | content-maker — shared'dan `video/`, library, content, documents |
| `copywriter/copywriter/` | `copywriter` | copywriter — shared'dan content, documents, library (tadqiqot toollari yo'q) |
| `designer/designer/` | `designer` | designer — o'zining `design/` (rasm ustiga matn, format tekshiruvi, karusel kesish) + shared'dan content, documents, library, instagram |
| `targetolog/targetolog/` | `targetolog` | targetolog — shared'dan `ads/` (natijalar, to'xtatish, boost tayyorlash; `ads_activate` faqat o'z botida), `instagram_insights`, content, documents |
| `omborchi/omborchi/` | `omborchi` | omborchi — `ox_guard.py` (OX'ga yozishni doim bloklaydi) + shared'dan content, documents; tovar va ombor toollari — OX MCP serverdan (faqat o'qish) |
| `sotuvchi/sotuvchi/` | `sotuvchi` | sotuvchi (mijozlar bilan) — faqat o'z kodi, `shared/` siz: `sales.py` (`save_order`, `handoff_to_manager`, `comment_reply`), `guard.py` (boshqa hamma tool bloklanadi), `chat.py`, `instagram.py` (`instagram_dm` platformasi) |
| `marketolog/marketolog/` | `marketolog` | Marketolog (default, `data/plugins/`) — `ads_activate` va uning tasdiq hook'lari, `textfix`, jonli holat, jamoa guruhi (`team_room.py`) |
| `shared/` | — | hammasi: `ads/`, `common/` (`textfix.py`, `team_chat.py`, `context_limit.py`), `content/`, `documents/`, `library/`, `social_media/`, `video/` |

`shared/` — bitta manba: hamma agent bitta bazaga (`data/content/content.db`) va bitta kutubxona formatiga yozadi,
shuning uchun nusxa qilinmaydi. Profil o'z toollarini o'z `__init__.py` ida ro'yxatdan o'tkazadi — faqat keraklilarini;
faqat bitta profilga kerakli kod — o'sha profil papkasiga (masalan designer'ning `design/`).

O'rnatish: `sh plugins/deploy.sh` (hamma profillar) yoki `sh plugins/deploy.sh copywriter`, keyin `docker restart marketolog-hermes`.
`deploy.sh` profil papkasi + `shared/` ni bitta paketga yig'ib `data/profiles/<profil>/plugins/<plugin>/` ga qo'yadi,
eski nusxani `data/backups/plugins-<profil>-<vaqt>/` ga oladi.
