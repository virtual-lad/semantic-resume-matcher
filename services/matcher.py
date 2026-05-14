"""
Semantic matching orchestrator.

This is the single place views call when they need "given some text, find
the best-matching jobs". It hides the embedding step and the Qdrant call
behind a clean API.

ALGORITHM
---------------------------------------------------------
1. Take the input text (either resume text or pasted skills/experience).
2. Encode it with SentenceTransformers (all-MiniLM-L6-v2) into a 384-dim
   vector. The vector is normalised to unit length, so cosine similarity
   reduces to a dot product.
3. Ask Qdrant for the ``top_k`` points in the ``jobs`` collection whose
   stored vector has the highest cosine similarity to our query vector.
4. Qdrant returns hits sorted by score (descending). Each hit's payload
   carries the Postgres ``job_id``, which we use to load the full Job
   row so the template can show title/company/description.
5. We surface the cosine score as a percentage. For ``all-MiniLM-L6-v2``,
   well-matched job descriptions land in roughly the 0.4-0.8 range, so a
   ~60%+ score is a strong semantic match.

WHY IS THIS SEMANTIC AND NOT KEYWORD?
-------------------------------------
The model maps sentences with similar *meaning* to nearby points in
vector space. The query "I build REST APIs in Python" matches a job
titled "Backend Engineer (Django/Flask)" even though the two sentences
share no significant keywords - because their embeddings end up close
to each other.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import embeddings, qdrant_service

if TYPE_CHECKING:  # avoid runtime import cycle
    from jobs.models import Job


@dataclass(frozen=True)
class MatchResult:
    job: "Job"
    score: float  # raw cosine score, roughly [-1, 1] (in practice [0, 1])

    @property
    def similarity_pct(self):
        """Cosine score mapped onto 0-100 for display."""
        return round(max(self.score, 0.0) * 100, 1)


def _build_results(hits):
    """Convert Qdrant hits into MatchResult objects, preserving Qdrant's order.

    We fetch all matched Job rows in one query, then re-order them to
    match Qdrant's sort.
    """
    from jobs.models import Job

    if not hits:
        return []

    point_ids = [h.point_id for h in hits]
    jobs_by_point = {
        str(job.qdrant_point_id): job
        for job in Job.objects.filter(qdrant_point_id__in=point_ids)
    }

    results: list[MatchResult] = []
    for hit in hits:
        job = jobs_by_point.get(hit.point_id)
        if job is None:
            # Qdrant has a point with no Postgres counterpart - skip rather
            # than 500. Can happen briefly after a delete/upsert race.
            continue
        results.append(MatchResult(job=job, score=hit.score))
    return results


def match_from_text(text: str, top_k: int = 5):
    """Embed the text and return the top_k matching jobs."""
    vector = embeddings.embed_text(text)
    hits = qdrant_service.search_jobs(vector, top_k=top_k)
    return _build_results(hits)


def match_from_resume(resume, top_k: int = 5):
    """Match an already-stored Resume against the jobs collection."""
    return match_from_text(resume.extracted_text, top_k=top_k)
