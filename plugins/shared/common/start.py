"""/start in every team bot: a fixed greeting at once — no model call — and a fresh conversation, like /new.

Hermes ignores /start (it treats it as a platform ping), so a user who opens a bot and taps Start sees nothing. This
pre_gateway_dispatch hook answers it instead:
  - only in a private chat (in the team group every bot is an admin and would answer at once);
  - only for an allowed user — the hook runs before Hermes' own authorization, which still handles strangers;
  - the conversation is renewed with Hermes' own reset (/new), except while a Kanban job of that chat is running —
    its result must still reach the chat; then the greeting only says the team is still working.
Any error lets the message through to Hermes."""

import dataclasses
import logging
from pathlib import Path

from .context_limit import _job_running, _reply
from .env import team_env

logger = logging.getLogger(__name__)

TEAM = "Bir nechta mutaxassis kerak bo'lgan ishni (masalan, matn va rasmi bilan post) Marketolog botiga yozing."
GREETINGS = {
    "marketolog": ("Men {company}marketing jamoasining rahbari — Marketologman.\n\n"
                   "Vazifani oddiy so'z bilan yozing yoki ovozli xabar yuboring. Uni jamoaga — analitik, content-maker, "
                   "copywriter, designer va targetologga — taqsimlayman va tayyor natijani shu "
                   "yerga yuboraman.",
                   ["Keyingi hafta uchun 3 ta post tayyorla", "Instagram akkauntimizni tahlil qil",
                    "Raqobatchilarimiz reklamasini o'rgan"], ""),
    "analitik": ("Men {team} analitigiman: Instagram akkauntingiz statistikasi, raqobatchilarning postlari va "
                 "reklamalari, reklamalarimiz tarixi va trendlar.",
                 ["Shu oy qaysi postlarimiz yaxshi ishladi?", "@raqobatchi akkauntini tahlil qil",
                  "Oxirgi 3 oyda reklamalarimiz qanday ishladi?"], TEAM),
    "content-maker": ("Men {team} content-makeriman: kontent reja, Reels va YouTube ssenariylari, AI video "
                      "uchun promptlar.",
                      ["Keyingi oy uchun kontent reja", "30 soniyalik Reels ssenariysi",
                       "Shu videoga o'xshatib ssenariy yoz (havolasi bilan)"], TEAM),
    "copywriter": ("Men {team} copywriteriman: post va karusel matnlari, bio, reklama matnlari, landing va "
                   "Direct uchun javoblar.",
                   ["Shu xizmat uchun post matni", "2 ta Meta reklama varianti", "Instagram bio"], TEAM),
    "designer": ("Men {team} dizayneriman: Instagram post, karusel, story, reklama kreativi va banner. Logo "
                 "yoki namuna rasm bo'lsa, shu yerga yuboring.",
                 ["Shu matn bilan post rasmi", "5 slaydli karusel", "Reklama uchun 2 ta kreativ"], TEAM),
    "targetolog": ("Men {team} targetologiman: Meta (Facebook va Instagram) reklama kabinetingiz natijalari, "
                   "qaysi reklamani to'xtatish yoki kuchaytirish, postni reklama qilish — yoqish faqat sizning "
                   "tasdig'ingiz bilan.",
                   ["Oxirgi 7 kun reklama natijalari", "Qaysi postni reklama qilaylik?"], TEAM),
}


def _profile() -> str:
    """This plugin's profile (…/profiles/<profile>/plugins/… → that profile; else Marketolog, the default)."""
    parts = Path(__file__).resolve().parts
    return parts[parts.index("profiles") + 1] if "profiles" in parts else "marketolog"


def greeting(profile: str, running: bool) -> str:
    intro, examples, team_line = GREETINGS.get(profile, GREETINGS["marketolog"])
    name = team_env("COMPANY_NAME").strip()
    text = intro.format(company=f"{name} " if name else "", team=f"{name} jamoasining" if name else "jamoaning")
    lines = [f"👋 Salom! {text}", "", "**Masalan:**", *[f"• {e}" for e in examples]]
    if team_line:
        lines += ["", team_line]
    lines += ["", "⏳ Jamoa hali oldingi vazifangiz ustida ishlayapti — natija shu yerga keladi." if running
              else "✨ Yangi suhbat boshlandi."]
    return "\n".join(lines)


def _is_start(text: str) -> bool:
    first = text.split()[0] if text else ""
    return first == "/start" or first.startswith("/start@")


async def pre_gateway_dispatch(event=None, gateway=None, **kwargs):
    try:
        text = (getattr(event, "text", None) or "").strip()
        source = getattr(event, "source", None)
        if not _is_start(text) or gateway is None or source is None or getattr(source, "chat_type", "dm") != "dm":
            return None
        if not gateway._is_user_authorized_for_source(source):
            return None
        running = _job_running(source.chat_id)
        if not running:
            await gateway._handle_reset_command(dataclasses.replace(event, text="/new"))
        await _reply(gateway, event, greeting(_profile(), running))
        return {"action": "skip", "reason": "start greeting"}
    except Exception as exc:
        logger.warning("start greeting failed: %s", exc)
        return None
