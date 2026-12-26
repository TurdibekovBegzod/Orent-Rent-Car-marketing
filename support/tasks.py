"""The AI's answers, written by Celery workers (Redis is the queue): a slow answer or many customers at once hold up
nobody else, and nothing is lost when a process stops.

    celery -A tasks worker --pool threads --concurrency 8        (docker compose, service `worker`)

A task says only whose conversation is to be looked at: `answer("tg", 123)`. What was written waits in Redis (Telegram)
or on the panel (Instagram), so a task that comes twice, late or for nothing does no harm. One worker at a time has a
conversation. Where someone from the firm writes, the panel says how long the AI is to keep silent yet (30 minutes
after their message, and as long for them to answer what the person wrote meanwhile): the messages wait, those staff
answered leave, and the AI is then shown what was written without it. Telegram: when the person went on writing while
their answer was being written, it is not sent — one answer is written to it all (store.HOLDS times at most). When an answer fails (Hermes busy or down, the panel silent) it is tried again after RETRY, about 17
minutes in all; then, or two hours after it was written, the message is left to staff. Hermes takes 10 conversations at once for all its profiles:
SUPPORT_WORKERS stays below that."""

import base64
import os
import threading
import time
from pathlib import Path

from celery import Celery
from celery.signals import worker_ready

import hermes
import store
from hermes import log
from instagram import to_content            # here, not at the first message: celery has /app on its path only while it loads this

RETRY = (10, 30, 90, 300, 300, 300)         # seconds before each new try; after the last one the message is staff's
AT_MOST = 300                               # no task is put off longer (it looks again then): well inside the visibility timeout

app = Celery("support", broker=store.URL)
app.conf.update(
    task_default_queue=store.QUEUE, task_ignore_result=True, task_acks_late=True, task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1, worker_send_task_events=False, broker_connection_retry_on_startup=True,
    broker_connection_max_retries=None, broker_transport_options={"visibility_timeout": 900}, worker_hijack_root_logger=False,
    timezone="Asia/Tashkent")


@worker_ready.connect
def _ready(**_) -> None:
    def beat() -> None:
        while True:
            try:
                store.alive()
            except Exception as exc:  # noqa: BLE001 — follow_redis() deals with a lost Redis
                log.warning("no sign of life: %s", type(exc).__name__)
            time.sleep(15)
    threading.Thread(target=beat, daemon=True).start()
    store.follow_redis()


def schedule(channel: str, who: int, delay: float = 0) -> None:
    """A worker will look at this conversation after `delay` seconds (once, however often it is asked meanwhile)."""
    delay = min(max(0.0, delay), AT_MOST)
    if store.coming(channel, who, delay):
        try:
            answer.apply_async((channel, who), countdown=delay or None)
        except Exception:
            store.came(channel, who)
            raise


@app.task(name="answer")
def answer(channel: str, who: int) -> None:
    store.came(channel, who)
    again = look(channel, who)
    if again is not None:
        schedule(channel, who, again)


@app.task(name="card")
def card(channel: str, who: int) -> None:
    """The lead card of a conversation staff answer themselves, read by the panel (its interest bar, the managers'
    notice and the Bitrix24 deal follow): the AI is not there to have it read before its answer."""
    hermes.panel("POST", "lead", {"telegram_id": who} if channel == "tg" else {"contact": who}, None, 45)


def schedule_card(channel: str, who: int) -> None:
    if store.card_due(channel, who):
        card.apply_async((channel, who))


def look(channel: str, who: int):
    """The conversation answered, if it is to be; seconds until it is to be looked at again, or None."""
    with store.lock(channel, who) as mine:
        if not mine:
            return 3
        try:
            again = telegram(who) if channel == "tg" else instagram(who)
        except Exception as exc:  # noqa: BLE001 — logged only: the customer never sees a technical error
            return _failed(channel, who, f"{type(exc).__name__}: {exc}"[:300])
        if again is None:
            store.worked(channel, who)
        return again


