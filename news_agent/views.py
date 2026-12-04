from pathlib import Path
from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from news_agent.models import MediaJob
from news_agent.pipeline import (
    build_thumbnail,
    download_video,
    extract_frame,
    generate_polished_copy,
)
from news_agent.publisher import (
    publish_to_facebook_page,
    publish_to_instagram_reel,
    publish_to_x,
)

ALL_PLATFORMS = ["x", "instagram", "facebook"]


class MediaJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = MediaJob
        fields = [
            "id",
            "source_url",
            "status",
            "video_file",
            "thumbnail_file",
            "headline",
            "caption",
            "x_post_id",
            "ig_media_id",
            "fb_video_id",
            "error",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "video_file",
            "thumbnail_file",
            "x_post_id",
            "ig_media_id",
            "fb_video_id",
            "error",
            "created_at",
            "updated_at",
        ]


@api_view(["POST"])
def ingest_video(request):
    source_url = (request.data.get("source_url") or "").strip()
    raw_notes = (request.data.get("raw_notes") or "").strip()

    if not source_url:
        return Response({"detail": "source_url is required."}, status=status.HTTP_400_BAD_REQUEST)

    job = MediaJob.objects.create(source_url=source_url)
    media_root = Path(settings.MEDIA_ROOT)
    rel_raw_frame = Path("thumbnails") / f"raw_{job.pk}.jpg"
    rel_thumb = Path("thumbnails") / f"thumb_{job.pk}.jpg"

    try:
        downloaded = download_video(source_url, media_root / "videos", prefix=f"job_{job.pk}")
        rel_video = Path("videos") / downloaded.name

        extract_frame(media_root / rel_video, media_root / rel_raw_frame, timestamp_sec=2)
        headline, caption = generate_polished_copy(
            video_path=media_root / rel_video,
            raw_notes=raw_notes,
            brand_name=settings.BRAND_NAME,
            site_domain=settings.SITE_DOMAIN,
            contact_email=settings.CONTACT_EMAIL,
        )
        build_thumbnail(
            frame_path=media_root / rel_raw_frame,
            output_path=media_root / rel_thumb,
            headline=headline,
            badge_text=settings.BRAND_NAME.upper(),
        )

        raw_abs = media_root / rel_raw_frame
        if raw_abs.exists():
            raw_abs.unlink()

        job.video_file.name = str(rel_video).replace("\\", "/")
        job.thumbnail_file.name = str(rel_thumb).replace("\\", "/")
        job.headline = headline
        job.caption = caption
        job.status = MediaJob.Status.PENDING_REVIEW
        job.error = None
        job.save()
        return Response(MediaJobSerializer(job, context={"request": request}).data, status=status.HTTP_201_CREATED)

    except Exception as exc:
        job.status = MediaJob.Status.FAILED
        job.error = str(exc)
        job.save()
        return Response(MediaJobSerializer(job, context={"request": request}).data, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
def list_jobs(request):
    jobs = MediaJob.objects.all()
    return Response(MediaJobSerializer(jobs, many=True, context={"request": request}).data)


@api_view(["POST"])
def publish_job(request, job_id: int):
    job = get_object_or_404(MediaJob, pk=job_id)
    if not job.video_file:
        return Response({"detail": "No video file attached to this job."}, status=status.HTTP_400_BAD_REQUEST)

    final_caption = (request.data.get("caption") or job.caption).strip()
    if not final_caption:
        return Response({"detail": "Caption cannot be empty."}, status=status.HTTP_400_BAD_REQUEST)

    requested_platforms = request.data.get("platforms") or ALL_PLATFORMS
    platforms = [p.lower() for p in requested_platforms if p.lower() in ALL_PLATFORMS]
    if not platforms:
        return Response({"detail": "Select at least one valid platform: x, instagram, facebook."}, status=status.HTTP_400_BAD_REQUEST)

    video_url = request.build_absolute_uri(job.video_file.url)
    cover_url = request.build_absolute_uri(job.thumbnail_file.url) if job.thumbnail_file else None

    errors: list[str] = []
    succeeded = 0

    for platform in platforms:
        try:
            if platform == "x":
                job.x_post_id = publish_to_x(job.video_file.path, final_caption)
            elif platform == "instagram":
                job.ig_media_id = publish_to_instagram_reel(
                    video_url=video_url,
                    caption=final_caption,
                    cover_url=cover_url,
                )
            elif platform == "facebook":
                job.fb_video_id = publish_to_facebook_page(
                    video_path=job.video_file.path,
                    title=job.headline or f"{settings.BRAND_NAME} News Update",
                    description=final_caption,
                )
            succeeded += 1
        except Exception as exc:
            errors.append(f"{platform}: {exc}")

    job.caption = final_caption
    if errors and succeeded == 0:
        job.status = MediaJob.Status.FAILED
    elif errors:
        job.status = MediaJob.Status.PARTIAL
    else:
        job.status = MediaJob.Status.PUBLISHED

    job.error = "\n".join(errors) if errors else None
    job.save()

    http_status = status.HTTP_500_INTERNAL_SERVER_ERROR if succeeded == 0 else status.HTTP_200_OK
    return Response(MediaJobSerializer(job, context={"request": request}).data, status=http_status)