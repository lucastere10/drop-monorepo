"""Failures seen in production, or that production could hit without anyone noticing."""

import json
import logging
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from drop_ai.client import LLMClient
from drop_ai.errors import ModelUnavailableError, classify_http_error
from drop_ai.registry import build_registry_from_mapping
from rest_framework.test import APIClient

from accounts.models import ActionCost, CreditTransaction
from core.models import ProtectedUpload, Report, ReportMessage
from core.services.report.compose import compose
from setup.json_log import JsonFormatter
from tests.masked import people, send
from workers.models import Job
from workers.services.dispatch import enqueue_job
from workers.services.lifecycle import fail_stale_jobs
from workers.services.runner import run_job

OK = {"content": "Não consultei.", "provider": "fake", "model": "fake"}


class _LLM:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def complete(self, req):
        self.requests.append(req)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _overloaded():
    return ModelUnavailableError("overloaded", provider="p", model="m", retryable=True)


@pytest.fixture
def worker(settings):
    client = APIClient()
    client.credentials(HTTP_X_INTERNAL_TOKEN=settings.INTERNAL_WORKER_TOKEN)
    return client


@pytest.fixture
def user(db):
    for action in ("ai.chat_message", "analysis.upload", "ai.overview"):
        ActionCost.objects.get_or_create(action=action, defaults={"cost": 3})
    return get_user_model().objects.create_user(email="r@example.com")


@pytest.fixture
def chat_job(user, settings, tmp_path):
    """A charged question waiting in the queue. on_commit never fires inside the test."""
    settings.LOCAL_STORAGE_ROOT = tmp_path
    client = APIClient()
    client.force_authenticate(user=user)
    upload = ProtectedUpload.objects.get(pk=send(client, people()).json()["id"])
    report = upload.reports.get()
    report.content = compose(None, [], [], []).content
    report.save()
    return enqueue_job(
        user=user,
        job_type="ai_report_chat",
        payload={"report_id": str(report.id), "question": "qual a média?"},
        credit_action="ai.chat_message",
    )


def _deliver(worker, job, retry_count):
    return worker.post(
        f"/internal/workers/{job.job_type}/",
        {"job_id": str(job.id)},
        format="json",
        HTTP_X_CLOUDTASKS_TASKRETRYCOUNT=str(retry_count),
    )


def _refunds(job):
    return CreditTransaction.objects.filter(
        reference_id=str(job.id), tx_type=CreditTransaction.TxType.REFUND
    ).count()


def _use(monkeypatch, llm):
    monkeypatch.setattr("workers.services.llm_factory.get_llm_client", lambda: llm)
    return llm


