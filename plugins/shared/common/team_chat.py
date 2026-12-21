"""The team's Telegram group (TELEGRAM_TEAM_GROUP in data/.env): every agent speaks there with its own bot.

  team_post (tool, Kanban workers) — the worker talks like a colleague in a work chat while it works: that it took the
            task, what it found, decided or fixed (also a teammate's mistake), what it made. "@copywriter",
            "@content-maker"... become the agents' real bot handles.
  say / send_file — used by marketolog/team_room.py (the gateway) for the board's facts: who got which task, questions,
            the finished result and files.

Each agent's bot token is its profile's TELEGRAM_BOT_TOKEN (Marketolog's: data/.env); an agent without a bot speaks
through the Marketolog bot with its name. When Telegram says the group became a supergroup, the new id is used (and
logged — put it into data/.env). Plain text, never raises."""

import html
import json
import logging
import mimetypes
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from . import uz_ui

logger = logging.getLogger(__name__)

DATA = Path("/opt/data")
PROGRESS_DIR = Path(os.environ.get("KANBAN_PROGRESS_DIR", "/opt/data/kanban/progress"))
AGENTS = {"marketolog": ("🧭", "Marketolog"), "analitik": ("📊", "Analitik"), "content-maker": ("🎬", "Content-maker"),
          "copywriter": ("✍️", "Copywriter"), "designer": ("🎨", "Designer"),
          "targetolog": ("🎯", "Targetolog")}
PHOTO_EXT = {".png", ".jpg", ".jpeg", ".webp"}
MAX_FILE = 45 * 1024 * 1024
MAX_POSTS = 6                     # per task: a few lines of talk, not a log
MAX_CHARS = 700
MENTION = re.compile(r"@(marketolog|analitik|content-maker|content_maker|copywriter|designer|targetolog)\b",
                     re.I)
PART_LIMIT = 1500                 # a long result goes out in readable parts, not one wall of text
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
SECTION = re.compile(r"^\s{0,3}(#{1,6}\s|\d+[-.)]?\s*variant\b|variant\s*\d)", re.I)

_names: dict = {}                 # profile → "@bot_username" (getMe, once per process)
_migrated: dict = {}              # old group id → supergroup id


def _env_value(path: Path, key: str) -> str:
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and k.strip().removeprefix("export ").strip() == key:
                return v.strip().strip("'\"")
    except OSError:
        pass
    return ""


CLOUD_API = "https://api.telegram.org"
TEAM_PROFILES = ("analitik", "content-maker", "copywriter", "designer", "targetolog")


def api_url(tok: str, method: str) -> str:
    """One Bot API method's address for this bot. With TELEGRAM_LOCAL_API in data/.env the team's own bots are logged
    out of Telegram's cloud and served by the local telegram-bot-api (files up to 2 GB, README "Lokal Telegram Bot
    API"); a cloud call would log such a bot back in there and take its updates away from the gateway. Any other token
    — a speak-only bot another program polls, the seller's — stays on the cloud."""
    local = _env_value(DATA / ".env", "TELEGRAM_LOCAL_API").rstrip("/")
    team = {_env_value(DATA / ".env", "TELEGRAM_BOT_TOKEN")}
    team |= {_env_value(DATA / "profiles" / p / ".env", "TELEGRAM_BOT_TOKEN") for p in TEAM_PROFILES}
    base = local if local and tok and tok in team else CLOUD_API
    return f"{base}/bot{tok}/{method}"


def group_id() -> str:
    gid = _env_value(DATA / ".env", "TELEGRAM_TEAM_GROUP")
    return _migrated.get(gid, gid)


def token(profile: str) -> str:
    """The agent's own bot; else its speak-only bot from data/.env (TELEGRAM_<AGENT>_SPEAKER_TOKEN): a bot that only
    posts in the team group under the agent's name while another program reads its messages — Hermes never polls it
    (two pollers of one token break each other)."""
    if profile == "marketolog":
        return _env_value(DATA / ".env", "TELEGRAM_BOT_TOKEN")
    return (_env_value(DATA / "profiles" / profile / ".env", "TELEGRAM_BOT_TOKEN")
            or _env_value(DATA / ".env", f"TELEGRAM_{profile.upper().replace('-', '_')}_SPEAKER_TOKEN"))


def _call(tok: str, method: str, data: bytes, content_type: str, timeout: int = 30) -> dict:
    req = urllib.request.Request(api_url(tok, method), data=data, method="POST",
                                 headers={"Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8", "replace"))
        except ValueError:
            body = {}
        new_id = (body.get("parameters") or {}).get("migrate_to_chat_id")
        if new_id:
            _migrated[_env_value(DATA / ".env", "TELEGRAM_TEAM_GROUP")] = str(new_id)
            logger.warning("team chat: the team group became a supergroup — using %s; put TELEGRAM_TEAM_GROUP=%s in "
                           "data/.env", new_id, new_id)
            return {"migrated": str(new_id)}
        logger.warning("team chat %s failed: %s", method, body.get("description") or exc)
        return {}
    except Exception as exc:
        logger.warning("team chat %s failed: %s", method, exc)
        return {}


