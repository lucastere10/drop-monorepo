import os

from django.core.exceptions import ImproperlyConfigured

from .base import *

# The defaults in base.py are for development. Without this check, a missing value would
# start the API with a public signing key and worker token.
_REQUIRED = (
    "DATABASE_URL",
    "DJANGO_SECRET_KEY",
    "INTERNAL_WORKER_TOKEN",
    "OPENAI_API_KEY",
    "RESEND_API_KEY",
)
_missing = [name for name in _REQUIRED if not os.getenv(name)]
if DROP_ENV != "local" and _missing:
    raise ImproperlyConfigured(f"Missing in the drop-env secret: {', '.join(_missing)}")

DEBUG = False
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "*").split(",") if h.strip()]

# Cloud Run terminates TLS and forwards HTTP.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True


def _csrf_origins(*urls: str) -> list[str]:
    origins: list[str] = []
    for raw in urls:
        value = (raw or "").strip().rstrip("/")
        if value.startswith(("https://", "http://")):
            origins.append(value)
    return origins


CSRF_TRUSTED_ORIGINS = _csrf_origins(WEB_BASE_URL, API_BASE_URL)
extra_csrf = os.getenv("CSRF_TRUSTED_ORIGINS", "")
if extra_csrf:
    CSRF_TRUSTED_ORIGINS = list(
        dict.fromkeys(CSRF_TRUSTED_ORIGINS + _csrf_origins(*extra_csrf.split(",")))
    )
