from django.db import transaction
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.services.credits import InsufficientCredits
from core.models import Report
from core.services.limits import (
    RateLimited,
    check_ai_jobs,
    check_anonymous_question,
    questions_left,
)
from core.services.report import service
from workers.models import Job
from workers.services.lifecycle import fail_stale_job, is_stale

_STATUS = {
    "not_found": status.HTTP_404_NOT_FOUND,
    "busy": status.HTTP_409_CONFLICT,
    "data_expired": status.HTTP_410_GONE,
    "insufficient_credits": status.HTTP_402_PAYMENT_REQUIRED,
    "rate_limited": status.HTTP_429_TOO_MANY_REQUESTS,
    "no_questions_left": status.HTTP_429_TOO_MANY_REQUESTS,
}


def refuse(code: str, message: str, details: dict | None = None) -> Response:
    return Response(
        {"code": code, "message": message, "details": details or {}},
        status=_STATUS.get(code, status.HTTP_400_BAD_REQUEST),
    )


def _no_credits(exc: InsufficientCredits) -> Response:
    details = {"required": exc.required, "balance": exc.balance}
    return refuse("insufficient_credits", str(exc), details)


def find_report(request, pk) -> Report | None:
    """The owner's, or one made without an account: who has its id made it, for 24 hours."""
    report = Report.objects.select_related("upload", "user").filter(pk=pk).first()
    if report is None or report.is_expired:
        return None
    if report.user_id is not None and report.user_id != request.user.id:
        return None
    return report


def _progress(report: Report) -> dict:
    """ready, writing or failed, and what to say about it."""
    if report.content:
        return {"status": "ready", "step": "", "error": ""}
    job = Job.objects.filter(pk=report.job_id).first()
    if job is not None and is_stale(job):
        fail_stale_job(job)
        job.refresh_from_db()
    if job is None or job.status == Job.Status.FAILED:
        error = (job.error if job else "") or "Não consegui escrever o relatório."
        return {"status": "failed", "step": "", "error": error}
    return {"status": "writing", "step": job.result.get("step", "waiting"), "error": ""}


def write_report(report: Report) -> dict:
    return {
        "id": str(report.id),
        **_progress(report),
        "title": report.title,
        "source": report.source,
        "content": report.content or None,
        "written_by_ai": report.written_by_ai,
        "can_undo": report.versions.exists(),
        "has_data": report.has_data,
        "questions_left": questions_left(report),
        "data_expires_at": report.upload.expires_at if report.has_data else None,
        "is_anonymous": report.user_id is None,
        "is_public": report.is_public,
        "share_token": report.share_token if report.is_public else "",
        "expires_at": report.expires_at,
        "created_at": report.created_at,
    }


class ReportListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        reports = Report.objects.filter(user=request.user).order_by("-created_at")
        fields = ("id", "title", "source", "is_public", "job_id", "created_at")
        # `content` is large, and the list only needs to know whether it is there.
        rows = reports.values(*fields)[:100]
        jobs = dict(
            Job.objects.filter(pk__in=[r["job_id"] for r in rows if not r["title"]]).values_list(
                "pk", "status"
            )
        )
        return Response(
            [
                {
                    "id": str(r["id"]),
                    "title": r["title"],
                    "source": r["source"],
                    "is_public": r["is_public"],
                    "created_at": r["created_at"],
                    "status": "ready"
                    if r["title"]
                    else "failed"
                    if jobs.get(r["job_id"]) in (None, Job.Status.FAILED)
                    else "writing",
                }
                for r in rows
            ]
        )


class _ReportView(APIView):
    """Finds the report, and answers the refusals of the service."""

    permission_classes = [AllowAny]
    report: Report | None = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.report = find_report(request, kwargs["pk"])

    def handle_exception(self, exc):
        if isinstance(exc, (service.ReportError, RateLimited)):
            response = refuse(exc.code, exc.message)
            response.exception = True
            return response
        return super().handle_exception(exc)

    def found(self) -> Report:
        if self.report is None:
            raise service.ReportError("not_found", "Relatório não encontrado.")
        return self.report


class ReportDetailView(_ReportView):
    def get(self, request, pk):
        return Response(write_report(self.found()))

    def patch(self, request, pk):
        report = self.found()
        blocks, public = request.data.get("blocks"), request.data.get("is_public")
        if blocks is not None:
            if not isinstance(blocks, list) or not all(isinstance(b, str) for b in blocks):
                return refuse("invalid_blocks", "A lista de blocos não é a deste relatório.")
            service.arrange(report, blocks)
        if isinstance(public, bool):
            service.set_public(report, public)
        return Response(write_report(report))

    def delete(self, request, pk):
        service.delete(self.found())
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReportUndoView(_ReportView):
    def post(self, request, pk):
        report = self.found()
        service.undo(report)
        return Response(write_report(report))


class ReportRewriteView(_ReportView):
    def post(self, request, pk):
        report = self.found()
        try:
            service.rewrite(report)
        except InsufficientCredits as exc:
            return _no_credits(exc)
        return Response(write_report(report), status=status.HTTP_202_ACCEPTED)


class ReportMessagesView(_ReportView):
    def get(self, request, pk):
        messages = self.found().messages.order_by("id")
        return Response(
            [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "queries": m.meta.get("queries", []),
                    "unchecked": m.meta.get("unchecked", []),
                    "changed": m.meta.get("changed", False),
                    "undone": m.meta.get("undone", False),
                }
                for m in messages
            ]
        )


class ReportChatView(_ReportView):
    def post(self, request, pk):
        report = self.found()
        try:
            with transaction.atomic():
                # One question at a time, or many sent together would pass the limits.
                Report.objects.select_for_update(of=("self",)).get(pk=report.pk)
                if report.user_id is None:
                    check_anonymous_question(request, report)
                else:
                    check_ai_jobs(request.user)
                job = service.ask(report, str(request.data.get("message") or ""))
        except InsufficientCredits as exc:
            return _no_credits(exc)
        return Response(
            {"job_id": str(job.id), "questions_left": questions_left(report)},
            status=status.HTTP_202_ACCEPTED,
        )


class ReportClaimView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        report = Report.objects.filter(pk=pk).first()
        if report is None:
            return refuse("not_found", "Relatório não encontrado.")
        try:
            return Response(write_report(service.claim(report, request.user)))
        except service.ReportError as exc:
            return refuse(exc.code, exc.message)


class SharedReportView(APIView):
    """The public link: only what the page shows."""

    permission_classes = [AllowAny]

    def get(self, request, token):
        report = Report.objects.filter(share_token=token, is_public=True).first()
        if report is None or report.is_expired or not report.content:
            return refuse("not_found", "Este link não existe ou já passou do prazo.")
        return Response(
            {
                "title": report.title,
                "source": report.source,
                "content": service.shared_content(report),
                "created_at": report.created_at,
            }
        )
