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
    and "always" are never offered, so every boost, pause and post is confirmed on its own.
  - the collapsed "Batafsil" block of every answer (SOUL "One shape for every answer"): a Telegram MarkdownV2
    expandable quote — "**>" opens it, "||" at the end of its last ">" line closes it. Hermes' format_message escapes
    that closing "||" when it is not on the opening line, so the block never closed (2026-12-21). expandable_quotes()
    repairs the converted text, and adds the mark when the agent forgot it. The Telegram adapter is imported as
    hermes_plugins.<slug>.adapter, possibly after this plugin, so the answer hooks call it again until it is found."""

import html
import re
import sys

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
    expandable_quotes()


_quotes_patched = False


def _closed(line: str) -> str:
    return line if line.endswith("||") and not line.endswith("\\||") else line + "||"


def close_expandable(text: str) -> str:
    """MarkdownV2 text with every expandable quote ("**>" … ">" lines) ending in an unescaped "||"."""
    lines = (text or "").split("\n")
    last = None                                   # index of the last line of the open expandable quote
    for i, line in enumerate(lines):
        if line.startswith("**>"):
            if last is not None:
                lines[last] = _closed(lines[last])
            last = None if line.endswith("||") and not line.endswith("\\||") else i
        elif last is not None and line.startswith(">"):
            if line.endswith("\\|\\|"):
                lines[i], last = line[:-4] + "||", None
            elif line.endswith("||") and not line.endswith("\\||"):
                last = None
            else:
                last = i
        elif last is not None:
            lines[last], last = _closed(lines[last]), None
    if last is not None:
        lines[last] = _closed(lines[last])
    return "\n".join(lines)


LONE_LABEL = re.compile(r"\s*\**\s*batafsil\s*:?\s*\**\s*", re.I)
LABEL_LINE = re.compile(r"\s*\**\s*batafsil\s*(?::\s*\**|\**\s*:)\s*(\S.*)", re.I)


def normalize_expandable(text: str) -> str:
    """Markdown with every collapsed block in the exact form "**> label" … "> last line||". Agents vary it: a separate
    "**Batafsil:**" line above the block, "> **Batafsil:" as its first line, "**>" missing while the last line ends
    with "||" (seen 2026-12-21: the block came out open, with stray "**" and "||"). A quote block is collapsed when it
    opens with "**>" or ends with "||"; plain "> " quotes (the Tavsiyam line) stay as they are, apart from the block
    below them. Empty lines inside are dropped."""
    lines, out, i = (text or "").split("\n"), [], 0
    while i < len(lines):
        if not lines[i].startswith((">", "**>")):
            out.append(lines[i])
            i += 1
            continue
        j = i + 1                         # a "**>" line opens a new block: the Tavsiyam quote right above it
        while j < len(lines) and lines[j].startswith(">"):      # stays a plain quote
            j += 1
        block, i = lines[i:j], j
        block[-1] = re.sub(r"\|\|[\s*]*$", "||", block[-1])        # "…||**": a bold mark left after the end
        if not (block[0].startswith("**>") or block[-1].rstrip().endswith("||")):
            out.extend(block)
            if i < len(lines) and lines[i].startswith("**>"):
                out.append("")            # two quotes side by side would merge into one in Telegram
            continue
        body = [re.sub(r"^(\*\*)?>\s?", "", line).rstrip() for line in block]
        body[-1] = body[-1][:-2].rstrip() if body[-1].endswith("||") else body[-1]
        body = [b for b in body if b.strip()] or ["Batafsil"]
        first = re.sub(r"^\*\*(.+?)\*\*", r"\1", body[0].strip())
        if first.count("**") % 2:         # an odd "**" left from the "**>" marker, at either end
            first = first[2:].lstrip() if first.startswith("**") else re.sub(r"\*\*\s*$", "", first)
        body[0] = first
        label = LABEL_LINE.fullmatch(out[-1]) if out else None
        if out and LONE_LABEL.fullmatch(out[-1]):
            out.pop()
        elif label:                       # "**Batafsil:** what is inside" above the block: that line is its label
            out.pop()                     # (dropped when the block opens with its own "Batafsil:" — seen 2026-12-21)
            if not re.match(r"batafsil\b", body[0], re.I):
                body = ["Batafsil: " + label.group(1).strip("* ")] + body
        out += ["**> " + body[0]] + ["> " + b for b in body[1:]]
        out[-1] += "||"
    return "\n".join(_question_last(out))


QUESTION = re.compile(r"\s*\**\s*(savol|вопрос|question)\b", re.I)


def _question_last(lines: list) -> list:
    """The question paragraph written just above a closing collapsed block goes below it: the client reads the
    question last, under the "Batafsil" tap (2026-12-21: the targetolog put "Savol" before the block)."""
    end = len(lines)
    while end and not lines[end - 1].strip():
        end -= 1
    if not end or not lines[end - 1].endswith("||"):
        return lines
    start = end - 1
    while not lines[start].startswith("**>"):
        if start == 0 or not lines[start].startswith(">"):
            return lines
        start -= 1
    stop = start
    while stop and not lines[stop - 1].strip():
        stop -= 1
    first = stop
    while first and lines[first - 1].strip():
        first -= 1
    if first == stop or not QUESTION.match(lines[first]):
        return lines
    return lines[:first] + lines[start:end] + [""] + lines[first:stop] + lines[end:]


def expandable_quotes() -> bool:
    """Wrap the Telegram adapter's format_message once it is loaded; True when done."""
    global _quotes_patched
    if _quotes_patched:
        return True
    for name, mod in list(sys.modules.items()):
        if mod is None or "telegram" not in name or not name.endswith("adapter"):
            continue
        for cls in list(vars(mod).values()):
            if not (isinstance(cls, type) and "format_message" in vars(cls)
                    and getattr(cls, "MAX_MESSAGE_LENGTH", 0) == 4096):
                continue
            original = cls.format_message
            if not getattr(original, "uz_ui", False):
                def format_message(self, content, _original=original):
                    return close_expandable(_original(self, normalize_expandable(content)))

                format_message.uz_ui = True
                format_message.__wrapped__ = original
                cls.format_message = format_message
                logger.info("expandable quotes: %s.%s.format_message patched", name, cls.__name__)
            _quotes_patched = True
    return _quotes_patched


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
