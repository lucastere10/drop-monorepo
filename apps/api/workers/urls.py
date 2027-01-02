from django.urls import path

from workers.views import InternalWorkerView


class _Report(InternalWorkerView):
    job_type = "ai_report"


class _ReportChat(InternalWorkerView):
    job_type = "ai_report_chat"


class _CronRenew(InternalWorkerView):
    job_type = "cron_renew_credits"


class _CronCleanup(InternalWorkerView):
    job_type = "cron_cleanup_uploads"


urlpatterns = [
    path("ai_report/", _Report.as_view()),
    path("ai_report_chat/", _ReportChat.as_view()),
    path("cron_renew_credits/", _CronRenew.as_view()),
    path("cron_cleanup_uploads/", _CronCleanup.as_view()),
    # A job that an older version left in the queue: it fails at once and gives the credits back.
    path("<str:old_type>/", InternalWorkerView.as_view()),
]
