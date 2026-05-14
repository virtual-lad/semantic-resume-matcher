"""
Resume views.

All flows live here:

* ``upload``        - GET form, POST creates resume + immediately shows matches.
* ``ResumeListView`` - lists stored resumes (subject to 24h TTL).
* ``ResumeDetailView`` - shows extracted text + a "view matches" CTA.
* ``delete``        - POST-only delete (cleans PDF file + Qdrant point).
* ``matches``       - top-5 jobs for a given resume.

Two views are rate-limited per-IP because the app has no auth:
* ``upload``      - 10/hour
* ``text_match``  - 30/hour (see matching app for the form-shell that calls it)
"""

from __future__ import annotations

import logging

from django.contrib import messages
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.generic import DetailView, ListView
from django_ratelimit.decorators import ratelimit

from services import matcher, retention
from services.pdf_parser import InvalidPDFError, extract_text
from services.qdrant_service import QdrantUnavailable

from .forms import ResumeUploadForm
from .models import Resume

logger = logging.getLogger(__name__)


@ratelimit(key="ip", rate="10/h", method="POST", block=True)
def upload(request):
    """Handle resume uploads.

    Steps on POST:
      1. Purge any resumes older than the TTL (lazy cleanup).
      2. Enforce the global cap (oldest are removed if we'd exceed it).
      3. Validate the upload form.
      4. Save the Resume row so the PDF lands on disk.
      5. Extract text with PyMuPDF.
      6. Index it in Qdrant.
      7. Redirect to the match results page.
    """
    if request.method == "POST":
        retention.purge_expired_resumes()
        retention.enforce_global_cap()

        form = ResumeUploadForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(request, "resumes/upload.html", {"form": form})

        resume: Resume = form.save(commit=False)
        resume.original_name = request.FILES["pdf_file"].name
        resume.save()  # writes the PDF to disk

        try:
            with resume.pdf_file.open("rb") as fh:
                resume.extracted_text = extract_text(fh)
        except InvalidPDFError as exc:
            resume.delete()
            messages.error(request, f"Could not read PDF: {exc}")
            return redirect("resumes:upload")
        except Exception:  # noqa: BLE001
            logger.exception("Unexpected error parsing PDF for resume %s", resume.pk)
            resume.delete()
            messages.error(request, "Something went wrong reading that PDF.")
            return redirect("resumes:upload")

        resume.save(update_fields=["extracted_text"])
        resume.index_in_qdrant()

        messages.success(request, "Resume uploaded and indexed.")
        return redirect("resumes:matches", pk=resume.pk)

    form = ResumeUploadForm()
    return render(request, "resumes/upload.html", {"form": form})


class ResumeListView(ListView):
    model = Resume
    template_name = "resumes/list.html"
    context_object_name = "resumes"
    paginate_by = 25


class ResumeDetailView(DetailView):
    model = Resume
    template_name = "resumes/detail.html"
    context_object_name = "resume"


def delete(request, pk: int):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    resume = get_object_or_404(Resume, pk=pk)
    resume.delete()
    messages.success(request, "Resume deleted.")
    return redirect("resumes:list")


def matches(request, pk: int):
    resume = get_object_or_404(Resume, pk=pk)
    try:
        results = matcher.match_from_resume(resume, top_k=5)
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
            "source_label": f"Resume: {resume.original_name or resume.pk}",
            "back_url": reverse("resumes:detail", args=[resume.pk]),
        },
    )
