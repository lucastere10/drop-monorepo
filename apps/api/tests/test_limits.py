import os
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import ActionCost, User
from core.services.cleanup import cleanup_expired_uploads
from core.services.limits import RateLimited, check_ai_jobs
from tests.masked import people, send
from workers.models import Job


def test_upload_rate_limit_with_an_account(db, settings):
    settings.RATE_LIMIT_AUTH_UPLOAD_PER_HOUR = 1
    client = APIClient()
    client.force_authenticate(User.objects.create_user(email="limiter@example.com"))
    for cost, action in ((1, "analysis.upload"), (5, "ai.overview")):
        ActionCost.objects.get_or_create(action=action, defaults={"cost": cost})
    assert send(client, people()).status_code == 201
    second = send(client, people())
    assert second.status_code == 429
    assert second.json()["code"] == "rate_limited"


def test_ai_jobs_rate_limit(db, settings):
    settings.RATE_LIMIT_AI_JOBS_PER_HOUR = 1
    user = User.objects.create_user(email="ai@example.com")
    check_ai_jobs(user)
    Job.objects.create(user=user, job_type="ai_report_chat")
    with pytest.raises(RateLimited):
        check_ai_jobs(user)


def test_cleanup_deletes_files_that_nothing_points_to(db, settings, tmp_path):
    settings.LOCAL_STORAGE_ROOT = tmp_path
    assert send(APIClient(), people()).status_code == 201
    used = set(tmp_path.iterdir())
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    for path in (old, new, *used):
        path.touch()
    long_ago = (timezone.now() - timedelta(days=2)).timestamp()
    for path in (old, *used):
        os.utime(path, (long_ago, long_ago))

    cleanup_expired_uploads()
    # A recent one may be an upload in progress.
    assert set(tmp_path.iterdir()) == {new, *used}


def test_cron_cleanup_requires_internal_token(db):
    client = APIClient()
    denied = client.post("/internal/workers/cron_cleanup_uploads/", {}, format="json")
    assert denied.status_code == 403


def test_cron_cleanup_endpoint_ok(db, settings):
    client = APIClient()
    client.credentials(HTTP_X_INTERNAL_TOKEN=settings.INTERNAL_WORKER_TOKEN)
    resp = client.post("/internal/workers/cron_cleanup_uploads/", {}, format="json")
    assert resp.status_code == 200
    assert resp.json()["status"] in {"succeeded", "failed"}
