from __future__ import annotations

from django.core.management.base import BaseCommand

from core.services.cleanup import cleanup_expired_uploads


class Command(BaseCommand):
    help = "Delete expired uploads and reports, and files that nothing points to"

    def handle(self, *args, **options):
        deleted = cleanup_expired_uploads()
        self.stdout.write(self.style.SUCCESS(f"Deleted {deleted} uploads"))