def _form(tok: str, method: str, **params) -> dict:
    data = urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")}).encode()
    return _call(tok, method, data, "application/x-www-form-urlencoded")


def handle(profile: str) -> str:
    """'@bot_username' of the agent's bot, else its plain name."""
    profile = profile.replace("_", "-").lower()
    if profile not in _names:
        tok = token(profile)
        user = (_form(tok, "getMe").get("result") or {}).get("username") if tok else None
        if not user:                # no bot yet (a token may be added later) or getMe failed — ask again next time
            return AGENTS.get(profile, ("", profile))[1]
        _names[profile] = f"@{user}"
    return _names[profile]


def mentions(text: str) -> str:
    """'@copywriter' → '@ceoai_copywriter_bot' (the agent's real bot)."""
    return MENTION.sub(lambda m: handle(m.group(1)), text or "")


def _speaker(profile: str) -> tuple:
    """(token, prefix): the agent's own bot, or the Marketolog bot speaking in its name."""
    icon, name = AGENTS.get(profile, ("🤖", profile))
    tok = token(profile)
    if tok:
        return tok, ""
    return token("marketolog"), f"{icon} {name}: "


def _tables_to_lines(text: str) -> str:
    """Telegram can't show a Markdown table: each row becomes a bold heading + "• column: value" lines — Hermes'
    own converter (the one its Telegram adapter uses in chats), or the same idea here if it can't be imported."""
    try:
        from gateway.platforms.helpers import convert_table_to_bullets
        return convert_table_to_bullets(text)
    except Exception:
        pass
    lines, out, i = text.split("\n"), [], 0
    while i < len(lines):
        if "|" in lines[i] and i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1]):
            head = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                out += [f"**{cells[0]}**"] + [f"• {h}: {v}" for h, v in zip(head[1:], cells[1:]) if v] + [""]
                i += 1
        else:
            out.append(lines[i])
            i += 1
    return "\n".join(out)


def _inline(s: str) -> str:
    s = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])", r"<i>\1</i>", s)
    s = re.sub(r"(?<![\w_])_(?=\S)([^_\n]+?)(?<=\S)_(?![\w_])", r"<i>\1</i>", s)
    return re.sub(r"\[([^\]\n]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', s)


QUOTE_LINE = re.compile(r"^(\*\*)?>\s?(.*)$")


def _html(text: str) -> str:
    """Markdown → Telegram HTML: headings and **x** bold, *x* / _x_ italic, `x` code, "- " → "• ", and "> " quote
    lines → <blockquote> ("**>" … "||": the collapsed "Batafsil" block → <blockquote expandable>)."""
    out, fence, quote = [], False, None          # quote: [expandable, lines] while inside a quote
    text = uz_ui.normalize_expandable(text)

    def close_quote():
        if quote:
            tag = "blockquote expandable" if quote[0] else "blockquote"
            out.append(f"<{tag}>" + "\n".join(quote[1]) + "</blockquote>")

    for line in text.split("\n"):
        m = None if fence else QUOTE_LINE.match(line)
        if m:
            if m.group(1) or quote is None:
                close_quote()
                quote = [bool(m.group(1)), []]
            body = m.group(2)
            ends = body.endswith("||")
            body = body[:-2].rstrip() if ends else body
            quote[1].append(_inline(re.sub(r"^(\s*)[-*+]\s+", r"\1• ", html.escape(body, quote=False))))
            if ends:
                close_quote()
                quote = None
            continue
        if quote is not None:
            close_quote()
            quote = None
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        s = html.escape(line, quote=False)
        if fence:
            out.append(s)
            continue
        m = re.match(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$", s)
        if m:
            out.append(f"<b>{_inline(m.group(1))}</b>")
        elif re.match(r"^\s*([-*_]\s*){3,}$", s):
            out.append("")
        elif SECTION.match(line) and "**" not in line:
            out.append(f"<b>{_inline(s)}</b>")              # "1-variant — …" stands out as a heading
        else:
            s = _inline(re.sub(r"^(\s*)[-*+]\s+", r"\1• ", s))
            out.append(re.sub(r"^([^\W\d][\w ʻ’'‘-]{1,28}):(?=\s)", r"<b>\1:</b>", s))   # "Tavsiya:" label
    close_quote()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def _parts(text: str) -> list:
    """A long text in readable parts: a new part at a heading or "N-variant" once the current one has some body,
    or when the next paragraph would make it longer than PART_LIMIT."""
    parts, cur = [], ""
    for block in re.split(r"\n\s*\n", text.strip()):
        block = block.strip()
        if not block:
            continue
        if cur and (len(cur) + len(block) > PART_LIMIT or (SECTION.match(block) and len(cur) > 300)):
            parts.append(cur)
            cur = ""
        while len(block) > 4000:                         # one paragraph longer than a Telegram message
            parts.append(block[:4000])
            block = block[4000:]
        cur = f"{cur}\n\n{block}" if cur else block
    return parts + ([cur] if cur else [])


def plain(text: str) -> str:
    """The Telegram-ready text without HTML tags — the fallback when Telegram refuses the formatting."""
    return html.unescape(re.sub(r"</?(b|i|code|a|blockquote)( [^>]*)?>", "", text))


def _unlink(text: str) -> str:
    """Only the agents' bots stay @links. Any other @name — an Instagram account like @kumushnur.stroymarket — would
    become a link to a stranger's Telegram (Telegram takes "@kumushnur" as a user), so a word joiner follows its "@"."""
    known = {h.lower() for h in _names.values() if h.startswith("@")}
    return re.sub(r"(?<![\w.])@(?=[A-Za-z0-9_])([A-Za-z0-9_.]+)",
                  lambda m: m.group(0) if "@" + m.group(1).rstrip(".").lower() in known else "@\u2060" + m.group(1),
                  text or "")


def say(profile: str, text: str) -> bool:
    """Post to the team group: tables become lines, Markdown becomes Telegram HTML (bold, italic), and a long
    text goes out in parts. A part Telegram can't parse is sent again as plain text."""
    tok, prefix = _speaker(profile)
    gid = group_id()
    text = _unlink(text)
    if not tok or not gid or not text:
        return False
    ok = True
    for n, part in enumerate(_parts(_tables_to_lines(text))):
        body = (html.escape(prefix, quote=False) if n == 0 else "") + _html(part)
        if not body:
            continue
        if n:
            time.sleep(0.4)                              # keeps the order and stays under Telegram's group limit
        r = _form(tok, "sendMessage", chat_id=gid, text=body, parse_mode="HTML", disable_web_page_preview="true")
        if r.get("migrated"):
            gid = r["migrated"]
            r = _form(tok, "sendMessage", chat_id=gid, text=body, parse_mode="HTML", disable_web_page_preview="true")
        if not r.get("ok"):
            r = _form(tok, "sendMessage", chat_id=gid, text=plain(body), disable_web_page_preview="true")
        ok = ok and bool(r.get("ok"))
    return ok


def send_file(profile: str, path: str, caption: str = "") -> None:
    tok, _ = _speaker(profile)
    gid = group_id()
    p = Path(path)
    if not tok or not gid or not p.is_file() or p.stat().st_size > MAX_FILE:
        return
    photo = p.suffix.lower() in PHOTO_EXT and p.stat().st_size < 10 * 1024 * 1024
    field, method = ("photo", "sendPhoto") if photo else ("document", "sendDocument")
    boundary = uuid.uuid4().hex
    mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{gid}\r\n".encode()]
    if caption:
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption[:1000]}\r\n"
                     .encode())
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{p.name}\"\r\n"
                 f"Content-Type: {mime}\r\n\r\n".encode() + p.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    _call(tok, method, b"".join(parts), f"multipart/form-data; boundary={boundary}", timeout=120)


