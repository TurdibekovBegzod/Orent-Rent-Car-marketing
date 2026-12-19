"""Uzbek wording for Hermes strings that have no locale key. Every team plugin calls apply() first in register(),
so each profile's gateway gets them (the montajchi plugin did it alone until its removal, 2026-11-07).

  - the "(Recommended)" suffix the clarify tool puts on the first choice (tools/clarify_tool.py RECOMMENDED_LABEL;
    mark_recommended / strip_recommended read it at call time). The user, 2026-11-05: "Nega inglizcha?".
  - the text Hermes puts in place of a missing caption when a photo comes alone: "What do you see in this image?"
    (agent/image_routing.build_native_content_parts). The model took it for the user's words and answered in
    English (2026-11-05, a lone drill photo). An Uzbek line keeps the answer in Uzbek and lets the model go on with
    the conversation instead of only describing the picture.
  - the approval card for the team's own money and posting tools (ads_activate, ads_pause, instagram_publish): Hermes
    draws the dangerous-command card — a code block "<tool> (plugin approval rule)", a "reason" label and four buttons
    (once / this chat / always / deny). The user, 2026-12-18: "g'alati oyna, 4 ta tugma — bir marta tasdiq so'rasin".
    Here it is only the summary and two buttons (Tasdiqlash / Bekor qilish, labels in locales/uz.yaml); "this chat"
    and "always" are never offered, so every boost, pause and post is confirmed on its own."""

import html
import re

import logging
from pathlib import Path

logger = logging.getLogger(__name__)
LABEL = "(Tavsiya)"
IMAGE_ONLY = "Rasm yubordim."


def apply() -> None:
    try:
        from tools import clarify_tool
    except Exception as exc:                       # an older Hermes without the tool
        logger.info("clarify_tool not found (%s) — label left as is", exc)
    else:
        if getattr(clarify_tool, "RECOMMENDED_LABEL", None) != LABEL:
            clarify_tool.RECOMMENDED_LABEL = LABEL
    _image_caption()
    _approval_card()


def _image_caption() -> None:
    try:
        from agent import image_routing
    except Exception as exc:
        logger.info("image_routing not found (%s) — photo default left as is", exc)
        return
    original = image_routing.build_native_content_parts
    if getattr(original, "uz_ui", False):
        return

    def build_native_content_parts(user_text, image_paths, image_urls=None):
        has_image = any(Path(p).is_file() for p in image_paths or []) or any((u or "").strip() for u in image_urls or [])
        if has_image and not (user_text or "").strip():
            user_text = IMAGE_ONLY
        return original(user_text, image_paths, image_urls)

    build_native_content_parts.uz_ui = True
    build_native_content_parts.__wrapped__ = original
    image_routing.build_native_content_parts = build_native_content_parts


PLUGIN_RULE = re.compile(r"^<[\w.-]+> \(plugin approval rule\)$")


def _approval_card() -> None:
    try:
        from gateway.platforms.base import BasePlatformAdapter
    except Exception as exc:
        logger.info("gateway base adapter not found (%s) — approval card left as is", exc)
        return
    original = BasePlatformAdapter._format_exec_approval
    if getattr(original, "uz_ui", False):
        return

    def _format_exec_approval(self, command, description=None, smart_denied=False):
        if not PLUGIN_RULE.match(str(command or "")):
            return original(self, command, description, smart_denied)
        html_mode = getattr(self, "_EA_CODE_OPEN", "") == "<pre>"
        title = "<b>Tasdiqlang</b>" if html_mode else "**Tasdiqlang**"
        body = html.escape(str(description or ""), quote=False) if html_mode else str(description or "")
        return f"🟡 {title}\n\n{body}\n\n{_deadline_uz(self._ea_deadline_line())}"

    def _exec_approval_actions(self, *, allow_permanent, allow_session, smart_denied):
        labels = self._EA_ACTION_LABELS
        return [(labels["once"], "once", "primary"), (labels["deny"], "deny", "danger")]

    _format_exec_approval.uz_ui = True
    _format_exec_approval.__wrapped__ = original
    BasePlatformAdapter._format_exec_approval = _format_exec_approval
    BasePlatformAdapter._exec_approval_actions = _exec_approval_actions


def _deadline_uz(line: str) -> str:
    """Hermes words the window in English ("5 minutes ichida…"): the same line, all in Uzbek."""
    if "daqiqa" in (line or "") or "soniya" in (line or "") or "soat" in (line or ""):
        return (line or "").strip()      # already Uzbek (locales/uz.yaml approval.window)
    m = re.search(r"(\d+)\s*(second|minute|hour)", line or "")
    if not m:
        return "⏳ Javob bermasangiz, hech narsa bajarilmaydi."
    unit = {"second": "soniya", "minute": "daqiqa", "hour": "soat"}[m.group(2)]
    return f"⏳ {m.group(1)} {unit} ichida javob bermasangiz, hech narsa bajarilmaydi."
