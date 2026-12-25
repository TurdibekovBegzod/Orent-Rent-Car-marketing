"""Marketing → Analytics' "we and them": which topics the competitors spoke about and the brand did not, and the other
way round, found by the agent team itself (Hermes, marketolog/plugins/marketolog/marketolog/compare.py), which watches
the videos of both. This server only says when a comparison is wanted and keeps what came back, sealed.

    POST /api/hermes/compare/next   Hermes asks every minute: {"job": {...}} when the page's button was pressed or the
                                    last comparison is a week old, else {"job": null}. One job goes to one asker.
    POST /api/hermes/compare/save   the finished comparison: every topic with both sides' posts, or the error.

The posts keep their dates, so the page's two periods (30 and 7 days) are counted here from one comparison."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Mapping, Optional

from django.db.models import Q
from django.utils import timezone

from .models import CompetitorComparison

DAYS = 30
PERIODS = (30, 7)
EVERY = timedelta(days=7)
WORKING_FOR = timedelta(minutes=60)       # a job taken so long ago and not finished is given again
AFTER_ERROR = timedelta(hours=6)          # a failed one is tried again by itself only then
MAX_TOPICS = 40
MAX_POSTS = 60
SHOWN = 8                                 # topics listed on each side
LINK = re.compile(r"https://(?:www\.)?instagram\.com/[\w./-]+/?", re.ASCII)


def _handle(value: Any) -> str:
    return str(value or "").strip().lstrip("@").lower()


def _text(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _kept(row: Optional[CompetitorComparison]) -> Dict[str, Any]:
    data = row.data if row is not None and row.sealed else None
    return data if isinstance(data, dict) else {}


def _working(row: Optional[CompetitorComparison]) -> bool:
    """Asked for or being made now."""
    if row is None:
        return False
    return bool(row.asked_at or (row.taken_at and timezone.now() - row.taken_at < WORKING_FOR))


def _posts(posts: List[Dict[str, Any]], since: date) -> List[Dict[str, Any]]:
    return [p for p in posts if p["date"] >= since.isoformat()]


def _period(topics: List[Dict[str, Any]], days: int) -> Dict[str, Any]:
    """The topics of the last `days` days: both sides' counts, what only they did and what only we did."""
    since = timezone.localdate() - timedelta(days=days)
    rows, they, we = [], [], []
    for t in topics:
        ours, theirs = _posts(t["ours"], since), _posts(t["theirs"], since)
        if not ours and not theirs:
            continue
        rows.append({"topic": t["topic"], "ours": len(ours), "theirs": len(theirs)})
        side = theirs if not ours else ours if not theirs else None
        if side is None:
            continue
        side = sorted(side, key=lambda p: p["views"] or p["likes"] or 0, reverse=True)
        entry = {"topic": t["topic"], "what": t["what"], "count": len(side), "posts": side[:3]}
        if ours:
            we.append(entry)
        else:
            they.append({**entry, "idea": t["idea"], "accounts": sorted({p["username"] for p in side})})

    def weight(e: Dict[str, Any]) -> Any:
        return (len(e.get("accounts") or []), e["count"], sum(p["views"] or 0 for p in e["posts"]))

    rows.sort(key=lambda r: (r["ours"] + r["theirs"]), reverse=True)
    return {"topics": rows[:15], "they_only": sorted(they, key=weight, reverse=True)[:SHOWN],
            "we_only": sorted(we, key=weight, reverse=True)[:SHOWN]}


def page(key: str) -> Dict[str, Any]:
    """What the analytics page shows of the brand's comparison."""
    row = CompetitorComparison.objects.filter(key=key).first()
    data = _kept(row)
    made = row.made_at if row is not None else None
    out: Dict[str, Any] = {"made_at": timezone.localtime(made).isoformat(timespec="seconds") if made else None,
                           "working": _working(row), "error": "" if row is None else row.error, "periods": None}
    if data.get("topics") is not None:
        out["periods"] = {str(d): _period(data["topics"], d) for d in PERIODS}
        out.update({k: data.get(k, 0) for k in ("watched", "remembered", "unwatched")})
    return out


def ask(key: str) -> bool:
    """The page's button. False: one is on its way already."""
    row, _ = CompetitorComparison.objects.get_or_create(key=key, defaults={"sealed": ""})
    if _working(row):
        return False
    CompetitorComparison.objects.filter(pk=row.pk).update(asked_at=timezone.now(), error="")
    return True


def forget(key: str) -> None:
    CompetitorComparison.objects.filter(key=key).delete()


# ------------------------------------------------------------------ Hermes' side

def next_job(body: Mapping[str, Any]) -> Dict[str, Any]:
    """{"job": {"key", "competitors", "days"}} for the brand whose Instagram is the one Hermes is connected to."""
    from . import brands
    own = _handle(body.get("instagram"))
    found = brands.opened()[0]
    key = next((k for k, b in found.items() if own and _handle(b.get("instagram")) == own), None)
    if key is None and len(found) == 1:
        key = next(iter(found))
    rivals = [r for r in brands.listed(found[key].get("competitors")) if _handle(r) != own] if key else []
    if not rivals:
        return {"job": None}
    now = timezone.now()
    row, _ = CompetitorComparison.objects.get_or_create(key=key, defaults={"sealed": ""})
    free = Q(taken_at__isnull=True) | Q(taken_at__lt=now - WORKING_FOR)
    due = Q(asked_at__isnull=False)
    if not (row.error and row.tried_at and now - row.tried_at < AFTER_ERROR):
        due |= Q(made_at__isnull=True) | Q(made_at__lt=now - EVERY)
    taken = CompetitorComparison.objects.filter(free, due, pk=row.pk).update(taken_at=now, asked_at=None)
    if not taken:
        return {"job": None}
    return {"job": {"key": key, "competitors": rivals[: brands.MAX_COMPETITORS], "days": DAYS}}


def _post(p: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(p, dict) or not LINK.fullmatch(str(p.get("link") or "")):
        return None
    try:
        day = datetime.strptime(str(p.get("date") or "")[:10], "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None

    def number(name: str) -> Optional[int]:
        v = p.get(name)
        return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None

    return {"username": _text(p.get("username"), 60), "link": p["link"], "date": day, "views": number("views"),
            "likes": number("likes"), "caption": _text(p.get("caption"), 160), "watched": p.get("watched") is True}


def save(body: Mapping[str, Any]) -> Dict[str, Any]:
    """The comparison Hermes made, or why it could not ({"error"}): then the last good one stays."""
    row = CompetitorComparison.objects.filter(key=str(body.get("key") or "")[:40]).first()
    if row is None:
        return {"kept": False}
    row.taken_at, row.tried_at = None, timezone.now()
    topics = body.get("topics")
    if body.get("error") or not isinstance(topics, list):
        row.error = _text(body.get("error") or "no topics", 200)
        row.save()
        return {"kept": False}
    clean = []
    for t in topics[:MAX_TOPICS]:
        if not isinstance(t, dict) or not _text(t.get("topic"), 80):
            continue
        sides = {side: [p for p in map(_post, (t.get(side) if isinstance(t.get(side), list) else [])[:MAX_POSTS]) if p]
                 for side in ("ours", "theirs")}
        clean.append({"topic": _text(t["topic"], 80), "what": _text(t.get("what"), 500), "idea": _text(t.get("idea"), 500),
                      **sides})
    counts = {k: body[k] if isinstance(body.get(k), int) else 0 for k in ("watched", "remembered", "unwatched")}
    row.data = {"topics": clean, **counts}
    row.made_at, row.error = timezone.now(), ""
    row.save()
    return {"kept": True}
