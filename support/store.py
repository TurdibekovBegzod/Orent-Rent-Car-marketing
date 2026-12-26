"""What the support processes share, in Redis (kept on disk there): who waits for an answer, whose answer is being
written (or was, and is held back), the answers on their way out, where a person from the firm wrote a moment ago, and
the limits.

A conversation is (channel, who): ("tg", Telegram's user id) or ("ig", the customer's number on the panel).

    python /app/store.py       the queue as it is now (docker exec marketolog-worker …)"""

import json
import logging
import os
import threading
import time
import uuid
from contextlib import contextmanager

import redis

log = logging.getLogger("support")

URL = os.environ.get("REDIS_URL") or f"redis://:{os.environ.get('REDIS_PASSWORD', '')}@redis:6379/0"
QUEUE = "answers"
HUMAN = 120                                 # a person from the firm wrote in a chat: no AI answer goes there for this long.
#                                             Only until the panel knows of that message: how long the AI then keeps
#                                             silent (30 minutes) is the panel's to say (its seller.silent_until)
CARD_EVERY = 600                            # a chat staff answer themselves: its lead card is read at most this often
HOLDS = 2                                   # so many times an answer is held back for what the person wrote meanwhile
SESSION_IDLE = int(float(os.environ.get("SUPPORT_SESSION_IDLE_DAYS", "3")) * 86400)
STALE = 2 * 3600                            # a message this old is not answered by the AI any more: staff do
SEEN = 7 * 86400
LOCK = 60                                   # a conversation's lock, renewed while its worker lives
# AI answers an hour: (all chats of the channel together, one chat). Telegram's are its account's guard against being
# limited as spam; Instagram's only stop a runaway
LIMITS = {"tg": (int(os.environ.get("SUPPORT_MAX_PER_HOUR", "120")), int(os.environ.get("SUPPORT_MAX_PER_CHAT_HOUR", "15"))),
          "ig": (int(os.environ.get("SUPPORT_IG_MAX_PER_HOUR", "600")), int(os.environ.get("SUPPORT_IG_MAX_PER_CHAT_HOUR", "30")))}

r = redis.Redis.from_url(URL, decode_responses=True, socket_timeout=30, socket_connect_timeout=5, health_check_interval=30)


def _json(value):
    try:
        return json.loads(value) if value else None
    except ValueError:
        return None


# ------------------------------------------------------------------ one worker a conversation

@contextmanager
def lock(channel: str, who: int):
    """True for the one worker that has the conversation now. Renewed while it works; its death frees it in LOCK seconds."""
    key, token = f"lock:{channel}:{who}", uuid.uuid4().hex
    if not r.set(key, token, nx=True, ex=LOCK):
        yield False
        return
    over = threading.Event()

    def renew() -> None:
        while not over.wait(LOCK / 3):
            try:
                if r.get(key) == token:
                    r.expire(key, LOCK)
            except redis.RedisError as exc:
                log.warning("lock not renewed: %s", type(exc).__name__)

    threading.Thread(target=renew, daemon=True).start()
    try:
        yield True
    finally:
        over.set()
        if r.get(key) == token:
            r.delete(key)


def coming(channel: str, who: int, delay: float) -> bool:
    """Marks that a worker will look at this conversation; False: one is to already."""
    return bool(r.set(f"due:{channel}:{who}", "1", nx=True, ex=int(delay) + 60))


def came(channel: str, who: int) -> None:
    r.delete(f"due:{channel}:{who}")


# ------------------------------------------------------------------ Telegram: messages in, answers out

def seen(chat: int, message: int) -> bool:
    return bool(r.exists(f"seen:{chat}:{message}"))


def push(chat: int, item: dict) -> None:
    """A message to be answered: {"id", "at", "parts", "head"}."""
    with r.pipeline() as p:
        p.rpush(f"pending:tg:{chat}", json.dumps(item))
        p.expire(f"pending:tg:{chat}", STALE + 3600)
        p.set(f"seen:{chat}:{item['id']}", "1", ex=SEEN)
        p.execute()


def pending(chat: int) -> list:
    return [x for x in map(_json, r.lrange(f"pending:tg:{chat}", 0, -1)) if x]


def drop(chat: int, n: int) -> None:
    with r.pipeline() as p:
        p.ltrim(f"pending:tg:{chat}", n, -1)
        p.delete(f"held:tg:{chat}")
        p.execute()


def held(chat: int) -> dict:
    """{"n", "times"}: an answer to the first n waiting messages was written and not sent, because the person went on
    writing (times: how often by now); {} when there is none."""
    got = _json(r.get(f"held:tg:{chat}"))
    return got if isinstance(got, dict) else {}


