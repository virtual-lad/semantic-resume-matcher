"""
Embedding service.

Wraps SentenceTransformers behind two tiny functions. The model is loaded
once per process (it's ~90 MB and takes ~1-2 seconds to initialise), then
reused for every request.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Iterable

from django.conf import settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_model():
    """Return a singleton SentenceTransformer model.

    Imported lazily so that ``manage.py`` commands that don't touch embeddings
    (e.g. ``migrate``) don't pay the import cost.
    """
    from sentence_transformers import SentenceTransformer

    name = settings.EMBEDDING_MODEL_NAME
    logger.info("Loading embedding model: %s", name)
    return SentenceTransformer(name)


def embed_text(text: str):
    """Embed a single piece of text into a 384-dim vector."""
    if not text or not text.strip():
        raise ValueError("Cannot embed empty text.")
    vector = get_model().encode(text, normalize_embeddings=True)
    return vector.tolist()


def embed_texts(texts: Iterable[str]):
    """Embed many texts in a single batch (faster than one-by-one)."""
    items = [t for t in texts if t and t.strip()]
    if not items:
        return []
    vectors = get_model().encode(items, normalize_embeddings=True, batch_size=16)
    return [v.tolist() for v in vectors]
