import hmac
import json
import logging

from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from marketing.meta_app import setting

from .models import WebhookEvent
from .services import process_event, verify_signature, without_comments

logger = logging.getLogger(__name__)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def webhook(request):
    """Meta (Instagram) webhook.

    GET  — obunani tasdiqlash (hub.mode / hub.verify_token / hub.challenge).
    POST — hodisalar; X-Hub-Signature-256 imzosi App Secret bilan tekshiriladi.
    """
    if request.method == "GET":
        return _verify_subscription(request)

    secret = setting("META_APP_SECRET")          # entered on Marketing → Connections → Meta app, sealed in the DB
    if not secret:
        logger.error("App Secret kiritilmagan (Marketing → Ulanishlar → Meta ilovasi) — webhook so'rovi rad etildi")
        return HttpResponse("webhook not configured", status=503, content_type="text/plain")

    body = request.body
    if not verify_signature(body, request.headers.get("X-Hub-Signature-256"), secret):
        client_ip = request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR")
        logger.warning("Webhook imzosi noto'g'ri (IP: %s)", client_ip)
        return HttpResponseForbidden("invalid signature", content_type="text/plain")

    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, ValueError):
        return HttpResponseBadRequest("invalid json", content_type="text/plain")
    if not isinstance(payload, dict):
        return HttpResponseBadRequest("invalid payload", content_type="text/plain")

    # Comments under posts are not kept and not shown anywhere (the owner, 2026-12-26): they are taken out of what
    # Meta sent before anything is written, and a request with nothing else in it is only acknowledged.
    payload = without_comments(payload)
    if payload is None:
        return HttpResponse("EVENT_RECEIVED", content_type="text/plain")

    event = WebhookEvent.objects.create(
        object_type=str(payload.get("object") or "")[:32],
        payload=payload,
    )
    process_event(event)
    _profiles(payload)
    # Qayta ishlashda xato bo'lsa ham 200 qaytaramiz: hodisa saqlangan, admin paneldan qayta ishlash mumkin.
    return HttpResponse("EVENT_RECEIVED", content_type="text/plain")


def _verify_subscription(request):
    mode = request.GET.get("hub.mode")
    token = request.GET.get("hub.verify_token") or ""
    challenge = request.GET.get("hub.challenge") or ""
    expected = setting("META_VERIFY_TOKEN")

    if mode == "subscribe" and expected and hmac.compare_digest(token, expected):
        logger.info("Webhook obunasi tasdiqlandi")
        return HttpResponse(challenge, content_type="text/plain")
    logger.warning("Webhook tasdiqlash rad etildi (mode=%s)", mode)
    return HttpResponseForbidden("verification failed", content_type="text/plain")


def _profiles(payload: dict) -> None:
    """Yangi yozgan mijozning @username va ismi Meta'dan orqa fonda so'raladi (desk.fill_profile): javob kutmaydi."""
    from .desk import fill_later
    from .models import Contact

    ids = set()
    for entry in payload.get("entry") or []:
        for item in (entry.get("messaging") or []) if isinstance(entry, dict) else []:
            if not isinstance(item, dict):
                continue
            echo = bool((item.get("message") or {}).get("is_echo")) if isinstance(item.get("message"), dict) else False
            who = (item.get("recipient") if echo else item.get("sender")) or {}
            if isinstance(who, dict) and who.get("id"):
                ids.add(str(who["id"]))
    if ids:
        fill_later(Contact.objects.filter(igsid__in=ids, username="", profile_at__isnull=True)
                   .values_list("pk", flat=True))