def hold(chat: int, n: int, times: int) -> None:
    r.set(f"held:tg:{chat}", json.dumps({"n": n, "times": times}), ex=STALE)


def card_due(channel: str, who: int) -> bool:
    """True once in CARD_EVERY for a conversation: its lead card may be read now."""
    return bool(r.set(f"card:{channel}:{who}", "1", nx=True, ex=CARD_EVERY))


def waiting() -> list:
    """The Telegram chats with messages not answered yet."""
    return [int(k.rsplit(":", 1)[1]) for k in r.scan_iter("pending:tg:*", count=200)]


def reply(chat: int, n: int, text: str, last: int) -> None:
    """The answer to the first n messages: they leave, it goes out (one step, so neither is lost)."""
    with r.pipeline() as p:
        p.ltrim(f"pending:tg:{chat}", n, -1)
        p.delete(f"held:tg:{chat}")
        p.rpush("out:tg", json.dumps({"chat": chat, "text": text, "last": last, "at": time.time()}))
        p.execute()


def next_reply(seconds: int = 5):
    """(the raw entry, the answer) to send now; kept aside until done() or back()."""
    raw = r.blmove("out:tg", "out:tg:sending", seconds, "LEFT", "RIGHT")
    return raw, _json(raw)


def done(raw: str) -> None:
    r.lrem("out:tg:sending", 1, raw)


def back(raw: str, item: dict) -> None:
    """What is left of an answer, first in line again."""
    with r.pipeline() as p:
        p.lpush("out:tg", json.dumps(item))
        p.lrem("out:tg:sending", 1, raw)
        p.execute()


def recover() -> int:
    """Answers taken for sending when the bridge stopped: in line again."""
    n = 0
    while r.lmove("out:tg:sending", "out:tg", "RIGHT", "LEFT"):
        n += 1
    return n


def mark_ours(chat: int, message: int) -> None:
    """A message this bridge sent: not mistaken for one typed in the app."""
    r.set(f"ours:{chat}:{message}", "1", ex=SEEN)


def ours(chat: int, message: int) -> bool:
    return bool(r.exists(f"ours:{chat}:{message}"))


def typing(chat: int, on: bool) -> None:
    r.zadd("typing", {str(chat): time.time() + 300}) if on else r.zrem("typing", str(chat))


def who_types() -> list:
    r.zremrangebyscore("typing", 0, time.time())
    return [int(x) for x in r.zrange("typing", 0, 50)]


# ------------------------------------------------------------------ Instagram: what the panel handed over

def item(who: int):
    return _json(r.get(f"item:ig:{who}"))


def keep_item(who: int, value: dict) -> None:
    r.set(f"item:ig:{who}", json.dumps(value), ex=STALE + 600)


def drop_item(who: int) -> None:
    r.delete(f"item:ig:{who}")


VIDEO_KEPT = 24 * 3600            # a video sent without a word waits this long for the customer to say what it is for


def video(who: int):
    """The video this customer sent without a word and that was not looked at yet: {"url", "name", "seen"}."""
    return _json(r.get(f"video:ig:{who}"))


def keep_video(who: int, value: dict) -> None:
    r.set(f"video:ig:{who}", json.dumps(value), ex=VIDEO_KEPT)


def drop_video(who: int) -> None:
    r.delete(f"video:ig:{who}")


# ------------------------------------------------------------------ failures, sessions, a person from the firm, limits

def failed(channel: str, who: int) -> int:
    """How many times in a row this conversation's answer has failed."""
    with r.pipeline() as p:
        p.incr(f"fail:{channel}:{who}")
        p.expire(f"fail:{channel}:{who}", 3600)
        return int(p.execute()[0])


def worked(channel: str, who: int) -> None:
    r.delete(f"fail:{channel}:{who}")


def session(key: str) -> str:
    """The conversation's Hermes transcript; '' after SESSION_IDLE of silence."""
    return r.get(f"session:{key}") or ""


def keep_session(key: str, value: str) -> None:
    r.set(f"session:{key}", value, ex=SESSION_IDLE)


def drop_session(key: str) -> None:
    """The conversation starts on a clean transcript next time (its notes and last messages come with it)."""
    r.delete(f"session:{key}")


def human(chat: int) -> bool:
    return bool(r.exists(f"human:{chat}"))


def human_took_over(chat: int, seconds: float = HUMAN) -> None:
    r.set(f"human:{chat}", "1", ex=max(1, int(min(seconds, HUMAN))))


