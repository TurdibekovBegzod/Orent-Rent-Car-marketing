"""Live progress of a Kanban worker, for the user's chat. A worker runs as its own process with HERMES_KANBAN_TASK set;
before each meaningful tool call (pre_tool_call hook) it appends one short human line to
/opt/data/kanban/progress/<task_id>.jsonl — "Instagram'dan @brand_uz ma'lumotlarini olyapti". The Marketolog
plugin (live_status.py, in the gateway) turns these lines into one Telegram status message and keeps "typing…" on.
Outside a Kanban worker (CLI, Telegram chat) nothing is written. Never raises, never blocks a tool."""

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

PROGRESS_DIR = Path(os.environ.get("KANBAN_PROGRESS_DIR", "/opt/data/kanban/progress"))
SKIP = {"tool_search", "tool_describe", "skills_list", "skill_view", "todo", "memory", "session_search", "clarify",
        "read_file", "search_files", "kanban_show", "kanban_heartbeat", "kanban_complete", "kanban_comment",
        "kanban_block", "kanban_list", "kanban_attachments", "content_find"}
_last = {"t": 0.0, "text": ""}


def _short(value, limit: int = 60) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def _site(url: str) -> str:
    try:
        host = urlparse(str(url)).netloc.lower().removeprefix("www.")
    except Exception:
        return ""
    for key, name in (("instagram", "Instagram"), ("youtu", "YouTube"), ("tiktok", "TikTok"), ("fbcdn", "Facebook"),
                      ("facebook", "Facebook"), ("t.me", "Telegram")):
        if key in host:
            return name
    return host


