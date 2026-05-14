"""
Stateless text-match flow.

The user pastes a skills/experience blob, we embed it on the fly, query
Qdrant, and render the same ``matching/results.html`` template used by
the resume-based flow. Nothing is persisted - the text is not stored
anywhere on the server.
"""

from __future__ import annotations

import logging

from django.shortcuts import render
from django.urls import reverse
from django_ratelimit.decorators import ratelimit

from resumes.forms import SkillsTextForm
from services import matcher
from services.qdrant_service import QdrantUnavailable

logger = logging.getLogger(__name__)


@ratelimit(key="ip", rate="30/h", method="POST", block=True)
def text_match(request):
    if request.method == "POST":
        form = SkillsTextForm(request.POST)
        if not form.is_valid():
            return render(request, "matching/text_match.html", {"form": form})

        text = form.cleaned_data["text"]
        try:
            results = matcher.match_from_text(text, top_k=5)
            warning = None
        except QdrantUnavailable as exc:
            results = []
            warning = f"Vector service unavailable: {exc}. Try again in a moment."

        return render(
            request,
            "matching/results.html",
            {
                "results": results,
                "warning": warning,
                "source_label": "Pasted skills text",
                "source_preview": text,
                "back_url": reverse("matching:text_match"),
            },
        )

    form = SkillsTextForm()
    return render(request, "matching/text_match.html", {"form": form})
