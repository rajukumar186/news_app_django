from django.db import models


class MediaJob(models.Model):
    class Status(models.TextChoices):
        PENDING_REVIEW = "pending_review", "Pending Review"
        PUBLISHED = "published", "Published"
        PARTIAL = "partial", "Partially Published"
        FAILED = "failed", "Failed"

    source_url = models.URLField(max_length=1000)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING_REVIEW,
    )
    video_file = models.FileField(upload_to="videos/", blank=True, null=True)
    thumbnail_file = models.ImageField(upload_to="thumbnails/", blank=True, null=True)
    headline = models.CharField(max_length=120, blank=True)
    caption = models.TextField(blank=True)
    x_post_id = models.CharField(max_length=64, blank=True, null=True)
    ig_media_id = models.CharField(max_length=64, blank=True, null=True)
    fb_video_id = models.CharField(max_length=64, blank=True, null=True)
    error = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Job #{self.pk} ({self.status}) - {self.headline or self.source_url}"