def test_cron_accepts_the_google_token_sent_by_cloud_scheduler(db, worker):
    resp = worker.post(
        "/internal/workers/cron_cleanup_uploads/",
        {},
        format="json",
        HTTP_AUTHORIZATION="Bearer a-google-oidc-token",
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "succeeded"


def test_transient_failure_is_retried_without_refund_or_repeated_question(
    worker, chat_job, monkeypatch
):
    _use(monkeypatch, _LLM(_overloaded(), OK))

    first = _deliver(worker, chat_job, 0)
    assert first.status_code == 409  # Cloud Tasks delivers again on anything but 2xx
    assert _refunds(chat_job) == 0

    second = _deliver(worker, chat_job, 1)
    assert second.status_code == 200
    assert second.json()["status"] == "succeeded"
    assert ReportMessage.objects.filter(role=ReportMessage.Role.USER).count() == 1


def test_last_attempt_fails_and_refunds_once(worker, chat_job, monkeypatch):
    _use(monkeypatch, _LLM(_overloaded()))
    assert [_deliver(worker, chat_job, n).status_code for n in range(4)] == [409, 409, 200, 200]
    chat_job.refresh_from_db()
    assert chat_job.status == Job.Status.FAILED
    assert _refunds(chat_job) == 1


def test_permanent_failure_is_not_retried(worker, chat_job, monkeypatch):
    _use(monkeypatch, _LLM(ValueError("bad input")))
    resp = _deliver(worker, chat_job, 0)
    assert resp.status_code == 200
    assert resp.json()["status"] == "failed"
    assert _refunds(chat_job) == 1


def test_job_cut_short_is_taken_over_by_the_next_attempt(chat_job, monkeypatch):
    llm = _use(monkeypatch, _LLM(OK))
    Job.objects.filter(pk=chat_job.pk).update(status=Job.Status.RUNNING)

    run_job(str(chat_job.id), attempt=1, max_attempts=3)  # duplicate delivery
    assert llm.requests == []

    run_job(str(chat_job.id), attempt=2, max_attempts=3)
    chat_job.refresh_from_db()
    assert chat_job.status == Job.Status.SUCCEEDED


def test_a_job_of_the_old_version_fails_and_gives_the_credits_back(worker, user):
    job = enqueue_job(
        user=user, job_type="ai_insights", payload={}, credit_action="ai.chat_message"
    )
    resp = _deliver(worker, job, 0)
    assert resp.status_code == 200 and resp.json()["status"] == "failed"
    job.refresh_from_db()
    assert job.error == "Unknown job type: ai_insights"
    assert _refunds(job) == 1


@pytest.mark.django_db(transaction=True)
def test_queue_down_fails_the_job_instead_of_leaving_it_waiting(
    user, monkeypatch, settings, tmp_path
):
    class Down:
        def enqueue(self, job):
            raise RuntimeError("queue down")

    settings.LOCAL_STORAGE_ROOT = tmp_path
    monkeypatch.setattr("workers.services.dispatch.get_queue", Down)
    client = APIClient()
    client.force_authenticate(user=user)
    resp = send(client, people())
    assert resp.status_code == 201
    job = Job.objects.get(pk=Report.objects.get(pk=resp.json()["report_id"]).job_id)
    assert job.status == Job.Status.FAILED
    assert _refunds(job) == 1


def test_abandoned_job_ends_when_the_user_asks_for_it(user, chat_job):
    Job.objects.filter(pk=chat_job.pk).update(
        status=Job.Status.RUNNING, updated_at=timezone.now() - timedelta(hours=1)
    )
    client = APIClient()
    client.force_authenticate(user=user)
    assert client.get(f"/api/jobs/{chat_job.id}/").json()["status"] == "failed"
    assert _refunds(chat_job) == 1
    assert fail_stale_jobs() == 0


def test_chat_sends_the_latest_messages(chat_job, monkeypatch):
    llm = _use(monkeypatch, _LLM(OK))
    report = Report.objects.get()
    for n in range(30):
        ReportMessage.objects.create(report=report, role="assistant", content=f"m{n}")
    run_job(str(chat_job.id))
    sent = [m["content"] for m in llm.requests[0]["messages"][2:]]
    assert sent[-2:] == ["m29", "qual a média?"]
    assert "m0" not in sent


def test_llm_timeout_goes_to_the_next_model_and_counts_as_transient():
    wrapped = classify_http_error(httpx.ReadTimeout("slow"), provider="openai", model="m")
    assert wrapped is not None
    assert (wrapped.retryable, wrapped.transient) == (False, True)

    class Provider:
        def __init__(self):
            self.calls = 0

        def complete(self, **_kwargs):
            self.calls += 1
            raise wrapped

    openai = Provider()
    registry = build_registry_from_mapping(
        {"uses": {"chat": {"ref": "openai:m", "fallbacks": ["gemini:g"]}}}
    )
    client = LLMClient(registry=registry, providers={"openai": openai})
    with pytest.raises(ModelUnavailableError) as caught:
        client.complete({"use": "chat", "messages": []})
    assert openai.calls == 1
    assert caught.value.transient  # even though the last model was only missing its key


def test_health_checks_the_database(db, client):
    resp = client.get("/health/")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_uptime_check_does_not_touch_the_database(client):
    # No db fixture: any query would raise.
    assert client.get("/health/live/").status_code == 200


def test_errors_are_logged_the_way_google_cloud_reads_them(monkeypatch):
    monkeypatch.setenv("GCP_PROJECT", "proj")
    try:
        raise ValueError("ação inválida")
    except ValueError:
        record = logging.LogRecord(
            "app", logging.ERROR, __file__, 1, "job %s", ("x",), sys.exc_info()
        )
    record.fields = {"event": "job.failed", "message": "cannot override"}
    record.trace_id = "a" * 32
    line = JsonFormatter().format(record)
    entry = json.loads(line)
    assert "\n" not in line
    assert entry["severity"] == "ERROR"
    assert entry["message"] == "job x"
    assert entry["event"] == "job.failed"
    assert entry["logging.googleapis.com/trace"] == f"projects/proj/traces/{'a' * 32}"
    assert "ValueError: ação inválida" in entry["stack_trace"]


def test_production_refuses_to_start_without_its_secrets():
    # Empty instead of absent, so that a local .env does not fill them in.
    secrets = dict.fromkeys(("DATABASE_URL", "DJANGO_SECRET_KEY", "INTERNAL_WORKER_TOKEN"), "")
    env = {**os.environ, "DROP_ENV": "prod", "OPENAI_API_KEY": "k", "RESEND_API_KEY": "k", **secrets}
    api = Path(__file__).resolve().parents[1]
    out = subprocess.run(
        [sys.executable, "-c", "import setup.settings.production"],
        cwd=api,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert out.returncode != 0
    assert "drop-env secret: DATABASE_URL, DJANGO_SECRET_KEY, INTERNAL_WORKER_TOKEN" in out.stderr


def test_startup_does_not_load_the_slow_libraries():
    code = (
        "import sys, django; django.setup()\n"
        "from django.urls import get_resolver; get_resolver().url_patterns\n"
        "print([m for m in ('pandas', 'openai', 'google.genai') if m in sys.modules])"
    )
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "setup.settings.test"}
    api = Path(__file__).resolve().parents[1]
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=api, env=env, capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "[]"
