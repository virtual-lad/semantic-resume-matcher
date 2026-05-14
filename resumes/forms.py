"""
Forms for the resumes app.

* ``ResumeUploadForm`` validates the uploaded PDF: extension, size, and
  basic sanity. PDF parsing happens in the view (so we can show a nice
  error message via Django messages).
* ``SkillsTextForm`` accepts a free-text skills/experience blob and
  enforces a minimum length so we don't embed garbage.
"""

from __future__ import annotations

import os

from django import forms
from django.conf import settings

from .models import Resume


class ResumeUploadForm(forms.ModelForm):
    class Meta:
        model = Resume
        fields = ["pdf_file"]
        widgets = {
            "pdf_file": forms.ClearableFileInput(attrs={
                "accept": "application/pdf,.pdf",
                "class": "form-control",
            }),
        }

    def clean_pdf_file(self):
        file = self.cleaned_data.get("pdf_file")
        if not file:
            raise forms.ValidationError("Please choose a PDF file.")

        name = (file.name or "").lower()
        if not name.endswith(".pdf"):
            raise forms.ValidationError("Only .pdf files are accepted.")

        max_mb = getattr(settings, "MAX_RESUME_UPLOAD_MB", 5)
        if file.size > max_mb * 1024 * 1024:
            raise forms.ValidationError(f"File is larger than {max_mb} MB.")

        return file


class SkillsTextForm(forms.Form):
    text = forms.CharField(
        label="Skills, experience, preferences",
        widget=forms.Textarea(attrs={
            "rows": 6,
            "class": "form-control",
            "placeholder": (
                "e.g. I know Python, Django, REST APIs and PostgreSQL. "
                "I'm looking for backend roles, ideally remote."
            ),
        }),
        min_length=getattr(settings, "MIN_TEXT_LENGTH", 30),
        error_messages={
            "min_length": (
                "Please describe your skills/experience in at least "
                "%(limit_value)d characters so the matcher has something to work with."
            ),
        },
    )

    def clean_text(self):
        text = self.cleaned_data["text"].strip()
        min_len = getattr(settings, "MIN_TEXT_LENGTH", 30)
        if len(text) < min_len:
            raise forms.ValidationError(
                f"Please enter at least {min_len} non-whitespace characters."
            )
        return text
