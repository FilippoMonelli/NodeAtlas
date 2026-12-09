"""Project settings. Everything that changes between installations comes from environment variables."""

import os
import secrets
from pathlib import Path

from config import features as _features

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or not value.strip():  # docker compose passes unset variables as an empty string
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEBUG = env_bool("DJANGO_DEBUG", False)

# Name of the application shown in page titles, the header logo and the admin.
APP_NAME = os.environ.get("APP_NAME", "").strip() or "NodeAtlas"
# Where the users of this installation get its source code (AGPL-3.0, section 13): the user menu and the sign-in
# page link to it. An installation that runs a modified version must point it to the code of that version.
SOURCE_CODE_URL = os.environ.get("SOURCE_CODE_URL", "").strip() or "https://github.com/FilippoMonelli/NodeAtlas"


def load_secret_key() -> str:
    """SECRET_KEY from the environment, otherwise generated once and kept in DATA_DIR."""
    from_env = os.environ.get("DJANGO_SECRET_KEY")
    if from_env:
        return from_env
    key_file = DATA_DIR / "secret_key"
    if key_file.exists():
        return key_file.read_text().strip()
    key = secrets.token_urlsafe(64)
    key_file.write_text(key)
    key_file.chmod(0o600)
    return key


SECRET_KEY = load_secret_key()

# localhost is always allowed: the container healthcheck needs it.
ALLOWED_HOSTS = sorted({*env_list("DJANGO_ALLOWED_HOSTS"), "localhost", "127.0.0.1", "[::1]"})
# Needed behind an HTTPS reverse proxy, e.g. https://nodeatlas.example.org
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

BEHIND_HTTPS_PROXY = env_bool("DJANGO_BEHIND_HTTPS_PROXY", False)
if BEHIND_HTTPS_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# HSTS (sent on HTTPS requests only). Off by default: once a browser has seen it, it refuses plain HTTP
# and certificate errors for that long, with no way to click through.
SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS") or 0)

# Optional sub-path (e.g. /nodeatlas) when the proxy does not strip it
FORCE_SCRIPT_NAME = os.environ.get("DJANGO_SCRIPT_NAME") or None

# Optional features (see config/features.py): NODEATLAS_FEATURES picks them, all by default.
FEATURES = _features.from_environment()

INSTALLED_APPS = [
    "boards",  # before admin: its admin/base_site.html applies the profile theme
    "wiki",
    "inventory",
    *_features.collect(FEATURES, "apps"),
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    *_features.collect(FEATURES, "middleware"),
    "boards.middleware.UserLanguageMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "boards.context_processors.account",
                "boards.context_processors.branding",
            ],
        },
    },
]

# With DB_HOST set, PostgreSQL is used (the Docker Compose case).
# Without it, the app falls back to a SQLite file in DATA_DIR: handy to try the app locally
# (runserver) and for the tests, not meant for production.
if os.environ.get("DB_HOST"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NAME") or "nodeatlas",
            "USER": os.environ.get("DB_USER") or "nodeatlas",
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": os.environ["DB_HOST"],
            "PORT": os.environ.get("DB_PORT") or "5432",
            "CONN_MAX_AGE": 60,
            "CONN_HEALTH_CHECKS": True,
        }
    }
else:
    # The file of the versions named "Lavagna" is kept when it is there.
    SQLITE_FILE = DATA_DIR / "lavagna.db" if (DATA_DIR / "lavagna.db").exists() else DATA_DIR / "nodeatlas.db"
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": SQLITE_FILE,
            "OPTIONS": {
                "transaction_mode": "IMMEDIATE",
                "timeout": 20,
                "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
            },
        }
    }
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "it"
LANGUAGES = [("it", "Italiano"), ("en", "English")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Europe/Rome"
USE_I18N = True
USE_TZ = True

AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]

# Sign-in with Active Directory / LDAP: enabled only if LDAP_SERVER_URI is set.
LDAP_AUTH = None
if os.environ.get("LDAP_SERVER_URI"):
    from boards import ldap_config

    # The variables are named after the fields: LDAP_SERVER_URI, LDAP_START_TLS, ...
    LDAP_AUTH = ldap_config.build({
        **{name: os.environ.get(f"LDAP_{name.upper()}", "") for name in ldap_config.TEXT_FIELDS},
        **{name: env_bool(f"LDAP_{name.upper()}", default) for name, default in ldap_config.FLAG_DEFAULTS.items()},
    }, os.environ.get("LDAP_BIND_PASSWORD", ""))
    if not LDAP_AUTH["search_base"]:
        from django.core.exceptions import ImproperlyConfigured

        raise ImproperlyConfigured("LDAP_SERVER_URI is set but LDAP_SEARCH_BASE is missing (e.g. DC=example,DC=local).")

