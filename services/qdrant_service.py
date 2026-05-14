"""
Qdrant vector-database integration.

We keep two collections:

* ``jobs``    - one point per Job row. Used to match resumes/text -> jobs.
* ``resumes`` - one point per Resume row. Reserved for the "find similar
                resumes" feature; not yet exposed in the UI, but populated
                in lockstep so it's ready to switch on.

Both collections use 384-dim vectors and cosine distance, which matches
the output of ``all-MiniLM-L6-v2`` (vectors normalised to unit length).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Optional

from django.conf import settings

logger = logging.getLogger(__name__)


class QdrantUnavailable(RuntimeError):
    """Raised when the Qdrant service can't be reached. Views catch this
    and show a friendly message instead of a 500."""


# qdrant-client / models are imported lazily inside helpers so that Django
# can boot even if the package fails to import in some weird environment.


@dataclass(frozen=True)
class SearchHit:
    point_id: str
    score: float
    payload: dict[str, Any]


def _get_client():
    try:
        from qdrant_client import QdrantClient
    except ImportError as exc:
        raise QdrantUnavailable("qdrant-client is not installed") from exc

    try:
        return QdrantClient(
            url=settings.QDRANT_URL,
            api_key=settings.QDRANT_API_KEY,
            timeout=10,
        )
    except Exception as exc:
        raise QdrantUnavailable(str(exc)) from exc


def ensure_collections():
    """Create the two collections if they don't exist. Idempotent.

    Safe to call on every app startup or before the first write.
    """
    from qdrant_client.http import models as qm
    from qdrant_client.http.exceptions import UnexpectedResponse

    client = _get_client()
    distance = qm.Distance.COSINE
    vector_params = qm.VectorParams(size=settings.EMBEDDING_DIM, distance=distance)

    for name in (settings.QDRANT_JOBS_COLLECTION, settings.QDRANT_RESUMES_COLLECTION):
        try:
            client.get_collection(name)
            logger.debug("Qdrant collection %s already exists", name)
        except (UnexpectedResponse, ValueError):
            logger.info("Creating Qdrant collection %s", name)
            client.create_collection(collection_name=name, vectors_config=vector_params)
        except Exception as exc:
            raise QdrantUnavailable(str(exc)) from exc


def _upsert(collection: str, point_id: str, vector: list[float], payload: dict[str, Any]):
    from qdrant_client.http import models as qm

    client = _get_client()
    try:
        client.upsert(
            collection_name=collection,
            points=[qm.PointStruct(id=point_id, vector=vector, payload=payload)],
        )
    except Exception as exc:
        raise QdrantUnavailable(str(exc)) from exc


def _delete(collection: str, point_id: str):
    from qdrant_client.http import models as qm

    client = _get_client()
    try:
        client.delete(
            collection_name=collection,
            points_selector=qm.PointIdsList(points=[point_id]),
        )
    except Exception as exc:
        # Deletes are best-effort; don't fail user-facing flows if Qdrant
        # has already lost the point (e.g. crashed and lost its data).
        logger.warning("Qdrant delete failed for %s/%s: %s", collection, point_id, exc)


def _search(collection: str, vector: list[float], top_k: int) -> list[SearchHit]:
    """Run a similarity search and return ScoredPoint-style hits.

    qdrant-client 1.12+ deprecated/removed ``client.search()`` in favour of
    ``client.query_points()``, which returns a ``QueryResponse`` with a
    ``.points`` attribute. We fall back to ``search()`` for older client
    versions so the project keeps working across the qdrant-client range
    in requirements.txt.
    """
    client = _get_client()
    try:
        if hasattr(client, "query_points"):
            response = client.query_points(
                collection_name=collection,
                query=vector,
                limit=top_k,
                with_payload=True,
            )
            points = response.points
        else:  # legacy clients (< 1.12)
            points = client.search(
                collection_name=collection,
                query_vector=vector,
                limit=top_k,
                with_payload=True,
            )
    except Exception as exc:  # noqa: BLE001
        raise QdrantUnavailable(str(exc)) from exc

    return [
        SearchHit(point_id=str(p.id), score=float(p.score), payload=p.payload or {})
        for p in points
    ]


# --- Jobs --------------------------------------------------------------------

def upsert_job(point_id: str, vector: list[float], payload: dict[str, Any]) -> None:
    _upsert(settings.QDRANT_JOBS_COLLECTION, point_id, vector, payload)


def delete_job(point_id: str) -> None:
    _delete(settings.QDRANT_JOBS_COLLECTION, point_id)


def search_jobs(vector: list[float], top_k: int = 5) -> list[SearchHit]:
    return _search(settings.QDRANT_JOBS_COLLECTION, vector, top_k)


# --- Resumes -----------------------------------------------------------------

def upsert_resume(point_id: str, vector: list[float], payload: dict[str, Any]) -> None:
    _upsert(settings.QDRANT_RESUMES_COLLECTION, point_id, vector, payload)


def delete_resume(point_id: str) -> None:
    _delete(settings.QDRANT_RESUMES_COLLECTION, point_id)


def search_resumes(vector: list[float], top_k: int = 5) -> list[SearchHit]:
    return _search(settings.QDRANT_RESUMES_COLLECTION, vector, top_k)


def new_point_id() -> str:
    """Return a fresh UUID string suitable for use as a Qdrant point id."""
    return str(uuid.uuid4())
