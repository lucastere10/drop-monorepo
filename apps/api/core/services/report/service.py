"""Reports from the upload to the public link."""

from __future__ import annotations

import logging
import secrets
from collections.abc import Iterable
from typing import TYPE_CHECKING

from django.conf import settings
from django.db import transaction

from accounts.services.credits import refund
from core.models import ProtectedUpload, Report, ReportMessage, ReportVersion
from core.services.limits import anonymous_jobs_today
from core.services.report.facts import fill, needed
from workers.models import Job

if TYPE_CHECKING:  # It brings pandas, which is slow to load.
    from core.services.findings.engine import Analysis

logger = logging.getLogger(__name__)

JOB_TYPE = "ai_report"
# The price of the text, the same as the summary of a single file.
CREDIT_ACTION = "ai.overview"
MAX_VERSIONS = 20

CHAT_JOB_TYPE = "ai_report_chat"
CHAT_CREDIT_ACTION = "ai.chat_message"
MAX_QUESTION = 1000
# How many messages the AI reads again.
HISTORY = 12
UNDONE = "\n\n(A pessoa desfez esta mudança. O relatório voltou ao que era antes dela.)"


class ReportError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def start_report(upload: ProtectedUpload) -> Report:
    """Call it inside the transaction of the upload: both exist, or neither does."""
    report = Report.objects.create(
        user=upload.user,
        upload=upload,
        source=_source(upload),
        expires_at=None if upload.user_id else upload.expires_at,
    )
    _enqueue(report)
    return report


def _source(upload: ProtectedUpload) -> str:
    """The masked names of the files, in the order they came."""
    names = dict.fromkeys(t["source"]["file_name"] for t in upload.manifest["tables"])
    text = ", ".join(names)
    return text if len(text) <= 300 else f"{text[:297]}..."


def _enqueue(report: Report) -> None:
    from workers.services.dispatch import enqueue_job

    user = report.user
    job = enqueue_job(
        user=user,
        job_type=JOB_TYPE,
        payload={"report_id": str(report.id)},
        credit_action=CREDIT_ACTION if user else "",
        charge=user is not None,
    )
    report.job_id = job.id
    report.save(update_fields=["job_id", "updated_at"])


def generate(job: Job) -> dict:
    """The job: find, choose, write, check, save."""
    from core.services.findings import analyze
    from core.services.protected_upload import load_protected_tables
    from core.services.report.compose import compose
    from core.services.report.overview import overview
    from core.services.report.tables import describe_tables
    from workers.services.llm_factory import get_llm_client

    report = Report.objects.select_related("upload").get(pk=job.payload["report_id"])
    upload = report.upload
    if upload is None:
        raise ValueError("Os dados deste relatório já foram apagados. Envie os arquivos de novo.")
    _tell(job, "crossing")
    data = load_protected_tables(upload)
    analysis = analyze(data, upload.manifest)
    _tell(job, "writing")
    tables = [{"nome": t["id"], "linhas": t["n_rows"]} for t in upload.manifest["tables"]]
    # This job already counts. Over the limit the report still comes out, in plain sentences.
    over = report.user_id is None and anonymous_jobs_today() > settings.ANONYMOUS_AI_JOBS_PER_DAY
    llm = None if over else get_llm_client()
    composed = compose(llm, analysis.findings, analysis.quality, tables)
    content = with_facts(composed.content, analysis, overview(data, upload.manifest))

    report.candidates = {
        "findings": analysis.findings,
        "quality": analysis.quality,
        **describe_tables(data, upload.manifest),
    }
    report.content = content
    report.written_by_ai = composed.by_ai
    report.title = title_of(content)
    report.save()
    if not composed.by_ai:
        _give_back(job)
    logger.info(
        "report ready id=%s",
        report.id,
        extra={
            "fields": {
                "event": "report.ready",
                "report_id": str(report.id),
                "by_ai": composed.by_ai,
                "tests": analysis.tests,
                "findings": len(analysis.findings),
                "blocks": len(content["blocks"]),
                "grade": analysis.health["grade"],
            }
        },
    )
    return {"report_id": str(report.id), "by_ai": composed.by_ai}