class NotNow(Exception):
    """Hermes or the panel did not do its part: tried again."""


def _failed(channel: str, who: int, why: str):
    n = store.failed(channel, who)
    if n <= len(RETRY):
        log.warning("%s %s: not answered (%s), again in %d s", channel, who, why, RETRY[n - 1])
        return RETRY[n - 1]
    log.error("%s %s: left to staff after %d tries (%s)", channel, who, n, why)
    store.worked(channel, who)
    if channel == "tg":
        _dropped(who, store.pending(who))
    else:
        store.drop_item(who)
    return None


def _ask(channel: str, who: int, content: list, guide: str, lead) -> tuple:
    """(the answer, its mark in the hour's count): an answer that is then not sent is taken out of the count again
    (store.uncount) — the limit is on what goes out, and a customer who writes on must not use it up unanswered."""
    mark = store.count(channel, who)
    try:
        reply = hermes.ask_hermes(channel, who, content, guide, lead)
        if not reply:
            raise NotNow("no answer from Hermes")
        return reply, mark
    except Exception:
        store.uncount(channel, who, mark)
        raise


# ------------------------------------------------------------------ Telegram

def _remember(channel: str, who: int, guide: str, lead) -> None:
    """After an answer went out: when the panel says the conversation's notes are due (every 20 messages), the AI
    rewrites them and the transcript begins anew. A failure here never costs the customer their answer."""
    if not (lead or {}).get("memory_due"):
        return
    try:
        hermes.remember(channel, who, guide, lead, {"telegram_id": who} if channel == "tg" else {"contact": who})
    except Exception as exc:  # noqa: BLE001 — tried again with the next answer
        log.warning("%s %s: notes not rewritten: %s", channel, who, type(exc).__name__)


def _part(p: dict) -> dict:
    """A kept part as the model takes it: a photo lies in the inbox until then."""
    if p.get("type") != "photo":
        return p
    try:
        data = Path(p["path"]).read_bytes()
    except OSError:
        return {"type": "text", "text": "[Rasm yubordi, ochilmadi]"}
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(data).decode()}}


def _photos(items: list) -> None:
    for i in items:
        for p in i.get("parts") or []:
            if p.get("type") == "photo":
                Path(p["path"]).unlink(missing_ok=True)


def _dropped(who: int, items: list) -> None:
    store.drop(who, len(items))
    _photos(items)


