"""
PDF text extraction with PyMuPDF.

Handles malformed PDFs and rejects inputs that are too short to embed
meaningfully.
"""

from __future__ import annotations

import logging
from typing import IO, Union

from django.conf import settings

logger = logging.getLogger(__name__)


class InvalidPDFError(ValueError):
    """Raised when a file isn't a usable PDF (corrupt, empty, or too short)."""


def extract_text(source: Union[str, IO[bytes], bytes]):
    """Extract clean text from a PDF.

    ``source`` can be a filesystem path, raw bytes, or any object exposing
    ``.read()``. Returns the concatenated, whitespace-collapsed text.
    """
    try:
        import fitz
    except ImportError as exc:
        raise InvalidPDFError("PyMuPDF not installed") from exc

    try:
        if isinstance(source, (bytes, bytearray)):
            doc = fitz.open(stream=bytes(source), filetype="pdf")
        elif isinstance(source, str):
            doc = fitz.open(source)
        else:
            data = source.read()
            doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise InvalidPDFError(f"Could not open PDF: {exc}") from exc

    try:
        chunks = []
        for page in doc:
            page_text = page.get_text("text") or ""
            chunks.append(page_text)
    finally:
        doc.close()

    text = "\n".join(chunks).strip()
    text = " ".join(text.split())  # collapse runs of whitespace

    min_len = getattr(settings, "MIN_TEXT_LENGTH", 30)
    if len(text) < min_len:
        raise InvalidPDFError(
            f"Extracted text is too short ({len(text)} chars; need at least {min_len}). "
            "Is this an image-only or empty PDF?"
        )

    return text
