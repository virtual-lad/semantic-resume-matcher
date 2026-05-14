from django.contrib import admin

from .models import Job


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "location", "salary", "updated_at")
    search_fields = ("title", "company", "required_skills", "description")
    list_filter = ("company", "location")
    readonly_fields = ("qdrant_point_id", "created_at", "updated_at")
    fieldsets = (
        (None, {"fields": ("title", "company", "location", "salary")}),
        ("Content", {"fields": ("description", "required_skills")}),
        ("Vector DB", {"fields": ("qdrant_point_id",), "classes": ("collapse",)}),
        ("Timestamps", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )
