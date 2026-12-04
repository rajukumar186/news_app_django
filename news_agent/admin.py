from django.contrib import admin
from django.utils.html import format_html
from news_agent.models import MediaJob


@admin.register(MediaJob)
class MediaJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "headline",
        "status",
        "x_post_id",
        "ig_media_id",
        "fb_video_id",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("headline", "caption", "source_url", "x_post_id", "ig_media_id", "fb_video_id")
    readonly_fields = (
        "thumbnail_preview",
        "x_post_id",
        "ig_media_id",
        "fb_video_id",
        "created_at",
        "updated_at",
    )
    actions = ["mark_pending_review"]

    fieldsets = (
        ("Source & Status", {
            "fields": ("source_url", "status", "error"),
        }),
        ("Editorial Content", {
            "fields": ("headline", "caption"),
        }),
        ("Media Assets", {
            "fields": ("video_file", "thumbnail_file", "thumbnail_preview"),
        }),
        ("Published Platform IDs", {
            "fields": ("x_post_id", "ig_media_id", "fb_video_id"),
        }),
        ("Timestamps", {
            "fields": ("created_at", "updated_at"),
        }),
    )

    @admin.display(description="Thumbnail Preview")
    def thumbnail_preview(self, obj: MediaJob) -> str:
        if obj.thumbnail_file:
            return format_html(
                '<img src="{}" style="max-height: 220px; border-radius: 6px;" />',
                obj.thumbnail_file.url,
            )
        return "No thumbnail generated"

    @admin.action(description="Reset selected jobs to Pending Review")
    def mark_pending_review(self, request, queryset):
        queryset.update(status=MediaJob.Status.PENDING_REVIEW, error=None)