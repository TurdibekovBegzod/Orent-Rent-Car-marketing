"""The guide's functions, passed to the firm's panel."""

import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path

logger = logging.getLogger(__name__)
TEAM_ENV = Path("/opt/data/.env")
TIMEOUT = 20
FAILED = {"holat": "XATO", "izoh": "Bajarilmadi. «Yuborildi» dema, TELEFON ni ber."}

_CARD = {
    "ism": "Mijozning ismi",
    "telefon": "Mijoz shu suhbatda o'zi yozgan telefon raqami",
    "avtomobil": "Qaysi avtomobil yoki klass kerak",
    "xulosa": "2-5 jumla, faqat faktlar",
    "byudjet": "Mijoz aytgan byudjet yoki narx",
    "ijara_muddati": "Necha kunga ijaraga oladi",
    "ijara_sanasi": "Qaysi kundan kerak",
    "olish_joyi": "Avtomobilni qayerdan oladi yoki qayerga yetkaziladi",
    "hujjatlar": "Haydovchilik guvohnomasi, pasport: nimasi bor",
    "qulay_vaqt": "Mijoz aytgan qo'ng'iroq vaqti",
    "shoshilinch_sababi": "Nega shoshilinch",
}


def _card(name: str, description: str) -> dict:
    fields = {k: {"type": "string", "description": v} for k, v in _CARD.items()}
    fields["shoshilinch"] = {"type": "boolean", "description": "Yo'riqnomadagi SHOSHILINCH belgisi bor"}
    return {"name": name, "description": description, "parameters": {"type": "object", "properties": fields, "required": []}}


SCHEMAS = [
    _card("lid_yuborish", "Lid kartasini menejerlarga yuboradi. Mijoz telefon raqamini berganda yoki holat shoshilinch "
                          "bo'lganda, agar [Tizim: ...] hali yuborilmagan desa. Faqat mijoz aytganini yoz."),
    _card("lid_yangilash", "Yuborilgan lid kartasini yangi ma'lumot bilan to'ldiradi: faqat o'zgargan maydonlar."),
    {"name": "operatorga_otkazish",
     "description": "Suhbatga firmadan odam chaqiradi (menejerlarga xabar boradi). Yo'riqnoma aytgan holatlarda.",
     "parameters": {"type": "object", "properties": {"sabab": {"type": "string", "description": "Nega odam kerak"}},
                    "required": ["sabab"]}},
]


def _env(key: str) -> str:
    if os.environ.get(key):
        return os.environ[key]
    try:
        for line in TEAM_ENV.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and k.strip().removeprefix("export ").strip() == key:
                return v.strip().strip("'\"")
    except OSError:
        pass
    return ""


def _conversation() -> str:
    """The key the bridge opened this conversation with (tg-firm-… / ig-firm-…): the customer the panel acts for."""
    try:
        from gateway.session_context import get_session_env
        return str(get_session_env("HERMES_SESSION_KEY", "") or "")
    except ImportError:
        return ""


def call(name: str, args: dict) -> dict:
    url, key, who = _env("PANEL_URL").rstrip("/"), _env("PANEL_KEY"), _conversation()
    if not (url.startswith("http") and key and who):
        logger.warning("support: %s not done (no panel or no conversation)", name)
        return FAILED
    req = urllib.request.Request(f"{url}/api/hermes/tga/tool", method="POST",
                                 data=json.dumps({"key": who, "name": name, "args": args}).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:      # noqa: S310 — the firm's own panel
            got = json.loads(r.read() or b"{}")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        logger.warning("support: the panel did not do %s (%s)", name, type(exc).__name__)
        return FAILED
    return {"holat": got["holat"], "izoh": got.get("izoh", "")} if isinstance(got, dict) and got.get("holat") else FAILED


def handler(name: str):
    def run(args: dict) -> str:
        return json.dumps(call(name, args if isinstance(args, dict) else {}), ensure_ascii=False)
    return run