def label(tool: str, args: dict) -> "str | None":
    """One short Uzbek line saying what the agent is doing now, or None for internal tools."""
    a = args or {}
    if tool in SKIP:
        return None
    user = "@" + str(a.get("username") or "").lstrip("@") if a.get("username") else ""
    if tool == "video_watch":
        site = _site(a.get("url"))
        return f"{site + ' ' if site else ''}videosini ko‘ryapti" + (" (chuqur tahlil)" if a.get("analysis") == "deep" else "")
    if tool == "video_study":
        return "uzun videoni Gemini bilan o‘rganyapti"
    if tool == "instagram_profile":
        names = a.get("usernames") or []
        names = names if isinstance(names, list) else [names]
        return "Instagram profillarini olyapti: " + _short(", ".join("@" + str(n).lstrip("@") for n in names))
    if tool == "instagram_insights":
        return ("Instagram post statistikasini olyapti" if a.get("post")
                else "Instagram akkaunt statistikasini olyapti (rasmiy API)")
    if tool in ("instagram_posts", "instagram_reels"):
        what = "Reels'larini" if tool == "instagram_reels" else "postlarini"
        return f"Instagram'dan {user} {what} olyapti" + (" (izohlar bilan)" if a.get("comments") else "")
    if tool == "youtube_search":
        return "YouTube'dan qidiryapti: " + _short(a.get("query"))
    if tool == "youtube_channel":
        return "YouTube kanalini olyapti: " + _short(a.get("channel"))
    if tool == "meta_ads":
        target = a.get("page") or a.get("query")
        return "Meta reklama kutubxonasidan reklamalarni olyapti: " + _short(target)
    if tool == "ads_report":
        return "reklama kabineti natijalarini olyapti" + (" (segmentlar kesimida)" if a.get("breakdown") else "")
    if tool == "ads_check":
        return "reklamani yoqsa bo‘ladimi — sinab ko‘ryapti (hech narsa yaratilmaydi, pul sarflanmaydi)"
    if tool == "ads_pause":
        return "reklamani to‘xtatyapti"
    if tool == "ads_boost_prepare":
        return "postni reklamaga tayyorlayapti (to‘xtatilgan holatda, pul sarflanmaydi)"
    if tool == "web_search":
        return "internetda qidiryapti: " + _short(a.get("query"))
    if tool in ("web_extract", "web_fetch"):
        urls = a.get("urls") or [a.get("url")]
        return "sahifani o‘qiyapti: " + _short(", ".join(_site(u) or str(u) for u in urls if u), 50)
    if tool == "vision_analyze":
        return "kadrlar va rasmlarni ko‘ryapti"
    if tool == "lesson_find":
        return "kutubxonadan o‘rganilgan usullar va kitob boblarini olyapti"
    if tool == "book_ingest":
        return "kitobni o‘qib, kutubxonaga saqlayapti"
    if tool == "lesson_save":
        return "darslikni kutubxonaga saqlayapti"
    if tool == "book_delete":
        return "kutubxonadan o‘chiryapti"
    if tool == "document_read":
        return "yuborilgan faylni o‘qiyapti"
    if tool in ("document_create", "content_export"):
        fmt = str(a.get("format") or "").upper()
        return f"{fmt + ' ' if fmt else ''}fayl tayyorlayapti"
    if tool == "spreadsheet_create":
        return "Excel jadval va dashboard tayyorlayapti"
    if tool == "content_plan_save":
        return "content planni bazaga saqlayapti"
    if tool == "content_script_save":
        return "tayyor matnni bazaga saqlayapti: " + _short(a.get("title"), 50) if a.get("title") else "tayyor matnni bazaga saqlayapti"
    if tool == "content_note_save":
        return "o‘rganilganini bazaga yozyapti: " + _short(a.get("title"), 50) if a.get("title") else "o‘rganilganini bazaga yozyapti"
    if tool == "kanban_create":
        return f"@{a.get('assignee')} uchun vazifa yaratyapti: " + _short(a.get("title"), 50)
    if tool == "image_generate":
        return "AI bilan rasm yaratyapti"
    if tool == "text_to_speech":
        return "ovoz yaratyapti"
    if tool == "design_text_layer":
        return "rasmga matn va logo qo‘yyapti"
    if tool == "design_check":
        return "dizaynni formatlarda tekshiryapti"
    if tool == "design_carousel_slice":
        return "karusel slaydlarini kesyapti"
    if tool == "video_fetch":
        site = _site(a.get("source")) if str(a.get("source") or "").startswith("http") else ""
        return f"{site + ' dan ' if site else ''}videoni olyapti (montaj uchun)"
    if tool == "video_transcript":
        return "videodagi gaplarni matnga aylantiryapti (subtitr uchun)"
    if tool == "video_frames":
        return "kadrni saqlayapti" if a.get("save_at") is not None else "video kadrlarini ko‘ryapti"
    if tool == "voice_speak":
        return "matnni asoschi ovozida o‘qityapti"
    if tool == "client_reels":
        return "akkauntdagi Reels'larni olyapti (yuz va ovoz uchun)"
    if tool == "montage_clip":
        try:
            secs = int(float(a.get("end")) - float(a.get("start")))
            return f"montaj qilyapti: {secs} soniyalik Reels"
        except (TypeError, ValueError):
            return "montaj qilyapti: Reels"
    if tool == "montage_assemble":
        n = len(a.get("items") or [])
        return f"montaj qilyapti: {n} ta kadrdan Reels yig‘yapti" if n else "montaj qilyapti: Reels yig‘yapti"
    if tool == "montage_check":
        return "tayyor videoni tekshiryapti"
    if tool == "video_generate":
        return "AI video narxini hisoblayapti" if a.get("estimate") else "Higgsfield'da AI video klip yaratyapti"
    return None


def record(tool: str, args: dict) -> None:
    task = os.environ.get("HERMES_KANBAN_TASK")
    if not task:
        return
    calls = (args or {}).get("calls") if tool == "tool_call" else None    # deferred tools come batched
    for name, arguments in ([(c.get("name"), c.get("arguments") or {}) for c in calls if isinstance(c, dict)]
                            if isinstance(calls, list) else [(tool, args)]):
        text = label(str(name or ""), arguments if isinstance(arguments, dict) else {})
        now = time.time()
        if not text or (text == _last["text"] and now - _last["t"] < 60):
            continue
        _last.update(t=now, text=text)
        try:
            PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
            with open(PROGRESS_DIR / f"{task}.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"t": now, "text": text}, ensure_ascii=False) + "\n")
        except Exception:
            pass


def pre_tool_call(tool_name: str = "", args=None, **kwargs):
    """Hermes hook (observer): returns None, so the tool always runs."""
    try:
        record(tool_name, args if isinstance(args, dict) else {})
    except Exception:
        pass
    return None
