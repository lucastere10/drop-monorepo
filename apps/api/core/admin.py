from django.contrib import admin

from core.models import ProtectedUpload, Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "user", "written_by_ai", "is_public", "created_at")
    search_fields = ("title", "user__email")


@admin.register(ProtectedUpload)
class ProtectedUploadAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "size_bytes", "created_at", "expires_at")
    search_fields = ("user__email",)
