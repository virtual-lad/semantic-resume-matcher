"""
Cron-friendly command that deletes resumes older than the TTL.

Run hourly via crontab for steady cleanup; the upload view also calls
``services.retention.purge_expired_resumes`` lazily, so this command is
nice-to-have rather than mandatory.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand

from services import retention


class Command(BaseCommand):
    help = "Delete resumes older than RESUME_TTL_HOURS (file + DB row + Qdrant point)."

    def handle(self, *args, **options):
        purged = retention.purge_expired_resumes()
        if purged:
            self.stdout.write(self.style.SUCCESS(f"Purged {purged} expired resume(s)."))
        else:
            self.stdout.write("Nothing to purge.")
