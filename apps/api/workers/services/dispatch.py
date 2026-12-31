from __future__ import annotations

import logging

from django.db import transaction

from accounts.services.credits import debit
from core.models import Analysis
from workers.models import Job
from workers.services.lifecycle import fail_job
from workers.services.queue import get_queue

logger = logging.getLogger(__name__)


@transaction.atomic
def enqueue_job(
    *,
    user,
    job_type: str,
    payload: dict,
    credit_action: str,
    analysis: Analysis | None = None,
    charge: bool = True,
) -> Job:
    job = Job.objects.create(
        user=user,
        analysis=analysis,
        job_type=job_type,
        payload=payload,
        credit_action=credit_action or "",
        status=Job.Status.QUEUED,
    )
    if charge and user is not None and credit_action:
        debit(user, action=credit_action, reference_id=str(job.id))
        job.credits_debited = True
        job.save(update_fields=["credits_debited"])

    def _dispatch():
        try:
            get_queue().enqueue(job)
        except Exception:
            # Already committed: without this the job waits forever and the credits are lost.
            logger.exception(
                "enqueue failed id=%s type=%s",
                job.id,
                job_type,
                extra={"fields": {"event": "job.enqueue_failed", "job_type": job_type}},
            )
            fail_job(job.id, "Não foi possível iniciar o processamento. Tente de novo.")

    transaction.on_commit(_dispatch)
    return job
