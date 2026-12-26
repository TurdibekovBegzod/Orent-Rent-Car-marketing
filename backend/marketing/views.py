"""Marketing → Connections' API (Agentic's /api/marketing/readiness and /api/marketing/brands):

    GET  /api/marketing/readiness          the last check: what each brand lacks for ads, posts and Direct
    POST /api/marketing/readiness/check    ask Meta again, every brand (reads only; nothing is created or sent)
    GET  /api/marketing/brands             each brand's ids, and whether each token is saved (never a token)
    POST /api/marketing/brands/check       one saved brand checked with Meta
    POST /api/marketing/brands/try         a brand as typed in its dialog, checked before it is saved (nothing written)
    POST /api/marketing/brands/save        a brand added or changed: kept in the database, its own token sealed
    POST /api/marketing/brands/remove      a brand added here removed (one named in .env is changed there)
    GET  /api/marketing/app                the Meta app: App ID, whether the secret is saved, the verify token, the
                                           webhook's address and what it has received
    POST /api/marketing/app/save           its keys, sealed in the database (a field left empty keeps what is saved)
    POST /api/marketing/app/check          the App ID and secret, the verify token and the webhook asked of Meta (reads)
    POST /api/marketing/app/connect        the webhook written to Meta and every brand subscribed to its messages

Staff only (the panel's sign-in); every POST carries the CSRF header.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any, Callable, Dict, Mapping

from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import analytics
from . import bitrix
from . import guide
from . import brands as brand_store
from . import compare, hermes
from . import meta_app
from . import openrouter
from . import telegram
from .checks import SECTIONS, _company_direct
from .models import ReadinessReport

logger = logging.getLogger(__name__)

DEADLINE = 100                           # seconds: a section Meta has not answered by then is reported slow
_running = threading.Lock()              # one check at a time in this process: Meta's call limits are per hour
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="meta-check")


def _lang(request: HttpRequest) -> str:
    return "en" if request.GET.get("lang") == "en" else "uz"


def _say(request: HttpRequest, uz: str, en: str) -> str:
    return en if _lang(request) == "en" else uz


def _refuse(request: HttpRequest, status: int, code: str, uz: str, en: str) -> JsonResponse:
    return JsonResponse({"error": _say(request, uz, en), "code": code}, status=status)


def staff_only(view: Callable[..., JsonResponse]) -> Callable[..., JsonResponse]:
    def wrapped(request: HttpRequest, *args: Any, **kw: Any) -> JsonResponse:
        user = request.user
        if not (user.is_authenticated and user.is_active and user.is_staff):
            return _refuse(request, 401, "auth.required", "Avval tizimga kiring", "Sign in first")
        return view(request, *args, **kw)
    wrapped.__name__, wrapped.__doc__ = view.__name__, view.__doc__
    return wrapped


# what the checks take of the server's own settings: none of them a key (those are all on the page, sealed)
CONFIG = ("META_API_VERSION", "ADS_MAX_DAILY_BUDGET", "META_WEBHOOK_URL", "META_LEADFORM_PRIVACY_URL")


def dotenv() -> Dict[str, str]:
    """The server's own settings the checks read (CONFIG), with the firm's public addresses when it does not name
    them. No Meta key, id or brand is taken from .env."""
    env = {name: os.environ[name] for name in CONFIG if os.environ.get(name)}
    public = str(getattr(settings, "PUBLIC_URL", "") or "").rstrip("/")
    if public:
        env.setdefault("META_WEBHOOK_URL", f"{public}/api/instagram/webhook/")
        env.setdefault("META_LEADFORM_PRIVACY_URL", f"{public}/privacy")
    return env


def settings_env() -> Dict[str, str]:
    """What the checks read: those settings with the Meta app's keys and the brands saved on the page."""
    return brand_store.with_saved(dotenv())


