"""
Resume model.

Each Resume row owns:

* the original PDF on disk (``media/resumes/...``),
* the text we extracted from it,
* a vector stored in the Qdrant ``resumes`` collection.

Deleting a Resume cleans up all three pieces.

Embedding/upsert happens explicitly via :meth:`index_in_qdrant` rather
than inside ``save()`` because the upload view needs to (a) save the
file, (b) parse the PDF, (c) fill ``extracted_text`` and only *then*
sync to Qdrant. Putting that pipeline inside ``save()`` would force us
to re-save the row, which is awkward.
"""

from __future__ import annotations

import logging
import os
import uuid

from django.db import models

logger = logging.getLogger(__name__)


def resume_upload_path(instance: "Resume", filename: str) -> str:
    # Use the qdrant_point_id (UUID) as the file basename so files don't
    # collide and aren't guessable from the original name.
    ext = os.path.splitext(filename)[1].lower() or ".pdf"
    return f"resumes/{instance.qdrant_point_id}{ext}"


class Resume(models.Model):
    pdf_file = models.FileField(upload_to=resume_upload_path)
    original_name = models.CharField(max_length=255, blank=True)
    extracted_text = models.TextField(blank=True)
    qdrant_point_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.original_name or f"resume #{self.pk}"

    # ---- Qdrant sync -----------------------------------------------------

    def index_in_qdrant(self) -> None:
        """Embed ``extracted_text`` and upsert into the resumes collection.

        Tolerates a Qdrant outage: the row still exists in Postgres and
        can be re-indexed later.
        """
        from services import embeddings, qdrant_service
        from services.qdrant_service import QdrantUnavailable

        if not self.extracted_text:
            return
        try:
            qdrant_service.ensure_collections()
            vector = embeddings.embed_text(self.extracted_text)
            qdrant_service.upsert_resume(
                point_id=str(self.qdrant_point_id),
                vector=vector,
                payload={
                    "resume_id": self.pk,
                    "original_name": self.original_name,
                },
            )
        except QdrantUnavailable:
            logger.warning("Qdrant unavailable - resume %s saved without sync", self.pk)
        except Exception:  # noqa: BLE001
            logger.exception("Failed to index resume %s", self.pk)

    # ---- Cleanup ---------------------------------------------------------

    def delete(self, *args, **kwargs):
        from services import qdrant_service

        point_id = str(self.qdrant_point_id)
        # Snapshot the storage path before the row goes away.
        try:
            file_storage = self.pdf_file.storage
            file_name = self.pdf_file.name
        except ValueError:
            file_storage, file_name = None, None

        result = super().delete(*args, **kwargs)

        if file_name and file_storage and file_storage.exists(file_name):
            try:
                file_storage.delete(file_name)
            except Exception:  # noqa: BLE001
                logger.exception("Failed to delete PDF file for resume %s", point_id)

        qdrant_service.delete_resume(point_id)
        return result
