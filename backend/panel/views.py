"""The panel's pages — the site's home page (/) and its sign-in page (/login/) — and signing in (/api/auth/*).

The pages are the React build in panel/static/panel (frontend/, `npm run build`): Django sends their HTML after
checking who may open them. The API keeps the contract the pages were written for (Agentic's /api/auth/*):
JSON in and out, the session cookie, and the CSRF value sent back as the X-CSRF-Token header.
"""

import json
import logging
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token
from django.utils.http import urlencode
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

logger = logging.getLogger(__name__)

PANEL = f"{settings.PANEL_PREFIX}/"
SIGN_IN = f"{settings.PANEL_PREFIX}/login/"

# What a staff account may do on the panel (the pages hide what is not here).
PANEL_PERMISSIONS = [
    "marketing.view",
    "seller.view",
    "seller.answer",
    "seller.manage",
    "settings.manage",
    "people.manage",
]

# The pages load only their own files (no inline script; React sets styles through the DOM).
CSP = (
    "default-src 'self'; img-src 'self' data: https:; media-src 'self' https:; style-src 'self'; script-src 'self'; "
    "connect-src 'self'; "
    "font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


def _page(name: str) -> HttpResponse:
    path = Path(apps.get_app_config("panel").path) / "static" / "panel" / name
    try:
        html = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        logger.error("Panel sahifasi topilmadi: %s (frontend'da `npm run build` qiling)", path)
        return HttpResponse("Panel hali build qilinmagan.", status=503, content_type="text/plain; charset=utf-8")
    response = HttpResponse(html, content_type="text/html; charset=utf-8")
    response["Content-Security-Policy"] = CSP
    response["Cache-Control"] = "no-store"
    return response


def _may_open(user) -> bool:
    return bool(user.is_authenticated and user.is_active and user.is_staff)


@never_cache
@require_GET
def panel_page(request):
    if not _may_open(request.user):
        query = {"next": request.get_full_path()}
        if request.user.is_authenticated:
            query["denied"] = PANEL
        return HttpResponseRedirect(f"{SIGN_IN}?{urlencode(query)}")
    return _page("monitor.html")


@never_cache
@ensure_csrf_cookie
@require_GET
def login_page(request):
    return _page("login.html")


# ---------------------------------------------------------------- /api/auth/*


def _lang(request) -> str:
    return "en" if request.GET.get("lang") == "en" else "uz"


def _refuse(request, status: int, code: str, uz: str, en: str) -> JsonResponse:
    return JsonResponse({"error": en if _lang(request) == "en" else uz, "code": code}, status=status)


def _me(request) -> dict:
    user = request.user
    return {
        "realm": "staff",
        "id": user.pk,
        "name": user.get_full_name() or user.get_username(),
        "username": user.get_username(),
        "roles": ["admin"] if user.is_superuser else ["viewer"],
        "permissions": PANEL_PERMISSIONS if _may_open(user) else [],
        "departments": None,
        "must_change_password": False,
        "csrf": get_token(request),
        "local": False,
        "session_left": max(0, int(request.session.get_expiry_age())),   # seconds: the page signs out by itself then
    }


def _body(request) -> dict:
    try:
        data = json.loads(request.body or b"{}")
    except (UnicodeDecodeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


@never_cache
@ensure_csrf_cookie
@require_GET
def auth_state(request):
    return JsonResponse({
        "company": getattr(settings, "PANEL_COMPANY", "Orient Rent Car"),
        "lang": "uz",
        "local": False,
        "accounts": get_user_model().objects.filter(is_active=True, is_staff=True).exists(),
        "database": True,
        "signed_in": request.user.is_authenticated,
        "must_change_password": False,
        "csrf": get_token(request),
    })


@never_cache
@require_GET
def auth_me(request):
    if not request.user.is_authenticated:
        return _refuse(request, 401, "auth.required", "Avval tizimga kiring", "Sign in first")
    return JsonResponse(_me(request))


@never_cache
@require_POST
def auth_login(request):
    data = _body(request)
    login_name = str(data.get("login") or "").strip()
    password = str(data.get("password") or "")
    if not login_name or not password:
        return _refuse(request, 400, "auth.missing", "Login va parolni kiriting", "Enter your login and password")

    username = login_name
    if "@" in login_name:                                   # an e-mail: its account's user name
        found = get_user_model().objects.filter(email__iexact=login_name, is_active=True).first()
        if found:
            username = found.get_username()

    user = authenticate(request, username=username, password=password)
    if user is None or not _may_open(user):
        logger.warning("Panelga kirish rad etildi: %r (IP %s)", login_name[:64], request.META.get("HTTP_X_REAL_IP")
                       or request.META.get("REMOTE_ADDR"))
        return _refuse(request, 401, "auth.wrong", "Login yoki parol noto'g'ri", "Wrong login or password")
    login(request, user)
    answer = JsonResponse(_me(request))
    # The home page was a static page (nginx) before it became the panel, and browsers keep it without asking again:
    # signed in, the page goes to / and would show that old copy. This empties the browser's cache of this site.
    answer["Clear-Site-Data"] = '"cache"'
    return answer


@never_cache
@require_POST
def auth_logout(request):
    logout(request)
    return JsonResponse({"ok": True})


@never_cache
@require_POST
def auth_password(request):
    if not request.user.is_authenticated:
        return _refuse(request, 401, "auth.required", "Avval tizimga kiring", "Sign in first")
    data = _body(request)
    current = str(data.get("current") or "")
    new = str(data.get("new") or "")
    if not request.user.check_password(current):
        return _refuse(request, 400, "auth.current", "Hozirgi parol noto'g'ri", "The current password is wrong")
    try:
        validate_password(new, request.user)
    except ValidationError as exc:
        return JsonResponse({"error": " ".join(exc.messages), "code": "auth.weak"}, status=400)
    request.user.set_password(new)
    request.user.save(update_fields=["password"])
    update_session_auth_hash(request, request.user)
    return JsonResponse({"ok": True})
