from __future__ import annotations

import logging
import time

from django.db import InterfaceError, OperationalError, transaction

from workers.models import Job
from workers.services.lifecycle import FINISHED, fail_job

logger = logging.getLogger(__name__)


class RetryJob(Exception):
    """A passing problem (network, rate limit, database): the queue should deliver again."""


def _is_transient(exc: Exception) -> bool:
    return getattr(exc, "transient", False) or isinstance(exc, (OperationalError, InterfaceError))


def run_job(job_id: str, *, attempt: int = 1, max_attempts: int = 1) -> None:
    """Run a job once. Raises RetryJob when it is worth another delivery.

    The queue only delivers again after the previous attempt has ended, so a job still
    marked as running on a later attempt was cut short, and this attempt takes it over.
    """
    with transaction.atomic():
        # of=("self",): Postgres forbids FOR UPDATE on nullable outer joins (Job.user).
        job = Job.objects.select_for_update(of=("self",)).get(pk=job_id)
        if job.status in FINISHED or (job.status == Job.Status.RUNNING and attempt == 1):
            return
        job.status = Job.Status.RUNNING
        job.save(update_fields=["status", "updated_at"])

    started = time.monotonic()
    fields = {
        "job_id": str(job.id),
        "job_type": job.job_type,
        "attempt": attempt,
    }
    try:
        result = _execute(job)
    except Exception as exc:
        fields["duration_ms"] = round((time.monotonic() - started) * 1000)
        if attempt < max_attempts and _is_transient(exc):
            logger.warning(
                "job will retry id=%s type=%s attempt=%s: %s",
                job_id,
                job.job_type,
                attempt,
                exc,
                extra={"fields": {"event": "job.retry", **fields}},
            )
            raise RetryJob(str(exc)) from exc
        logger.exception(
            "job failed id=%s type=%s",
            job_id,
            job.job_type,
            extra={"fields": {"event": "job.failed", **fields}},
        )
        fail_job(job.id, str(exc))
        return

    job.status = Job.Status.SUCCEEDED
    job.result = result
    job.save(update_fields=["status", "result", "updated_at"])
    fields["duration_ms"] = round((time.monotonic() - started) * 1000)
    logger.info(
        "job succeeded id=%s type=%s",
        job_id,
        job.job_type,
        extra={"fields": {"event": "job.succeeded", **fields}},
    )


def _execute(job: Job) -> dict:
    handlers = {
        "ai_report": handle_report,
        "ai_report_chat": handle_report_chat,
        "cron_renew_credits": handle_cron_renew,
        "cron_cleanup_uploads": handle_cron_cleanup,
    }
    handler = handlers.get(job.job_type)
    if handler is None:
        raise ValueError(f"Unknown job type: {job.job_type}")
    return handler(job)


def handle_report(job: Job) -> dict:
    from core.services.report.service import generate

    return generate(job)


def handle_report_chat(job: Job) -> dict:
    from core.services.report.service import reply

    return reply(job)


def handle_cron_renew(job: Job) -> dict:
    from io import StringIO

    from django.core.management import call_command

    out = StringIO()
    call_command("renew_credits", stdout=out)
    return {"log": out.getvalue()}


def handle_cron_cleanup(job: Job) -> dict:
    from core.services.cleanup import cleanup_expired_uploads
    from workers.services.lifecycle import fail_stale_jobs

    return {"deleted": cleanup_expired_uploads(), "abandoned_jobs": fail_stale_jobs()}
