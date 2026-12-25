"""
Orient Rent Car backend sozlamalari.

Barcha maxfiy va muhitga bog'liq qiymatlar muhit o'zgaruvchilaridan olinadi.
Serverda ular /srv/rentcar/.env faylida turadi (systemd EnvironmentFile,
CLI uchun /srv/rentcar/manage o'rami DJANGO_ENV_FILE orqali beradi).
Lokal ishlab chiqishda backend/.env fayli (agar bo'lsa) avtomatik o'qiladi.
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Oddiy .env o'quvchi: KEY=VALUE qatorlari, # izohlar. Mavjud o'zgaruvchilarni bosmaydi."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(Path(os.environ.get("DJANGO_ENV_FILE") or BASE_DIR / ".env"))


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY o'rnatilmagan (production rejimida majburiy).")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "instagram",
    "panel",
    "marketing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Ma'lumotlar bazasi: POSTGRES_DB berilsa PostgreSQL, aks holda lokal SQLite.
# Serverda PostgreSQL unix socket orqali "peer" autentifikatsiya bilan ishlaydi
# (OS foydalanuvchisi = DB roli), shuning uchun parol kerak emas.
if env("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("POSTGRES_DB"),
            "USER": env("POSTGRES_USER"),
            "PASSWORD": env("POSTGRES_PASSWORD"),
            "HOST": env("POSTGRES_HOST"),
            "PORT": env("POSTGRES_PORT"),
            "CONN_MAX_AGE": 60,
            "CONN_HEALTH_CHECKS": True,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

# Panel saytning qayerida turishi ("" — bosh sahifa; "/marketing" — shu yerda: bosh sahifa operatsion markazniki).
# nginx shu prefiksni olib tashlab uzatadi; Django o'z manzillarini (login, static, admin, cookie) shu bilan yozadi.
PANEL_PREFIX = "/" + env("PANEL_PREFIX", "").strip("/") if env("PANEL_PREFIX", "").strip("/") else ""
FORCE_SCRIPT_NAME = PANEL_PREFIX or None
SESSION_COOKIE_PATH = CSRF_COOKIE_PATH = f"{PANEL_PREFIX}/"

STATIC_URL = f"{PANEL_PREFIX}/static/"
STATIC_ROOT = Path(env("DJANGO_STATIC_ROOT", str(BASE_DIR / "staticfiles")))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Admin panel manzili (masalan "admin/"). Taxmin qilinishi qiyinroq yo'l bot hujumlarini kamaytiradi.
ADMIN_URL = env("DJANGO_ADMIN_URL", "admin/")

# --- Boshqaruv paneli (saytning bosh sahifasi /, kirish /login/) ---
# Sahifalar CSRF qiymatini X-CSRF-Token sarlavhasida yuboradi (Agentic sahifalari shunday yozilgan).
CSRF_HEADER_NAME = "HTTP_X_CSRF_TOKEN"
PANEL_COMPANY = env("PANEL_COMPANY", "Orient Rent Car")
LOGIN_URL = f"{PANEL_PREFIX}/login/"
# Kirgandan keyin sessiya shuncha daqiqa amal qiladi (faollikdan qat'i nazar), keyin login qayta so'raladi:
# panel/apps.py har kirishda tugash vaqtini qat'iy belgilaydi. Admin (/admin/) ham shunga bo'ysunadi.
try:
    SESSION_MINUTES = max(1, int(env("PANEL_SESSION_MINUTES", "30")))
except ValueError:
    SESSION_MINUTES = 30
SESSION_COOKIE_AGE = SESSION_MINUTES * 60

# --- Operatsion markaz (orient-agent: avtomobillar, «Murojaatlar») — instagram/orient.py ---
# Uning o'z API'si, o'sha tizimda ochilgan «Sotuvchi» rolidagi hisob bilan. Uchalasi bo'lmasa — ulanmagan: sotuvchi
# agent model ham, narx ham aytmaydi, murojaat faqat panelda qoladi.
ORIENT_URL = env("ORIENT_URL", "")
ORIENT_LOGIN = env("ORIENT_LOGIN", "")
ORIENT_PASSWORD = env("ORIENT_PASSWORD", "")
# Ishlab turgan avtomobillar ro'yxatining nusxasi (deploy/fleet-snapshot.py har daqiqada o'sha tizim bazasidan faqat o'qib yozadi)
ORIENT_CATALOG_FILE = env("ORIENT_CATALOG_FILE", "")
ORIENT_SALES_FILE = env("ORIENT_SALES_FILE", "")        # the rentals' snapshot (deploy/sales-snapshot.py): ROMI
# Lead forms' entries written before this day (YYYY-MM-DD) are not taken from Meta: the owner had the earlier ones
# deleted (2026-12-26), and Meta would give them again for 90 days.
LEADS_SINCE = env("LEADS_SINCE", "")
ROMI_SINCE = env("ROMI_SINCE", "2026-12-26")            # the first day the ads' sales are counted from (the owner)
USD_RATE = env("USD_RATE", "")                          # so'm for a dollar, if the Central Bank's is not to be used

# --- Meta / Instagram ---
# Meta'ning hamma kalit va ID'lari (App ID, App Secret, Verify token, brendlar, ularning ID'lari va tokenlari) .env da
# emas: panelda (Marketing → Ulanishlar) kiritiladi va bazada shifrlangan holda turadi (marketing/vault.py).
# .env da faqat shu shifrlash kaliti: Fernet kaliti (44 belgi), yaratish:
#   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# Uni yo'qotmang va almashtirmang: busiz bazadagi kalitlar ochilmaydi.
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY")
if not FIELD_ENCRYPTION_KEY and not DEBUG:
    raise RuntimeError("FIELD_ENCRYPTION_KEY o'rnatilmagan (production rejimida majburiy).")
# Saytning ochiq manzili: webhook (…/api/instagram/webhook/) va maxfiylik sahifasi (…/privacy) shundan olinadi.
PUBLIC_URL = env("PUBLIC_URL", "https://orientrentcar.ceo-ai.uz")
# Telegram botni Hermes jamoasi (/srv/marketolog) ishlatsa: Hermes har xabarda shu kalit bilan /api/hermes/ ga murojaat
# qiladi (marketing/hermes.py) — kim yoza olishi baribir Bot foydalanuvchilarida belgilanadi. Hermes'ning data/.env
# idagi PANEL_KEY bilan bir xil bo'lsin: openssl rand -hex 32. Bo'sh — botni shu serverning o'z agenti ishlatadi.
HERMES_KEY = env("HERMES_KEY")
# Hermes botni lokal Telegram Bot API serveridan ishlatsa (fayllar 2 GB gacha): panel ham bot bilan faqat shu server
# orqali gaplashadi (bulutga murojaat botni u yerga qaytarib, Hermes'dan xabarlarni olib qo'yadi). Bo'sh — bulut.
TELEGRAM_API_URL = env("TELEGRAM_API_URL")

# Instagram mijozining @username va ismi (instagram/desk.py fill_later) va sotuvchining javobi (instagram/seller.py)
# orqa fonda ishlaydi; testlarda hech qachon (ular Meta'ga bormaydi).
IG_BACKGROUND = not (len(sys.argv) > 1 and sys.argv[1] == "test")

# --- Production xavfsizlik (nginx HTTPS ortida) ---
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = False
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django": {"handlers": ["console"], "level": env("DJANGO_LOG_LEVEL", "INFO"), "propagate": False},
        "instagram": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
