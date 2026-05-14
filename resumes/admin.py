from django.contrib import admin

from .models import Resume


@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ("original_name", "created_at", "qdrant_point_id")
    search_fields = ("original_name", "extracted_text")
    readonly_fields = ("qdrant_point_id", "created_at", "extracted_text")
