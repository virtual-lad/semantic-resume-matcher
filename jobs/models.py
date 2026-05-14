"""
Job model.

Each Job has a counterpart point in the Qdrant ``jobs`` collection. The
two are kept in sync by overriding ``save()`` and ``delete()``:

* on save (create OR update): rebuild the embedding and upsert it.
* on delete: remove the corresponding Qdrant point.

If Qdrant is unreachable at save-time we still let the Postgres row be
written - that way data isn't lost. The next admin save (or a manual
``seed_jobs``) will resync the missing point.
"""

from __future__ import annotations

import logging
import uuid

from django.db import models, transaction

logger = logging.getLogger(__name__)


class Job(models.Model):
    title = models.CharField(max_length=200)
    company = models.CharField(max_length=200)
    description = models.TextField()
    required_skills = models.TextField(
        help_text="Comma- or newline-separated list of skills/tech.",
    )
    location = models.CharField(max_length=200, blank=True)
    salary = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Optional. Annual, in your local currency.",
    )

    # ID of the matching point in the Qdrant ``jobs`` collection.
    qdrant_point_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.title} @ {self.company}"

    # ---- embedding/sync helpers ------------------------------------------

    def embedding_text(self) -> str:
        """The text we feed into the embedder. Concatenates the fields
        that actually carry signal about role/skills."""
        parts = [self.title, self.company, self.required_skills, self.description]
        return "\n".join(p for p in parts if p)

    def _sync_to_qdrant(self) -> None:
        from services import embeddings, qdrant_service
        from services.qdrant_service import QdrantUnavailable

        try:
            qdrant_service.ensure_collections()
            vector = embeddings.embed_text(self.embedding_text())
            qdrant_service.upsert_job(
                point_id=str(self.qdrant_point_id),
                vector=vector,
                payload={
                    "job_id": self.pk,
                    "title": self.title,
                    "company": self.company,
                    "location": self.location,
                },
            )
        except QdrantUnavailable:
            logger.warning("Qdrant unavailable - job %s saved without sync", self.pk)
        except Exception:  # noqa: BLE001
            logger.exception("Failed to sync job %s to Qdrant", self.pk)

    # ---- save / delete overrides ----------------------------------------

    def save(self, *args, **kwargs):
        with transaction.atomic():
            super().save(*args, **kwargs)
        # Sync outside the transaction so a Qdrant hiccup doesn't roll back
        # the Postgres write.
        self._sync_to_qdrant()

    def delete(self, *args, **kwargs):
        from services import qdrant_service

        point_id = str(self.qdrant_point_id)
        result = super().delete(*args, **kwargs)
        qdrant_service.delete_job(point_id)
        return result