# The LDAP backend is always there: the configuration may come from the admin panel (see
# boards/ldap_config.py), and without a configuration it does nothing.
AUTHENTICATION_BACKENDS.append("boards.ldap_auth.LDAPBackend")

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "board-list"
LOGOUT_REDIRECT_URL = "login"

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "web"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# Size limit of one board: a save from the editor (request body) and a board in an imported archive
MAX_BOARD_BYTES = 10 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_BOARD_BYTES + 64 * 1024

# Documentation (wiki): largest attachment, in MB
WIKI_MAX_ATTACHMENT_BYTES = int(os.environ.get("WIKI_MAX_ATTACHMENT_MB") or 25) * 1024 * 1024

# Passwords (KeePass vaults): largest .kdbx file, in MB
VAULT_MAX_BYTES = int(os.environ.get("VAULT_MAX_MB") or 20) * 1024 * 1024
# Vaults copied from a network folder (SMB, e.g. a Synology NAS): only private addresses unless allowed;
# seconds to wait for the NAS; a page opening reads the file again only if the last check is older than this.
VAULT_SMB_ALLOW_PUBLIC = env_bool("VAULT_SMB_ALLOW_PUBLIC", False)
VAULT_SMB_PORT = int(os.environ.get("VAULT_SMB_PORT") or 445)
VAULT_SMB_TIMEOUT = float(os.environ.get("VAULT_SMB_TIMEOUT") or 5)
VAULT_SYNC_MIN_SECONDS = int(os.environ.get("VAULT_SYNC_MIN_SECONDS") or 30)

# Network scan and live status (see boards/scan_models.py and agent/).
# By design only private addresses can be scanned and checked: whoever can edit a board
# must not be able to use the agent as a tool to probe other people's networks.
SCAN_ALLOW_PUBLIC = env_bool("SCAN_ALLOW_PUBLIC", False)
SCAN_MAX_ADDRESSES = int(os.environ.get("SCAN_MAX_ADDRESSES") or 4096)  # addresses in a single scan (/20)
SCAN_AGENT_ONLINE_SECONDS = 60  # an agent that has not been heard from for a while is "offline"
SCAN_QUEUED_TIMEOUT = 15 * 60  # a scan no agent picks up is closed
SCAN_RUNNING_TIMEOUT = 2 * 60 * 60
SCAN_CHECK_SECONDS = 30  # how often the agent checks the monitored nodes
SCAN_MAX_CHECKS = 500  # monitored nodes per board
# The built-in scanner (python manage.py scan_worker, the "scanner" service in docker-compose.yml): it checks and
# scans from the server itself. Off by default: only where the server can reach the networks to watch.
SCAN_BUILTIN_ENABLED = env_bool("SCAN_BUILTIN_ENABLED", False)
SCAN_CONCURRENCY = int(os.environ.get("SCAN_CONCURRENCY") or 256)  # hosts probed at the same time
SCAN_TIMEOUT = float(os.environ.get("SCAN_TIMEOUT") or 1.0)  # seconds per probe in checks and sweeps
SCAN_DEEP_RESCAN_HOURS = 24  # a host already deep-scanned is not deep-scanned again automatically before this

# Inventory: a check answering slower than this is "degraded"; how often a check result is kept in the history
# (always when the state changes); how long the history and the events are kept.
INVENTORY_DEGRADED_MS = float(os.environ.get("INVENTORY_DEGRADED_MS") or 500)
INVENTORY_SAMPLE_SECONDS = int(os.environ.get("INVENTORY_SAMPLE_SECONDS") or 120)
INVENTORY_HISTORY_DAYS = int(os.environ.get("INVENTORY_HISTORY_DAYS") or 7)
INVENTORY_EVENT_DAYS = int(os.environ.get("INVENTORY_EVENT_DAYS") or 90)

# Dashboard: how often an open WebSocket looks for new events (seconds).
DASHBOARD_PUSH_SECONDS = float(os.environ.get("DASHBOARD_PUSH_SECONDS") or 2)
# Office screen: the group of the read-only service accounts that see only the kiosk view.
KIOSK_GROUP = os.environ.get("KIOSK_GROUP", "").strip() or "Schermo ufficio"

SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 12
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
