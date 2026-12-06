from pathlib import Path
from datetime import timedelta
import os

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEBUG = os.getenv("DEBUG", "1") == "1"
SECRET_KEY = os.getenv("SECRET_KEY", "").strip()
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-psychology-atlas-change-me-please-64chars-2026"
    else:
        raise RuntimeError("SECRET_KEY must be set when DEBUG=0")
ALLOWED_HOSTS = [x.strip() for x in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if x.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "rest_framework",
    "django_otp",
    "django_otp.plugins.otp_static",
    "django_otp.plugins.otp_totp",
    "two_factor",
    "atlas",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "atlas.cms_integration.CMSGZipMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "atlas.cms_integration.CMSIntegrationMiddleware",
    "atlas.cms_public_rights.PublicRightsContextMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "atlas" / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {
        "context_processors": [
            "django.template.context_processors.request",
            "django.contrib.auth.context_processors.auth",
            "django.contrib.messages.context_processors.messages",
        ]
    },
}]

WSGI_APPLICATION = "config.wsgi.application"

DB_ENGINE = (os.getenv("DB_ENGINE") or "postgresql").lower().strip()
if DB_ENGINE == "sqlite":
    sqlite_path = os.getenv("SQLITE_PATH", "./data/psychology_atlas.sqlite3")
    db_path = Path(sqlite_path)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": db_path,
            # A file database exercises SQLite's IMMEDIATE lock and busy timeout across connections.
            "TEST": {"NAME": os.getenv("SQLITE_TEST_PATH") or db_path.with_name("test_" + db_path.name)},
            "OPTIONS": {
                "transaction_mode": os.getenv("SQLITE_TRANSACTION_MODE", "IMMEDIATE"),
                "timeout": float(os.getenv("SQLITE_TIMEOUT_SECONDS", "10")),
            },
        }
    }
elif DB_ENGINE in {"postgres", "postgresql"}:
    missing_pg = [k for k in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD") if not os.getenv(k, "").strip()]
    if missing_pg:
        raise RuntimeError(
            f"PostgreSQL configuration incomplete (missing {', '.join(missing_pg)}); "
            "configure PostgreSQL environment variables or explicitly set DB_ENGINE=sqlite."
        )
    pg_options = {}
    pg_sslmode = os.getenv("POSTGRES_SSLMODE", "").strip()
    if pg_sslmode:
        pg_options["sslmode"] = pg_sslmode
    pg_test_db = os.getenv("POSTGRES_TEST_DB", "").strip()
    pg_config = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["POSTGRES_DB"].strip(),
        "USER": os.environ["POSTGRES_USER"].strip(),
        "PASSWORD": os.environ["POSTGRES_PASSWORD"],
        "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1").strip() or "127.0.0.1",
        "PORT": os.getenv("POSTGRES_PORT", "5432").strip() or "5432",
        "CONN_MAX_AGE": int(os.getenv("POSTGRES_CONN_MAX_AGE", "60")),
        "CONN_HEALTH_CHECKS": True,
    }
    if pg_options:
        pg_config["OPTIONS"] = pg_options
    if pg_test_db:
        pg_config["TEST"] = {"NAME": pg_test_db}
    DATABASES = {"default": pg_config}
else:
    raise RuntimeError(f"Unsupported DB_ENGINE={DB_ENGINE!r}")

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.getenv("APP_TIME_ZONE", "Asia/Tehran")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000/").strip() or "http://localhost:3000/"

CORS_ALLOWED_ORIGINS = [
    x.strip()
    for x in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if x.strip()
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "atlas.cms_jwt.VersionedJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.AllowAny",
    ),
    "DEFAULT_PAGINATION_CLASS": "atlas.pagination.AtlasPagination",
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.getenv("DRF_ANON_RATE", "120/min"),
        "user": os.getenv("DRF_USER_RATE", "600/min"),
        "notice": os.getenv("DRF_NOTICE_RATE", "600/min"),
    },
    "NUM_PROXIES": int(os.getenv("DRF_NUM_PROXIES", "0")),
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": False,
    "TOKEN_OBTAIN_SERIALIZER": "atlas.cms_jwt.VersionedTokenObtainPairSerializer",
    "TOKEN_REFRESH_SERIALIZER": "atlas.cms_jwt.VersionedTokenRefreshSerializer",
}

SESSION_COOKIE_NAME = "admin_sessionid"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_NAME = "admin_csrftoken"
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if origin.strip()]
CSRF_COOKIE_SAMESITE = "Lax"
LOGIN_URL = "two_factor:login"
LOGIN_REDIRECT_URL = "two_factor:profile"
TWO_FACTOR_PATCH_ADMIN = False
TWO_FACTOR_REMEMBER_COOKIE_AGE = None
CSRF_FAILURE_VIEW = "atlas.cms_csrf.failure"

# Private, authenticated delivery only; no MEDIA/static route points at this root.
CMS_ARTIFACT_ROOT = Path(os.getenv("CMS_ARTIFACT_ROOT", str(BASE_DIR.parent / ".private-artifacts")))
CMS_PUBLICATION_TARGET = os.getenv("CMS_PUBLICATION_TARGET", "").strip()
# Build systems may supply an exact commit SHA. Never infer it at runtime or expose environment values.
ATLAS_BUILD_SHA = os.getenv("ATLAS_BUILD_SHA", "").strip()
# Disabled until an independently approved verified-channel adapter is connected.
CMS_ACCOUNT_RECOVERY_PROVIDER = os.getenv("CMS_ACCOUNT_RECOVERY_PROVIDER", "").strip()
# Disabled until a separately approved aggregate-learning privacy policy sets both values.
CMS_ANALYTICS_LEARNING_POLICY_APPROVED = os.getenv("CMS_ANALYTICS_LEARNING_POLICY_APPROVED", "0") == "1"
CMS_ANALYTICS_LEARNING_MIN_USERS = os.getenv("CMS_ANALYTICS_LEARNING_MIN_USERS", "").strip()
# Disabled until formal privacy counsel / DPO approval (G06) enables destructive erasure.
CMS_PRIVACY_ERASE_ENABLED = os.getenv("CMS_PRIVACY_ERASE_ENABLED", "0") == "1"
CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED = os.getenv("CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED", "0") == "1"
FILE_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 25 * 1024 * 1024 + 16384

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "0" if DEBUG else "1") == "1"
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "0" if DEBUG else "1") == "1"
CSRF_COOKIE_SECURE = os.getenv("CSRF_COOKIE_SECURE", "0" if DEBUG else "1") == "1"
SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "0" if DEBUG else "31536000"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = os.getenv("SECURE_HSTS_INCLUDE_SUBDOMAINS", "0") == "1"
SECURE_HSTS_PRELOAD = os.getenv("SECURE_HSTS_PRELOAD", "0") == "1"
if os.getenv("SECURE_PROXY_SSL_HEADER", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
