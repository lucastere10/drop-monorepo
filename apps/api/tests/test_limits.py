from datetime import timedelta
from pathlib import Path

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import ActionCost, User
from core.models import Analysis, UploadedFile
from core.services.cleanup import cleanup_expired_uploads
from core.services.limits import RateLimited, check_ai_jobs
from core.services.storage import get_storage
from tests.masked import people, send
from workers.models import Job


def _old_analysis(path: Path, name: str, **fields) -> Analysis:
    """As the version before the reports left it: nothing creates one any more."""
    with path.open("rb") as stream:
        key = get_storage().save(filename=name, stream=stream)
    file = UploadedFile.objects.create(
        user=fields.get("user"), original_name=name, size_bytes=1, storage_key=key
    )
    return Analysis.objects.create(uploaded_file=file, title=name, **fields)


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


def test_cleanup_deletes_expired_old_analyses_and_their_files(db, settings, tmp_path):
    settings.LOCAL_STORAGE_ROOT = tmp_path / "uploads"
    csv = tmp_path / "a.csv"
    csv.write_text("name,value\na,1\n", encoding="utf-8")
    now = timezone.now()
    expired = _old_analysis(csv, "expired.csv", expires_at=now - timedelta(hours=1))
    valid = _old_analysis(csv, "valid.csv", expires_at=now + timedelta(hours=1))
    owner = User.objects.create_user(email="owner@example.com")
    owned = _old_analysis(csv, "owned.csv", user=owner)

    assert cleanup_expired_uploads(days=30) == 1
    assert set(Analysis.objects.values_list("pk", flat=True)) == {valid.pk, owned.pk}
    with pytest.raises(FileNotFoundError):
        get_storage().open(expired.uploaded_file.storage_key)
    for kept in (valid, owned):
        assert get_storage().open(kept.uploaded_file.storage_key).exists()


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