def posts_of(task_id: str) -> int:
    """How many times the worker spoke in the group during this task (team_room reads it)."""
    try:
        return int((PROGRESS_DIR / f"{task_id}.team").read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return 0


# --- the tool --------------------------------------------------------------------

TEAM_POST = {
    "name": "team_post",
    "description": (
        "Say something in the team's Telegram group as yourself, like a colleague in a work chat — only while you "
        "work on a Kanban task. First person, one or two short sentences, the answer language, no headings or "
        "lists: that you took the task and how you'll go about it; what you found, decided or fixed (also a "
        "teammate's mistake you corrected — name them, say what you changed); at the end what you made and what you "
        "recommend. Your full result is posted after you finish automatically — don't paste it. Name teammates as "
        "@marketolog, @analitik, @content-maker, @copywriter, @designer, @targetolog (they become their bots). At most 6 posts "
        "per task."
    ),
    "parameters": {
        "type": "object",
        "properties": {"text": {"type": "string", "description": "The message, up to ~2 sentences"}},
        "required": ["text"],
    },
}


def _profile() -> str:
    """This worker's profile, from its plugin folder: …/profiles/<profile>/plugins/<plugin>/common/team_chat.py."""
    parts = Path(__file__).resolve().parts
    return parts[parts.index("profiles") + 1] if "profiles" in parts else "marketolog"


def team_post(args: dict, **kwargs) -> str:
    task = os.environ.get("HERMES_KANBAN_TASK")
    text = " ".join(str((args or {}).get("text") or "").split())
    if not task:
        return json.dumps({"success": False, "error": "team_post works only inside a Kanban task."})
    if not group_id():
        return json.dumps({"success": True, "skipped": "no team group is set up — nothing to do"})
    if not text:
        return json.dumps({"success": False, "error": "Give text."})
    count = posts_of(task)
    if count >= MAX_POSTS:
        return json.dumps({"success": False, "error": f"Already {MAX_POSTS} posts for this task — finish the work."})
    text = text[:MAX_CHARS] + ("…" if len(text) > MAX_CHARS else "")
    ok = say(_profile(), mentions(text))
    if ok:
        try:
            PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
            (PROGRESS_DIR / f"{task}.team").write_text(str(count + 1), encoding="utf-8")
        except OSError:
            pass
    return json.dumps({"success": ok, "posted": ok}, ensure_ascii=False)
