from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import MagicLinkToken, User
from notifications.email import get_email_backend
from setup.http import client_ip


class AuthError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def issue_tokens(user: User) -> dict:
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    refresh = RefreshToken.for_user(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user": {
            "id": str(user.id),
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
        },
    }


def request_magic_link(email: str, *, request=None) -> str:
    email = email.strip().lower()
    ip = client_ip(request) if request is not None else None
    since = timezone.now() - timedelta(hours=1)
    qs = MagicLinkToken.objects.filter(email=email, created_at__gte=since)
    if qs.count() >= settings.RATE_LIMIT_MAGIC_LINK_PER_HOUR:
        raise AuthError("rate_limited", "Muitas solicitações. Tente mais tarde.")

    raw = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    MagicLinkToken.objects.create(
        email=email,
        token=token_hash,
        expires_at=timezone.now() + timedelta(minutes=settings.MAGIC_LINK_TTL_MINUTES),
        request_ip=ip,
    )
    link = f"{settings.WEB_BASE_URL}/auth/verify?token={raw}"
    get_email_backend().send(
        to=email,
        subject="Seu link de acesso Drop",
        html=f"<p>Acesse o Drop:</p><p><a href=\"{link}\">{link}</a></p><p>Expira em {settings.MAGIC_LINK_TTL_MINUTES} minutos.</p>",
        text=f"Acesse o Drop: {link}",
    )
    return link


def verify_magic_link(raw_token: str) -> dict:
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    row = MagicLinkToken.objects.filter(token=token_hash).first()
    if row is None or not row.is_valid:
        raise AuthError("invalid_token", "Link inválido ou expirado.")
    row.used_at = timezone.now()
    row.save(update_fields=["used_at"])
    user, _ = User.objects.get_or_create(email=row.email.lower())
    return issue_tokens(user)