def with_facts(content: dict, analysis: Analysis, size: dict | None) -> dict:
    """The parts that no AI writes: the health of the data and the size of things."""
    hidden = len(analysis.quality) - len(content["quality"])
    out = {**content, "health": {**analysis.health, "hidden": hidden}}
    return {**out, "overview": size} if size else out


def _tell(job: Job, step: str) -> None:
    """The page shows it while the person waits."""
    job.result = {"step": step}
    job.save(update_fields=["result", "updated_at"])


def _give_back(job: Job) -> None:
    """The credits pay for the text of the AI, and there was none."""
    if job.user_id and job.credits_debited and not job.credits_refunded:
        refund(job.user, action=job.credit_action, reference_id=str(job.id))
        job.credits_refunded = True
        job.save(update_fields=["credits_refunded"])


# --- the conversation -------------------------------------------------------------------------------


def ask(report: Report, question: str) -> Job:
    """Puts a question in the queue. The answer and any change come with the job."""
    from core.services.personal_data import find_personal_data
    from workers.services.dispatch import enqueue_job

    question = question.strip()
    if not report.content:
        raise ReportError("not_ready", "O relatório ainda não está pronto.")
    if not report.has_data:
        raise ReportError(
            "data_expired",
            "Os dados mascarados já foram apagados. Envie os arquivos de novo para conversar.",
        )
    if not question or len(question) > MAX_QUESTION:
        raise ReportError(
            "invalid_question", f"Escreva uma pergunta de até {MAX_QUESTION} caracteres."
        )
    # The browser already put codes in the place of names. This is the second barrier.
    if find_personal_data(question):
        raise ReportError(
            "personal_data_found",
            "A pergunta tem um CPF, CNPJ ou e-mail. Pergunte sem ele, ou use o nome da pessoa.",
        )
    if is_busy(report):
        raise ReportError("busy", "Ainda estou respondendo à pergunta anterior.")
    return enqueue_job(
        user=report.user,
        job_type=CHAT_JOB_TYPE,
        payload={"report_id": str(report.id), "question": question},
        credit_action=CHAT_CREDIT_ACTION if report.user_id else "",
        charge=report.user_id is not None,
    )


def reply(job: Job) -> dict:
    """The job: answer with the data, change the report if asked, save both."""
    from core.services.protected_upload import load_protected_tables
    from core.services.report.chat import Agent
    from workers.services.llm_factory import get_llm_client

    report = Report.objects.select_related("upload").get(pk=job.payload["report_id"])
    question = job.payload["question"]
    if not report.has_data:
        raise ValueError("Os dados mascarados já foram apagados. Envie os arquivos de novo.")
    # Filtered here: in SQL, `exclude` on a key of a JSON also drops the rows without that key.
    last = report.messages.order_by("-id").values("role", "content", "meta")[: HISTORY + 1]
    history = [
        {"role": m["role"], "content": m["content"] + UNDONE * bool(m["meta"].get("undone"))}
        for m in reversed(last)
        if m["meta"].get("job_id") != str(job.id)
    ]
    # A job that runs again must not repeat the question.
    ReportMessage.objects.get_or_create(
        report=report,
        role=ReportMessage.Role.USER,
        meta__job_id=str(job.id),
        defaults={"content": question, "meta": {"job_id": str(job.id)}},
    )

    def tell(steps: list[str]) -> None:
        job.result = {"steps": steps}
        job.save(update_fields=["result", "updated_at"])

    agent = Agent(
        llm=get_llm_client(),
        content=report.content,
        candidates=report.candidates,
        tables=load_protected_tables(report.upload),
        manifest=report.upload.manifest,
        on_step=tell,
    )
    answer = agent.answer(question, history)
    with transaction.atomic():
        message = ReportMessage.objects.create(
            report=report,
            role=ReportMessage.Role.ASSISTANT,
            content=answer.text,
            meta={
                "queries": answer.queries,
                "unchecked": answer.unchecked,
                "changed": answer.content is not None,
            },
        )
        if answer.content is not None:
            save_content(report, answer.content, message)
    return {"steps": answer.steps, "changed": answer.content is not None}


def title_of(content: dict) -> str:
    return fill(content["headline"], content["findings"])[:200]


