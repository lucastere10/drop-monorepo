from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from core.models import RateLimitEvent
from setup.http import visitor_key
from workers.models import Job

AI_JOB_TYPES = ("ai_overview", "ai_insights", "ai_chat", "ai_charts", "ai_report", "ai_report_chat")

RATE_LIMIT_MESSAGE = "Muitas solicitações. Tente mais tarde."


class RateLimited(Exception):
    def __init__(self, message: str = RATE_LIMIT_MESSAGE, code: str = "rate_limited"):
        self.code = code
        self.message = message
        super().__init__(message)


def tier_limits(user) -> tuple[int, int]:
    """Megabytes and rows that one upload may have."""
    if user is not None and hasattr(user, "credit_account"):
        tier = user.credit_account.tier
        return tier.max_upload_mb, tier.max_rows
    return int(settings.ANONYMOUS_MAX_UPLOAD_MB), int(settings.ANONYMOUS_MAX_ROWS)


def check_and_hit(*, scope: str, key: str, limit: int) -> None:
    if limit <= 0 or not key:
        return
    since = timezone.now() - timedelta(hours=1)
    used = RateLimitEvent.objects.filter(scope=scope, key=key, created_at__gte=since).count()
    if used >= limit:
        raise RateLimited()
    RateLimitEvent.objects.create(scope=scope, key=key)


def check_upload(request) -> None:
    if request.user.is_authenticated:
        check_and_hit(
            scope="auth_upload",
            key=str(request.user.id),
            limit=int(settings.RATE_LIMIT_AUTH_UPLOAD_PER_HOUR),
        )
        return
    check_and_hit(
        scope="anon_upload",
        key=visitor_key(request),
        limit=int(settings.RATE_LIMIT_ANON_UPLOAD_PER_HOUR),
    )


def check_interest(request) -> None:
    check_and_hit(
        scope="interest",
        key=visitor_key(request),
        limit=int(settings.RATE_LIMIT_INTEREST_PER_HOUR),
    )


def check_ai_jobs(user) -> None:
    limit = int(settings.RATE_LIMIT_AI_JOBS_PER_HOUR)
    if limit <= 0 or user is None:
        return
    since = timezone.now() - timedelta(hours=1)
    used = Job.objects.filter(
        user=user,
        job_type__in=AI_JOB_TYPES,
        created_at__gte=since,
    ).count()
    if used >= limit:
        raise RateLimited()


# --- without an account -----------------------------------------------------------------------------
# Nobody pays for these, so there are three limits: a report has a few questions, a visitor has a few
# per hour, and all visitors together have a number of AI jobs per day, which holds the costs.


def anonymous_jobs_today() -> int:
    since = timezone.now() - timedelta(days=1)
    return Job.objects.filter(
        user__isnull=True, job_type__in=AI_JOB_TYPES, created_at__gte=since
    ).count()


def questions_left(report) -> int | None:
    """None for who has an account, and pays with credits."""
    if report.user_id is not None:
        return None
    asked = (
        Job.objects.filter(job_type="ai_report_chat", payload__report_id=str(report.id))
        .exclude(status=Job.Status.FAILED)
        .count()
    )
    left = min(
        int(settings.ANONYMOUS_QUESTIONS_PER_REPORT) - asked,
        int(settings.ANONYMOUS_AI_JOBS_PER_DAY) - anonymous_jobs_today(),
    )
    return max(0, left)


def check_anonymous_question(request, report) -> None:
    if questions_left(report) == 0:
        raise RateLimited(
            "Acabaram as perguntas sem conta. Entre para continuar.", code="no_questions_left"
        )
    check_and_hit(
        scope="anon_chat",
        key=visitor_key(request),
        limit=int(settings.RATE_LIMIT_ANON_CHAT_PER_HOUR),
    )
