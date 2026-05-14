"""
Retention helpers.

Because the app has no auth, we treat uploaded resumes as ephemeral:

* Every resume older than ``settings.RESUME_TTL_HOURS`` is purged (file +
  DB row + Qdrant point).
* The total number of stored resumes is capped at
  ``settings.MAX_STORED_RESUMES``; if a new upload would exceed that,
  the oldest are removed first.

The upload view calls both functions in order, so the system self-heals
even without cron. A management command is provided for cron-based
cleanup at a steady cadence.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


def purge_expired_resumes():
    """Delete resumes older than the TTL. Returns the number purged."""
    from resumes.models import Resume  # local import: app-loading order

    cutoff = timezone.now() - timedelta(hours=settings.RESUME_TTL_HOURS)
    expired = Resume.objects.filter(created_at__lt=cutoff)
    count = expired.count()
    if not count:
        return 0

    for resume in expired:
        try:
            resume.delete()
        except Exception:
            logger.exception("Failed to purge resume id=%s", resume.pk)
    logger.info("Purged %d expired resume(s)", count)
    return count


def enforce_global_cap(max_count: int | None = None):
    """Trim the oldest resumes until ``count < max_count``. Returns purged count.

    Call this *before* inserting a new resume. The default cap comes
    from settings.MAX_STORED_RESUMES, but tests/callers can override.
    """
    from resumes.models import Resume

    cap = max_count if max_count else settings.MAX_STORED_RESUMES
    current = Resume.objects.count()
    # We're about to add one more, so make room for it.
    target = max(cap - 1, 0)
    if current <= target:
        return 0

    to_remove = current - target
    oldest = Resume.objects.order_by("created_at")[:to_remove]
    purged = 0
    for resume in list(oldest):
        try:
            resume.delete()
            purged += 1
        except Exception:
            logger.exception("Failed to enforce cap for resume id=%s", resume.pk)
    logger.info("Cap enforcement removed %d resume(s)", purged)
    return purged