def rest(reason: str, seconds: float) -> None:
    """The AI stops answering on Telegram for a while (the panel shows why); messages keep reaching the panel."""
    until = time.time() + seconds
    if until > guarded()[1]:
        r.set("guard:tg", json.dumps({"reason": reason, "until": until}), ex=max(1, int(seconds)))
    log.warning("AI paused for %.0f min: %s", seconds / 60, reason)


def guarded() -> tuple:
    """(why, until) while the AI rests after Telegram's warning; ("", 0) otherwise."""
    got = _json(r.get("guard:tg")) or {}
    until = float(got.get("until") or 0)
    return (str(got.get("reason") or ""), until) if until > time.time() else ("", 0.0)


def _free_at(key: str, limit: int, now: float) -> float:
    r.zremrangebyscore(key, 0, now - 3600)
    if r.zcard(key) < limit:
        return 0.0
    oldest = r.zrange(key, -limit, -limit, withscores=True)
    return oldest[0][1] + 3600 if oldest else 0.0


def full(channel: str) -> tuple:
    """(why, until) while the channel's hourly limit is reached."""
    until = _free_at(f"sent:{channel}", LIMITS[channel][0], time.time())
    return (f"soatiga {LIMITS[channel][0]} ta javob chegarasi, navbat kutyapti", until) if until else ("", 0.0)


def room(channel: str, who: int) -> float:
    """Seconds until the AI may answer here again; 0: now."""
    now = time.time()
    until = max(_free_at(f"sent:{channel}", LIMITS[channel][0], now),
                _free_at(f"sent:{channel}:{who}", LIMITS[channel][1], now))
    return max(1.0, until - now) if until else 0.0


def count(channel: str, who: int) -> str:
    """This answer in the hour's count, from before it is written (many are at once)."""
    mark, now = uuid.uuid4().hex, time.time()
    with r.pipeline() as p:
        for key in (f"sent:{channel}", f"sent:{channel}:{who}"):
            p.zadd(key, {mark: now})
            p.expire(key, 3700)
        p.execute()
    return mark


def uncount(channel: str, who: int, mark: str) -> None:
    r.zrem(f"sent:{channel}", mark)
    r.zrem(f"sent:{channel}:{who}", mark)


# ------------------------------------------------------------------ settings and signs of life

def set_wait(seconds: float) -> None:
    r.set("wait", seconds)


def wait() -> float:
    return float(r.get("wait") or os.environ.get("SUPPORT_DEBOUNCE", "4"))


def alive() -> None:
    r.set("alive:worker", "1", ex=60)


def worker_alive() -> bool:
    return bool(r.exists("alive:worker"))


def follow_redis(every: float = 15, times: int = 5) -> None:
    """Ends the process when Redis is not reached for a while: these containers live in Hermes' network, and after it is
    made anew only a start of their own (docker does it) puts them back in it."""
    def look() -> None:
        lost = 0
        while True:
            time.sleep(every)
            try:
                r.ping()
                lost = 0
            except redis.RedisError:
                lost += 1
                log.warning("Redis not reached (%d)", lost)
                if lost >= times:
                    log.error("Redis lost: starting anew")
                    os._exit(1)
    threading.Thread(target=look, daemon=True).start()


def import_old(data) -> None:
    """The bridges' state files from before Redis, once: people who took over, and the Hermes transcripts."""
    if not r.set("imported", "1", nx=True):
        return
    for name, key in (("state.json", "tg-firm"), ("state-instagram.json", "ig-firm")):
        try:
            old = json.loads((data / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        now = time.time()
        if key == "tg-firm":
            for chat, until in (old.get("human") or {}).items():
                if float(until) > now:
                    human_took_over(int(chat), float(until) - now)
            guard = old.get("guard") or {}
            if float(guard.get("until") or 0) > now:
                rest(str(guard.get("reason") or ""), float(guard["until"]) - now)
        for who, got in (old.get("sessions") or {}).items():
            left = SESSION_IDLE - (now - float(got.get("t") or 0))
            if left > 0 and got.get("id"):
                r.set(f"session:{key}-{who}", got["id"], ex=int(left) + 1)
        log.info("%s taken over", name)


def state() -> dict:
    count_of = lambda pattern: sum(1 for _ in r.scan_iter(pattern, count=500))  # noqa: E731
    return {"worker": worker_alive(), "tasks waiting": r.llen(QUEUE), "being answered": count_of("lock:*"),
            "telegram chats waiting": len(waiting()), "answers to send": r.llen("out:tg") + r.llen("out:tg:sending"),
            "failing": count_of("fail:*"), "last hour": {c: r.zcard(f"sent:{c}") for c in LIMITS},
            "resting": guarded()[0]}


if __name__ == "__main__":
    print(json.dumps(state(), ensure_ascii=False, indent=1))
