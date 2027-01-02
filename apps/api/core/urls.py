from django.urls import path

from core.views_reports import (
    ReportChatView,
    ReportClaimView,
    ReportDetailView,
    ReportListView,
    ReportMessagesView,
    ReportRewriteView,
    ReportUndoView,
    SharedReportView,
)
from core.views_uploads import ProtectedUploadView
from workers.views import JobDetailView

urlpatterns = [
    path("jobs/<uuid:pk>/", JobDetailView.as_view()),
    path("uploads/", ProtectedUploadView.as_view()),
    path("reports/", ReportListView.as_view()),
    path("reports/<uuid:pk>/", ReportDetailView.as_view()),
    path("reports/<uuid:pk>/undo/", ReportUndoView.as_view()),
    path("reports/<uuid:pk>/rewrite/", ReportRewriteView.as_view()),
    path("reports/<uuid:pk>/claim/", ReportClaimView.as_view()),
    path("reports/<uuid:pk>/chat/", ReportChatView.as_view()),
    path("reports/<uuid:pk>/messages/", ReportMessagesView.as_view()),
    path("share/reports/<str:token>/", SharedReportView.as_view()),
]
