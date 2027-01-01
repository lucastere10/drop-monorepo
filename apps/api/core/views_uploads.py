import logging

from django.core.exceptions import SuspiciousOperation
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.services.limits import RateLimited, check_upload, tier_limits
from core.services.protected_upload import UploadRefused, create_protected_upload

logger = logging.getLogger(__name__)

# Names of the fields and lines between them, which are not part of the tables.
MULTIPART_EXTRA_BYTES = 64 * 1024


def _refuse(code: str, message: str, http_status: int, details: dict | None = None) -> Response:
    return Response(
        {"code": code, "message": message, "details": details or {}}, status=http_status
    )


class ProtectedUploadView(APIView):
    """Receives the manifest and one CSV per table, as contracts/README.md describes."""

    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser]

    def post(self, request):
        user = request.user if request.user.is_authenticated else None
        try:
            check_upload(request)
        except RateLimited as exc:
            return _refuse(exc.code, exc.message, status.HTTP_429_TOO_MANY_REQUESTS)

        # Before reading the body, which may be huge.
        max_mb, _ = tier_limits(user)
        length = request.META.get("CONTENT_LENGTH") or "0"
        if int(length) > max_mb * 1024 * 1024 + MULTIPART_EXTRA_BYTES:
            return _refuse(
                "file_too_large", f"O envio passa de {max_mb} MB.", status.HTTP_400_BAD_REQUEST
            )

        try:
            fields, files = request.POST, request.FILES
        except SuspiciousOperation:
            # More parts, or a longer manifest, than Django accepts.
            return _refuse(
                "too_many_tables", "O envio tem tabelas demais.", status.HTTP_400_BAD_REQUEST
            )
        repeated = any(len(files.getlist(name)) > 1 for name in files)
        if set(fields) != {"manifest"} or len(fields.getlist("manifest")) > 1 or repeated:
            return _refuse(
                "invalid_manifest",
                "O envio precisa ter a lista de tabelas e um arquivo por tabela.",
                status.HTTP_400_BAD_REQUEST,
            )

        try:
            upload = create_protected_upload(
                user=user, manifest=fields["manifest"], files=dict(files.items())
            )
        except UploadRefused as exc:
            http_status = (
                status.HTTP_402_PAYMENT_REQUIRED
                if exc.code == "insufficient_credits"
                else status.HTTP_400_BAD_REQUEST
            )
            return _refuse(exc.code, exc.message, http_status, exc.details)

        tables = upload.manifest["tables"]
        logger.info(
            "protected upload stored id=%s",
            upload.id,
            extra={
                "fields": {
                    "event": "upload.stored",
                    "upload_id": str(upload.id),
                    "tables": len(tables),
                    "rows": sum(table["n_rows"] for table in tables),
                    "size_bytes": upload.size_bytes,
                }
            },
        )
        return Response(
            {
                "id": str(upload.id),
                "report_id": str(upload.reports.get().id),
                "expires_at": upload.expires_at,
                "tables": [
                    {"id": t["id"], "n_rows": t["n_rows"], "n_cols": len(t["columns"])}
                    for t in tables
                ],
            },
            status=status.HTTP_201_CREATED,
        )
