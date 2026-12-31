import os
from pathlib import Path
from urllib.parse import urlsplit

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
env = os.getenv
DEV = env("ENVIRONMENT") == "development"
DEMO = DEV and env("ALLOW_DEMO") == "1"
SECRET_KEY = env("SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set SECRET_KEY in .env")
DEBUG = DEV and env("DEBUG") == "1"
SITE_URL = (
    (env("SITE_URL") or env("RENDER_EXTERNAL_URL") or "https://techhiring.in").strip().rstrip("/")
)
if (
    not urlsplit(SITE_URL).hostname
    or urlsplit(SITE_URL).path
    or urlsplit(SITE_URL).query
    or urlsplit(SITE_URL).fragment
    or urlsplit(SITE_URL).username
):
    raise ImproperlyConfigured("SITE_URL must be just the public origin, with no path or query.")
SITE_NAME = env("SITE_NAME", "TechHiring.in")
OTP_TOTP_ISSUER = SITE_NAME
PUBLISHER = env("PUBLISHER", "")
SUPPORT_EMAIL = env("SUPPORT_EMAIL", "")
REVIEW_DAYS = int(env("REVIEW_DAYS", "7"))
ALLOWED_HOSTS = [urlsplit(SITE_URL).hostname]
CSRF_TRUSTED_ORIGINS = [SITE_URL]
if render_host := env("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(render_host)
    CSRF_TRUSTED_ORIGINS.append("https://" + render_host)
if not 1 <= REVIEW_DAYS <= 90:
    raise ImproperlyConfigured("Set REVIEW_DAYS between 1 and 90")
if DEV:
    ALLOWED_HOSTS += ["localhost", "127.0.0.1", "testserver"]
    if host := env("CODEX_PREVIEW_HOST"):
        ALLOWED_HOSTS.append(host)
        CSRF_TRUSTED_ORIGINS.append("https://" + host)
    import socket

    try:
        ALLOWED_HOSTS.append(socket.gethostbyname(socket.gethostname()))
    except OSError:
        pass
if not DEV and not SITE_URL.startswith("https://"):
    raise ImproperlyConfigured("Production requires HTTPS")
SECURE_SSL_REDIRECT = SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = (
    SECURE_HSTS_INCLUDE_SUBDOMAINS
) = SECURE_HSTS_PRELOAD = not DEV
SECURE_HSTS_SECONDS = 0 if DEV else 31536000
if env("TRUST_PROXY") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
INSTALLED_APPS = [
    "config.admin.StaffConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "publishing",
    "jobs",
    "support",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "config.security.Guard",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.ads.context",
                "jobs.alerts.channels",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"


def postgres(url):
    db = dj_database_url.parse(url)
    if db["ENGINE"] != "django.db.backends.postgresql":
        raise ImproperlyConfigured("Use a PostgreSQL connection string")
    opts = db.setdefault("OPTIONS", {})
    opts.setdefault("connect_timeout", 15)
    if db["HOST"].endswith(".neon.tech"):
        if opts.setdefault("sslmode", "require") not in ("require", "verify-ca", "verify-full"):
            raise ImproperlyConfigured("Neon requires TLS")
    if "-pooler." in db["HOST"]:
        db["DISABLE_SERVER_SIDE_CURSORS"] = True
        opts["prepare_threshold"] = None
    db["CONN_HEALTH_CHECKS"] = True
    return db


DATABASES = {"default": postgres(os.environ["DATABASE_URL"])}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + s + "Validator"}
    for s in ("UserAttributeSimilarity", "MinimumLength", "CommonPassword", "NumericPassword")
]
LANGUAGE_CODE = env("LANGUAGE_CODE", "en-in")
TIME_ZONE = env("TIME_ZONE", "Asia/Kolkata")
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
WHITENOISE_USE_FINDERS = DEV
WHITENOISE_AUTOREFRESH = DEV
if not DEV:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
ADS_PREVIEW = env("ADS_PREVIEW", "0") == "1"
ADS_MODE = env("ADS_MODE", "off")
ADS_KILL = env("ADS_KILL", "1") != "0"
ADS_APPROVED = env("ADS_APPROVED") == "1"
ADSENSE_CLIENT_ID = env("ADSENSE_CLIENT_ID", "")
ADSENSE_GUIDE_SLOT = env("ADSENSE_GUIDE_SLOT", "")
ADSENSE_HOME_SLOT = env("ADSENSE_HOME_SLOT", "")
ADSENSE_JOB_SLOT = env("ADSENSE_JOB_SLOT", "")
ADSENSE_HOME_FEED_SLOT = env("ADSENSE_HOME_FEED_SLOT", "")
ADSENSE_HOME_FEED_LAYOUT_KEY = env("ADSENSE_HOME_FEED_LAYOUT_KEY", "").strip()
ADSENSE_JOB_ARTICLE_SLOT = env("ADSENSE_JOB_ARTICLE_SLOT", "")
ADS_TXT_RECORD = env("ADS_TXT_RECORD", "")
CMP_SCRIPT = env("CMP_SCRIPT", "")

GOOGLE_SITE_VERIFICATION = env("GOOGLE_SITE_VERIFICATION", "").strip()
COOKIEBOT_ID = env("COOKIEBOT_ID", "").strip()
TELEGRAM_CHANNEL_URL = env("TELEGRAM_CHANNEL_URL", "").strip()
WHATSAPP_CHANNEL_URL = env("WHATSAPP_CHANNEL_URL", "").strip()
TELEGRAM_AUTO = env("TELEGRAM_AUTO") == "1"
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID", "").strip()
WHATSAPP_AUTO = env("WHATSAPP_AUTO") == "1"
WHATSAPP_WEBHOOK_URL = env("WHATSAPP_WEBHOOK_URL", "").strip()
WHATSAPP_WEBHOOK_TOKEN = env("WHATSAPP_WEBHOOK_TOKEN", "").strip()
CHECK_JOB_LINKS = env("CHECK_JOB_LINKS", "1" if env("RENDER_EXTERNAL_URL") else "0") == "1"
INSTAGRAM_PROFILE_URL = env("INSTAGRAM_PROFILE_URL", "").strip()
YOUTUBE_CHANNEL_URL = env("YOUTUBE_CHANNEL_URL", "").strip()