def telegram(who: int):
    items = store.pending(who)
    if not items:
        return None
    now = time.time()
    quiet = items[-1]["at"] + store.wait() - now
    if quiet > 0:                                       # still writing: one answer to it all
        return quiet
    if items[-1]["at"] < now - store.STALE:
        log.info("tg %s: left to staff", who)
        _dropped(who, items)
        return None
    if store.human(who):                                # someone from the firm wrote here just now: the panel is being
        return 10                                       # told, and says then how long the AI is to wait
    rested = store.guarded()[1]
    wait = max(rested - now if rested else 0, store.room("tg", who))
    if wait > 0:
        return wait
    may = hermes.panel("POST", "begin", {"telegram_id": who, "ids": [i["id"] for i in items],
                                         "fresh": hermes.fresh("tg", who)})
    if may is None:
        raise NotNow("the panel did not answer")
    if not may.get("ai"):
        _dropped(who, items)
        return None
    silent = float(may.get("wait") or 0)                # staff write in this chat: the AI keeps silent that long yet
    upto = float(may.get("staff_at") or 0)
    theirs = next((k for k, i in enumerate(items) if i["at"] > upto), len(items))
    if theirs:                                          # written before staff's last message: staff answered those
        _dropped(who, items[:theirs])
        items = items[theirs:]
        log.info("tg %s: %d message(s) answered by staff", who, theirs)
        if (silent > 0 or not items) and store.card_due("tg", who):
            hermes.panel("POST", "lead", {"telegram_id": who}, None, 45)     # the lead card follows staff's chats too
        if not items:
            return None
    if silent > 0:
        return silent
    held = store.held(who)                              # an answer written and not sent: the person went on writing
    n = int(held.get("n") or 0) if 0 < int(held.get("n") or 0) < len(items) else 0
    began = time.time()
    store.typing(who, True)
    try:
        lead = hermes.panel("POST", "lead", {"telegram_id": who}, None, 45)
        seen = None if n else hermes.missed_part(may.get("missed"))      # held: it read that the first time
        content = [{"type": "text", "text": items[-1]["head"]}] + ([seen] if seen else []) + \
            ([{"type": "text", "text": hermes.HELD}] if n else []) + [_part(p) for i in items[n:] for p in i["parts"]]
        reply, mark = _ask("tg", who, content, str(may.get("guide") or ""), lead)
    finally:
        store.typing(who, False)
    # a person from the firm may have stepped in, or a manager taken the deal, meanwhile
    again = hermes.panel("POST", "begin", {"telegram_id": who, "check": True}) or {"ai": True}
    if not again.get("ai"):
        store.uncount("tg", who, mark)
        _dropped(who, items)
        log.info("tg %s: staff took it, not sent", who)
        return None
    if store.human(who) or again.get("wait"):
        store.uncount("tg", who, mark)
        log.info("tg %s: staff stepped in, not sent", who)
        return 5                                        # looked at again: what staff answered is theirs then
    more = len(store.pending(who)) - len(items)
    if more > 0 and int(held.get("times") or 0) < store.HOLDS:
        store.uncount("tg", who, mark)                  # not sent: not one of the hour's answers
        store.hold(who, len(items), int(held.get("times") or 0) + 1)
        log.info("tg %s: %d more message(s) while it was written: one answer to it all", who, more)
        return 0
    store.reply(who, len(items), reply, items[-1]["id"])
    _photos(items)
    _remember("tg", who, str(may.get("guide") or ""), lead)
    log.info("tg %s: answered %d message(s) in %.0f s", who, len(items), time.time() - began)
    return 0 if store.pending(who) else None


# ------------------------------------------------------------------ Instagram

def instagram(who: int):
    kept = store.item(who)                              # begun already, and failed or put off on the way
    if kept and kept["began"] < time.time() - store.STALE:
        log.info("ig %s: left to staff", who)
        store.drop_item(who)
        return None
    if not kept:
        wait = store.room("ig", who)
        if wait > 0:
            return wait
        got = hermes.panel("POST", "ig_take", {"contact": who, "fresh": hermes.fresh("ig", who)})
        if got is None:
            raise NotNow("the panel did not answer")
        if not got.get("item"):
            return None
        kept = {"item": got["item"], "guide": str(got.get("guide") or ""), "began": time.time()}
        store.keep_item(who, kept)
    if not kept.get("reply"):
        content = to_content(kept["item"])
        if not content:
            store.drop_item(who)
            return None
        lead = hermes.panel("POST", "lead", {"contact": who}, None, 45)
        kept["reply"], _ = _ask("ig", who, content, kept["guide"], lead)
        kept["lead"] = {k: lead.get(k) for k in ("memory", "memory_due")} if isinstance(lead, dict) else {}
        store.keep_item(who, kept)
    got = hermes.panel("POST", "ig_answer", {
        "contact": who, "message": kept["item"]["message"], "text": kept["reply"], "model": "hermes/support",
        "seconds": round(time.time() - kept["began"], 1)}, None, 60)
    if got is None:                                     # asked again it sends nothing twice: the panel knows what it sent
        raise NotNow("the panel did not answer")
    if got.get("result") == "limited":                  # Meta wants less for now: the same answer goes afterwards
        return max(1, float(got.get("seconds") or 0))
    store.drop_item(who)
    log.info("ig %s: %s in %.0f s", who, got.get("result"), time.time() - kept["began"])
    if got.get("result") == "sent":
        _remember("ig", who, kept["guide"], kept.get("lead"))
    return None
