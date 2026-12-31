from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.services.credits import refund
from core.models import Analysis
from workers.models import Job

logger = logging.getLogger(__name__)

FINISHED = frozenset({Job.Status.SUCCEEDED, Job.Status.FAILED})
STALE_MESSAGE = "O processamento não terminou. Tente de novo."


@transaction.atomic
def fail_job(job_id, error: str) -> None:
    """End a job as failed and give the credits back. Does nothing if it already ended."""
    # of=("self",): Postgres forbids FOR UPDATE on nullable outer joins (Job.user).
    job = Job.objects.select_for_update(of=("self",)).get(pk=job_id)
    if job.status in FINISHED:
        return
    job.status = Job.Status.FAILED
    job.error = error
    if job.credits_debited and not job.credits_refunded and job.credit_action and job.user_id:
        refund(job.user, action=job.credit_action, reference_id=str(job.id))
        job.credits_refunded = True
    job.save(update_fields=["status", "error", "credits_refunded", "updated_at"])
    if job.job_type == "ai_dashboard" and job.analysis_id:
        Analysis.objects.filter(pk=job.analysis_id).update(dashboard_job_id=None)


def is_stale(job: Job) -> bool:
    """True when no attempt can still be running, e.g. the instance died on every try."""
    limit = timezone.now() - timedelta(minutes=settings.JOB_STALE_MINUTES)
    return job.status not in FINISHED and job.updated_at < limit


def fail_stale_job(job: Job) -> None:
    logger.error(
        "job abandoned id=%s type=%s",
        job.id,
        job.job_type,
        extra={"fields": {"event": "job.abandoned", "job_id": job.id, "job_type": job.job_type}},
    )
    fail_job(job.id, STALE_MESSAGE)


def fail_stale_jobs() -> int:
    unfinished = Job.objects.exclude(status__in=FINISHED)
    stale = [job for job in unfinished if is_stale(job)]
    for job in stale:
        fail_stale_job(job)
    return len(stale)