def rewrite(report: Report) -> None:
    """Try again after a failure, or after a report that had to be written without the AI."""
    if not report.has_data:
        raise ReportError(
            "data_expired", "Os dados deste envio já foram apagados. Envie os arquivos de novo."
        )
    if report.content and report.written_by_ai:
        raise ReportError("already_written", "Este relatório já está pronto.")
    if is_busy(report):
        raise ReportError("busy", "O relatório ainda está sendo escrito.")
    if report.user_id is None and anonymous_jobs_today() >= settings.ANONYMOUS_AI_JOBS_PER_DAY:
        raise ReportError(
            "rate_limited",
            "A IA chegou ao limite de hoje para quem não tem conta. Entre para continuar.",
        )
    _enqueue(report)


def is_busy(report: Report) -> bool:
    return Job.objects.filter(
        payload__report_id=str(report.id),
        status__in=(Job.Status.QUEUED, Job.Status.RUNNING),
    ).exists()


@transaction.atomic
def save_content(report: Report, content: dict, message: ReportMessage | None = None) -> None:
    """Keep what was there, for the undo."""
    ReportVersion.objects.create(report=report, content=report.content, message=message)
    old = report.versions.order_by("-id").values_list("id", flat=True)[MAX_VERSIONS:]
    ReportVersion.objects.filter(id__in=list(old)).delete()
    content = {**content, "findings": needed(content, content["findings"])}
    report.content = content
    report.title = title_of(content)
    report.save(update_fields=["content", "title", "updated_at"])


@transaction.atomic
def undo(report: Report) -> None:
    last = report.versions.select_related("message").order_by("-id").first()
    if last is None:
        raise ReportError("nothing_to_undo", "Não há mudança para desfazer.")
    if last.message is not None:
        # The chat reads it, or it would go on as if the change were still there.
        last.message.meta["undone"] = True
        last.message.save(update_fields=["meta"])
    report.content = last.content
    report.title = title_of(last.content)
    report.save(update_fields=["content", "title", "updated_at"])
    last.delete()


def arrange(report: Report, block_ids: list[str]) -> None:
    """The new order of the blocks. One that is not in the list leaves the report."""
    blocks = {b["id"]: b for b in report.content.get("blocks", [])}
    if len(set(block_ids)) < len(block_ids) or not set(block_ids) <= set(blocks):
        raise ReportError("invalid_blocks", "A lista de blocos não é a deste relatório.")
    if block_ids != list(blocks):
        save_content(report, {**report.content, "blocks": [blocks[i] for i in block_ids]})


def shared_content(report: Report) -> dict:
    """What the public link shows. Which rows have a problem is for who will correct them."""
    quality = [{k: v for k, v in q.items() if k != "rows"} for q in report.content["quality"]]
    return {**report.content, "quality": quality}


def set_public(report: Report, public: bool) -> None:
    if public and not report.content:
        raise ReportError("not_ready", "O relatório ainda não está pronto.")
    report.is_public = public
    if public and not report.share_token:
        report.share_token = secrets.token_urlsafe(24)
    report.save(update_fields=["is_public", "share_token", "updated_at"])


def delete(report: Report) -> None:
    """With the masked tables it came from: who deletes a report wants nothing left."""
    from core.services.cleanup import delete_protected_upload

    with transaction.atomic():
        upload = report.upload
        forget_questions([report.pk])
        report.delete()
        if upload is not None:
            delete_protected_upload(upload)


def forget_questions(report_ids: Iterable) -> None:
    """The jobs stay, because the limits count them, but not what the person wrote in them."""
    ids = [str(pk) for pk in report_ids]
    Job.objects.filter(payload__report_id__in=ids).update(payload={}, result={})


@transaction.atomic
def claim(report: Report, user) -> Report:
    """Who made it without an account and then signed in keeps it."""
    locked = Report.objects.select_for_update(of=("self",)).get(pk=report.pk)
    if locked.user_id == user.id:
        return locked
    if locked.user_id is not None or locked.is_expired:
        raise ReportError("not_found", "Relatório não encontrado.")
    locked.user = user
    locked.expires_at = None
    locked.save(update_fields=["user", "expires_at", "updated_at"])
    upload = locked.upload
    if upload is not None and upload.user_id is None:
        upload.user = user
        upload.expires_at = ProtectedUpload.expiry_for(user)
        upload.save(update_fields=["user", "expires_at"])
    return locked
