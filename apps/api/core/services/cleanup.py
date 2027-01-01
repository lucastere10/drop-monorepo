from __future__ import annotations

import logging
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from core.models import (
    Analysis,
    ProtectedTable,
    ProtectedUpload,
    RateLimitEvent,
    Report,
    UploadedFile,
)
from core.services.storage import get_storage

logger = logging.getLogger(__name__)


def cleanup_expired_uploads(*, days: int = 30) -> int:
    """Delete expired data and stale upload files. Returns deleted count."""
    storage = get_storage()
    deleted = 0

    # With or without an account.
    for upload in ProtectedUpload.objects.filter(expires_at__lt=timezone.now()):
        delete_protected_upload(upload)
        deleted += 1

    # Only the reports made without an account have a date.
    from core.services.report.service import forget_questions

    gone = Report.objects.filter(expires_at__lt=timezone.now())
    forget_questions(gone.values_list("pk", flat=True))
    gone.delete()

    # They hold the address of visitors, and only the last hour counts.
    RateLimitEvent.objects.filter(created_at__lt=timezone.now() - timedelta(days=1)).delete()

    expired = Analysis.objects.filter(user__isnull=True, expires_at__lt=timezone.now())
    for analysis in expired.select_related("uploaded_file"):
        key = analysis.uploaded_file.storage_key
        analysis.delete()
        _delete_file(storage, key)
        deleted += 1

    cutoff = timezone.now() - timedelta(days=days)
    for uf in UploadedFile.objects.filter(created_at__lt=cutoff):
        has_public = uf.analyses.filter(is_public=True).exists()
        if has_public:
            continue
        if uf.analyses.exists() and uf.user_id is not None:
            continue
        _delete_file(storage, uf.storage_key)
        uf.delete()
        deleted += 1

    root = Path(settings.LOCAL_STORAGE_ROOT)
    if root.exists():
        keys = set(UploadedFile.objects.values_list("storage_key", flat=True))
        keys.update(ProtectedTable.objects.values_list("storage_key", flat=True))
        # The folder is shared by all instances: a recent file may be an upload in progress.
        recent = (timezone.now() - timedelta(days=1)).timestamp()
        for path in root.iterdir():
            if path.is_file() and path.name not in keys and path.stat().st_mtime < recent:
                path.unlink(missing_ok=True)

    return deleted


def delete_protected_upload(upload: ProtectedUpload) -> None:
    keys = list(upload.tables.values_list("storage_key", flat=True))
    upload.delete()
    storage = get_storage()
    for key in keys:
        _delete_file(storage, key)


def _delete_file(storage, key: str) -> None:
    try:
        storage.delete(key)
    except OSError:
        logger.exception("could not delete upload")