def _run(env: Mapping[str, str], brand: str = "") -> Dict[str, Any]:
    """The four sections at once; each one's answer, or {"error", "code"} when it failed or Meta was too slow."""
    jobs = {name: _pool.submit(fn, env, brand) for name, fn in SECTIONS.items()}
    wait(jobs.values(), timeout=DEADLINE)
    out: Dict[str, Any] = {}
    for name, job in jobs.items():
        if not job.done():
            out[name] = {"error": f"no answer in {DEADLINE} s", "code": "slow"}
            continue
        try:
            out[name] = job.result()
        except Exception as exc:  # noqa: BLE001 — one section's failure is shown on its own, the rest still are
            logger.exception("Meta tekshiruvi %s yiqildi", name)
            out[name] = {"error": type(exc).__name__, "code": "failed"}
    return out


def _body(request: HttpRequest) -> Dict[str, Any]:
    try:
        data = json.loads(request.body or b"{}")
    except (UnicodeDecodeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _busy(request: HttpRequest) -> JsonResponse:
    return _refuse(request, 409, "check.running", "Tekshiruv allaqachon ketyapti: bir daqiqadan keyin qayta urinib ko'ring.",
                   "A check is already running: try again in a minute.")


@never_cache
@require_GET
@staff_only
def readiness(request: HttpRequest) -> JsonResponse:
    last = ReadinessReport.objects.order_by("-checked_at").first()
    data = last.data if last else None
    return JsonResponse(data if isinstance(data, dict) else {"checked_at": None})


@never_cache
@require_POST
@staff_only
def check_readiness(request: HttpRequest) -> JsonResponse:
    if not _running.acquire(blocking=False):
        return _busy(request)
    try:
        data = {"checked_at": timezone.localtime().isoformat(timespec="seconds"), **_run(settings_env())}
    finally:
        _running.release()
    report = ReadinessReport()
    report.data = data
    report.save()
    ReadinessReport.objects.exclude(pk=ReadinessReport.objects.order_by("-checked_at").first().pk).delete()
    logger.info("Meta ulanishlari tekshirildi (%s)", request.user.get_username())
    return JsonResponse(data)


@never_cache
@require_GET
@staff_only
def brands(request: HttpRequest) -> JsonResponse:
    return JsonResponse(brand_store.page(settings_env()))


@never_cache
@require_POST
@staff_only
def check_brand(request: HttpRequest) -> JsonResponse:
    env = settings_env()
    key = str(_body(request).get("brand") or "").strip().lower()
    if key not in brand_store.raw_brands(env):
        return _refuse(request, 404, "brands.no_brand", f"«{key}» brendi topilmadi.", f"No brand «{key}».")
    if not _running.acquire(blocking=False):
        return _busy(request)
    try:
        return JsonResponse({"brand": key, **_run(env, key)})
    finally:
        _running.release()


@never_cache
@require_POST
@staff_only
def try_brand(request: HttpRequest) -> JsonResponse:
    try:
        key, env = brand_store.tried(settings_env(), _body(request), _lang(request))
    except brand_store.BrandError as exc:
        return JsonResponse({"error": str(exc), "code": exc.code}, status=exc.status)
    if not _running.acquire(blocking=False):
        return _busy(request)
    try:
        return JsonResponse({"brand": key, **_run(env, key)})
    finally:
        _running.release()


def _forget(key: str) -> None:
    """A brand added, changed or removed: what the last check said of it no longer holds (a new brand may even get a
    removed one's key), so its rows leave the kept check; its card waits for the next one."""
    last = ReadinessReport.objects.order_by("-checked_at").first()
    if not last:
        return
    if not isinstance(last.data, dict):
        return
    data = dict(last.data)
    for part, answer in data.items():
        if isinstance(answer, dict) and isinstance(answer.get("brands"), list):
            data[part] = {**answer, "brands": [b for b in answer["brands"] if not (isinstance(b, dict) and b.get("key") == key)]}
    last.data = data
    last.save(update_fields=["sealed"])


@never_cache
@require_POST
@staff_only
def save_brand(request: HttpRequest) -> JsonResponse:
    try:
        done = brand_store.save(settings_env(), _body(request), _lang(request))
    except brand_store.BrandError as exc:
        return JsonResponse({"error": str(exc), "code": exc.code}, status=exc.status)
    _forget(done["key"])
    logger.info("Brend saqlandi: %s (%s)", done["key"], request.user.get_username())
    return JsonResponse(done)


@never_cache
@require_POST
@staff_only
def remove_brand(request: HttpRequest) -> JsonResponse:
    try:
        done = brand_store.remove(str(_body(request).get("key") or ""), _lang(request))
    except brand_store.BrandError as exc:
        return JsonResponse({"error": str(exc), "code": exc.code}, status=exc.status)
    _forget(done["key"])
    analytics.forget(done["key"])
    logger.info("Brend o'chirildi: %s (%s)", done["key"], request.user.get_username())
    return JsonResponse(done)


@never_cache
@require_GET
@staff_only
def app(request: HttpRequest) -> JsonResponse:
    return JsonResponse(meta_app.page(settings_env()))


@never_cache
@require_POST
@staff_only
def save_app(request: HttpRequest) -> JsonResponse:
    try:
        meta_app.save(settings_env(), _body(request), _lang(request))
    except brand_store.BrandError as exc:
        return JsonResponse({"error": str(exc), "code": exc.code}, status=exc.status)
    logger.info("Meta ilovasi kalitlari saqlandi (%s)", request.user.get_username())
    return JsonResponse({"ok": True, **meta_app.page(settings_env())})


@never_cache
@require_POST
@staff_only
def check_app(request: HttpRequest) -> JsonResponse:
    if not _running.acquire(blocking=False):
        return _busy(request)
    try:
        checks = _company_direct(settings_env())
    finally:
        _running.release()
    return JsonResponse({"checked_at": timezone.localtime().isoformat(timespec="seconds"), "checks": checks})


@never_cache
@require_POST
@staff_only
def connect_app(request: HttpRequest) -> JsonResponse:
    if not _running.acquire(blocking=False):
        return _busy(request)
    try:
        done = meta_app.connect(settings_env(), _lang(request))
    except brand_store.BrandError as exc:
        return JsonResponse({"error": str(exc), "code": exc.code}, status=exc.status)
    finally:
        _running.release()
    logger.info("Webhook ulandi (%s)", request.user.get_username())
    return JsonResponse(done)


@never_cache
@require_GET
@staff_only
def analytics_page(request: HttpRequest) -> JsonResponse:
    """Marketing → Analytics: the brand's last read from Meta at once; a new read starts in the background when that
    one is older than an hour (analytics.py)."""
    return JsonResponse(analytics.page(settings_env(), str(request.GET.get("brand") or "")[:120]))


@never_cache
@require_GET
@staff_only
def analytics_period(request: HttpRequest) -> JsonResponse:
    """Marketing → Analytics, the days chosen at the top: the brand between `since` and `until` (YYYY-MM-DD, both
    counted) and the same number of days before them, read from Meta now."""
    try:
        since, until = analytics.span_of(request.GET.get("since") or "", request.GET.get("until") or "")
    except analytics.SpanError as exc:
        uz, en = {
            "order": ("Boshlanish sanasi tugash sanasidan keyin bo'lmasin.", "The first day must not be after the last."),
            "future": ("Kelajakdagi kunlar tanlanmaydi.", "Days that have not come cannot be chosen."),
            "long": (f"Oraliq {analytics.MAX_SPAN} kundan oshmasin.", f"At most {analytics.MAX_SPAN} days at a time."),
        }.get(str(exc), ("Sanalar noto'g'ri.", "The dates are not right."))
        return _refuse(request, 400, f"span.{exc}", uz, en)
    return JsonResponse(analytics.period(settings_env(), str(request.GET.get("brand") or "")[:120], since, until))


@never_cache
@require_POST
@staff_only
def refresh_analytics(request: HttpRequest) -> JsonResponse:
    """Marketing → Analytics' refresh button: Meta is read again now (a minute after the last read at the soonest)."""
    done = analytics.refresh(settings_env(), str(_body(request).get("brand") or "")[:120])
    if done.get("refreshed"):
        logger.info("Analitika yangilanmoqda: %s (%s)", done.get("brand"), request.user.get_username())
    return JsonResponse(done)


@never_cache
@require_POST
@staff_only
def compare_analytics(request: HttpRequest) -> JsonResponse:
    """Marketing → Analytics' "compare now" button: the agent team watches and compares the videos anew."""
    done = analytics.compare(settings_env(), str(_body(request).get("brand") or "")[:120])
    if done["asked"]:
        logger.info("Raqobatchilar bilan solishtirish so'raldi: %s (%s)", done.get("brand"), request.user.get_username())
    return JsonResponse(done)


@never_cache
@require_GET
@staff_only
def telegram_bot(request: HttpRequest) -> JsonResponse:
    """Marketing → Connections → Telegram bot: what is saved of the bot, never its token (telegram.py)."""
    return JsonResponse(telegram.page())


@never_cache
@require_POST
@staff_only
def save_telegram(request: HttpRequest) -> JsonResponse:
    """The bot's token as typed: Telegram is asked (only reading) whether it is a bot's, then it is kept sealed."""
    try:
        done = telegram.save(_body(request), _lang(request))
    except brand_store.BrandError as exc:
        return JsonResponse({"error": str(exc), "code": exc.code}, status=exc.status)
    logger.info("Telegram bot saqlandi: @%s (%s)", (done.get("bot") or {}).get("username"), request.user.get_username())
    return JsonResponse({"ok": True, **done})


@never_cache
@require_POST
@staff_only
def check_telegram(request: HttpRequest) -> JsonResponse:
    try:
        return JsonResponse(telegram.check(_lang(request)))
    except brand_store.BrandError as exc:
        return JsonResponse({"error": str(exc), "code": exc.code}, status=exc.status)


@never_cache
@require_POST
@staff_only
def remove_telegram(request: HttpRequest) -> JsonResponse:
    telegram.remove()
    logger.info("Telegram bot o'chirildi (%s)", request.user.get_username())
    return JsonResponse({"ok": True, **telegram.page()})


@never_cache
@require_GET
@staff_only
def bot_users(request: HttpRequest) -> JsonResponse:
    """Bot users: nobody is listed until this server takes the bot's messages (telegram.people_page)."""
    return JsonResponse(telegram.people_page(_lang(request)))


@never_cache
@require_POST
@staff_only
def bot_users_action(request: HttpRequest, action: str) -> JsonResponse:
    """Bot users' changes: grant, change, auto, remove, hide, show (telegram.people_action)."""
    body = _body(request)
    done = _guide(request, lambda: telegram.people_action(action, body, request.user.get_username(), _lang(request)))
    if done.status_code == 200:
        logger.info("Bot foydalanuvchilari: %s %s (%s)", action, body.get("telegram_id", body.get("key")),
                    request.user.get_username())
    return done


@never_cache
@require_GET
@staff_only
def bot_user_conversation(request: HttpRequest) -> JsonResponse:
    """One person's conversation with the bot: what they wrote and what the agent answered."""
    return _guide(request, lambda: telegram.conversation({"telegram_id": request.GET.get("telegram_id")}, _lang(request)))


@csrf_exempt
@require_POST
def telegram_webhook(request: HttpRequest) -> JsonResponse:
    """Where Telegram sends the bot's messages (setWebhook from Connections). Only a call with the webhook's secret in
    its header is taken; the answer is at once (an agent's reply is written in the background)."""
    try:
        update = json.loads(request.body or b"{}")
    except (UnicodeDecodeError, ValueError):
        update = None
    if not isinstance(update, dict):
        return JsonResponse({"ok": False}, status=400)
    if not telegram.receive(request.headers.get("X-Telegram-Bot-Api-Secret-Token", ""), update):
        return JsonResponse({"ok": False}, status=403)
    return JsonResponse({"ok": True})


def _from_hermes(request: HttpRequest, do: Callable[[Dict[str, Any]], Dict[str, Any]]) -> JsonResponse:
    """A call of Hermes' plugin (hermes.py): only with this server's Hermes key, and only while Hermes runs the bot."""
    if not telegram.run_by_hermes():
        return JsonResponse({"ok": False}, status=404)
    if not hermes.authorized(request.headers.get("Authorization", "")):
        return JsonResponse({"ok": False}, status=403)
    try:
        body = json.loads(request.body or b"{}")
    except (UnicodeDecodeError, ValueError):
        body = None
    if not isinstance(body, dict):
        return JsonResponse({"ok": False}, status=400)
    return JsonResponse({"ok": True, **do(body)})


@csrf_exempt
@require_POST
def hermes_message(request: HttpRequest) -> JsonResponse:
    """A message someone wrote to the bot Hermes runs: kept, and answered with whether that person has access now."""
    return _from_hermes(request, hermes.message)


@csrf_exempt
@require_POST
def hermes_answer(request: HttpRequest) -> JsonResponse:
    """What Hermes answered someone: kept in their conversation on Bot users."""
    return _from_hermes(request, hermes.answer)


@csrf_exempt
@require_POST
def hermes_bot(request: HttpRequest) -> JsonResponse:
    """The bot saved here now, for Hermes to follow a change of it (its token goes only to a call with the Hermes key)."""
    return _from_hermes(request, hermes.bot)


@csrf_exempt
@require_POST
def hermes_competitors(request: HttpRequest) -> JsonResponse:
    """The competitors listed on the brand, for Hermes' analyst (usernames only)."""
    return _from_hermes(request, hermes.competitors)


@csrf_exempt
@require_POST
def hermes_funnel(request: HttpRequest) -> JsonResponse:
    """What the ads brought between two days (the #target funnel, sales, ROMI), for Hermes' analyst. Numbers only."""
    return _from_hermes(request, hermes.funnel)


@csrf_exempt
@require_POST
def hermes_idle(request: HttpRequest) -> JsonResponse:
    """The fleet's cars that stand idle (model, class, price, days), for Hermes' analyst: what to advertise."""
    return _from_hermes(request, hermes.idle)


@csrf_exempt
@require_POST
def hermes_compare_next(request: HttpRequest) -> JsonResponse:
    """Whether a comparison with the competitors is wanted now (compare.py): one asker gets the job."""
    return _from_hermes(request, compare.next_job)


@csrf_exempt
@require_POST
def hermes_compare_save(request: HttpRequest) -> JsonResponse:
    """The finished comparison, or why it was not made."""
    return _from_hermes(request, compare.save)


def _tga(name: str):
    """instagram/tga.py's handler by name (imported here: instagram imports this module)."""
    from instagram import ig_ai, tga, tga_lead

    return getattr({"lead": tga_lead, "tool": tga_lead, "memory": tga_lead, "ig_next": ig_ai, "ig_take": ig_ai,
                    "ig_answer": ig_ai}.get(name, tga), name)


@csrf_exempt
@require_POST
def hermes_tga(request: HttpRequest, action: str) -> JsonResponse:
    """The firm's Telegram account (Hermes' support bridge): message, begin, answer, staff, sent
    (instagram/tga.py), lead, tool (instagram/tga_lead.py); Instagram Direct through the same profile: ig_take, ig_answer
    (instagram/ig_ai.py)."""
    if action not in ("message", "begin", "lead", "tool", "memory", "answer", "staff", "sent", "ig_take", "ig_answer"):
        return JsonResponse({"ok": False}, status=404)
    return _from_hermes(request, _tga(action))


@csrf_exempt
@require_GET
def hermes_tga_outbox(request: HttpRequest, name: str = "outbox") -> JsonResponse:
    """What a bridge asks for every few seconds, also its sign of life: outbox (replies written on Marketing → Messages
    for the Telegram account), ig_next (Instagram customers to answer now)."""
    if not telegram.run_by_hermes():
        return JsonResponse({"ok": False}, status=404)
    if not hermes.authorized(request.headers.get("Authorization", "")):
        return JsonResponse({"ok": False}, status=403)
    return JsonResponse({"ok": True, **_tga(name)(request.GET)})


def _guide(request: HttpRequest, do: Callable[[], Dict[str, Any]], said: str = "") -> JsonResponse:
    try:
        done = do()
    except brand_store.BrandError as exc:
        return JsonResponse({"error": str(exc), "code": exc.code}, status=exc.status)
    if said:
        logger.info("Yo'riqnoma: %s (%s)", said, request.user.get_username())
    return JsonResponse(done)


@never_cache
@require_GET
@staff_only
def guide_page(request: HttpRequest) -> JsonResponse:
    """Marketing → Guide: every rule's line (guide.py)."""
    return JsonResponse(guide.page())


@never_cache
@require_GET
@staff_only
def guide_section(request: HttpRequest) -> JsonResponse:
    return _guide(request, lambda: guide.section(str(request.GET.get("name") or ""), _lang(request)))


@never_cache
@require_POST
@staff_only
def save_guide(request: HttpRequest) -> JsonResponse:
    body = _body(request)
    return _guide(request, lambda: guide.save(body, _lang(request)), "qoida o'zgardi" if body.get("name") else "qoida qo'shildi")


@never_cache
@require_POST
@staff_only
def guide_status(request: HttpRequest) -> JsonResponse:
    return _guide(request, lambda: guide.switch(_body(request), _lang(request)), "qoida yoqildi/o'chirildi")


@never_cache
@require_POST
@staff_only
def remove_guide(request: HttpRequest) -> JsonResponse:
    return _guide(request, lambda: guide.remove(_body(request), _lang(request)), "qoida o'chirildi")


@never_cache
@require_POST
@staff_only
def extract_guide(request: HttpRequest) -> JsonResponse:
    """A file's text for the rule dialog's box: the file's bytes are the request's body, read and not kept."""
    data = request.read(guide.MAX_FILE + 1)
    return _guide(request, lambda: guide.extract(data, str(request.GET.get("name") or ""), _lang(request)))


@never_cache
@require_POST
@staff_only
def connect_telegram(request: HttpRequest) -> JsonResponse:
    """The bot's messages sent to this server (setWebhook)."""
    done = _guide(request, lambda: telegram.connect(_lang(request)))
    if done.status_code == 200:
        logger.info("Telegram webhook ulandi (%s)", request.user.get_username())
    return done


@never_cache
@require_GET
@staff_only
def openrouter_page(request: HttpRequest) -> JsonResponse:
    """Marketing → Connections → OpenRouter: what is saved, never the key (openrouter.py)."""
    return JsonResponse(openrouter.page())


@never_cache
@require_GET
@staff_only
def openrouter_models(request: HttpRequest) -> JsonResponse:
    try:
        return JsonResponse({"models": openrouter.models()})
    except openrouter.OpenRouterError as exc:
        return _refuse(request, 502, "or.unreachable", f"OpenRouter modellar ro'yxatini bermadi: {exc}",
                       f"OpenRouter did not give its models: {exc}")


@never_cache
@require_POST
@staff_only
def save_openrouter(request: HttpRequest) -> JsonResponse:
    body = _body(request)
    done = _guide(request, lambda: openrouter.save(body, _lang(request)))
    if done.status_code == 200:
        logger.info("OpenRouter saqlandi: %s (%s)", body.get("model"), request.user.get_username())
    return done


@never_cache
@require_POST
@staff_only
def check_openrouter(request: HttpRequest) -> JsonResponse:
    return _guide(request, lambda: openrouter.check(_lang(request)))


@never_cache
@require_POST
@staff_only
def remove_openrouter(request: HttpRequest) -> JsonResponse:
    openrouter.remove()
    logger.info("OpenRouter o'chirildi (%s)", request.user.get_username())
    return JsonResponse(openrouter.page())


@never_cache
@require_GET
@staff_only
def bitrix_page(request: HttpRequest) -> JsonResponse:
    """Marketing → Connections → Bitrix24: what is saved, never the webhook's URL (bitrix.py)."""
    return JsonResponse(bitrix.page())


@never_cache
@require_POST
@staff_only
def save_bitrix(request: HttpRequest) -> JsonResponse:
    body = _body(request)
    done = _guide(request, lambda: bitrix.save(body, _lang(request)))
    if done.status_code == 200:
        logger.info("Bitrix24 saqlandi (%s)", request.user.get_username())
    return done


@never_cache
@require_POST
@staff_only
def check_bitrix(request: HttpRequest) -> JsonResponse:
    return _guide(request, lambda: bitrix.check(_lang(request)))


@never_cache
@require_POST
@staff_only
def remove_bitrix(request: HttpRequest) -> JsonResponse:
    bitrix.remove()
    logger.info("Bitrix24 o'chirildi (%s)", request.user.get_username())
    return JsonResponse(bitrix.page())
