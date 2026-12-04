import time
from django.conf import settings
import requests
import tweepy


def publish_to_x(video_path: str, caption: str) -> str:
    """Uploads video media via v1.1 chunked upload and creates a post via API v2."""
    auth = tweepy.OAuth1UserHandler(
        settings.X_API_KEY,
        settings.X_API_SECRET,
        settings.X_ACCESS_TOKEN,
        settings.X_ACCESS_TOKEN_SECRET,
    )
    api_v1 = tweepy.API(auth)

    client_v2 = tweepy.Client(
        consumer_key=settings.X_API_KEY,
        consumer_secret=settings.X_API_SECRET,
        access_token=settings.X_ACCESS_TOKEN,
        access_token_secret=settings.X_ACCESS_TOKEN_SECRET,
    )

    media = api_v1.chunked_upload(filename=video_path, media_category="tweet_video")
    resp = client_v2.create_tweet(text=caption, media_ids=[media.media_id])
    return str(resp.data["id"])


def publish_to_instagram_reel(
    video_url: str,
    caption: str,
    cover_url: str | None = None,
    poll_timeout_sec: int = 180,
) -> str:
    """Publishes a Reel via Instagram Graph API using a publicly accessible video_url."""
    if not settings.IG_USER_ID or not settings.META_PAGE_ACCESS_TOKEN:
        raise ValueError("IG_USER_ID and META_PAGE_ACCESS_TOKEN must be configured.")
    if video_url.startswith("http://localhost") or video_url.startswith("http://127.0.0.1"):
        raise ValueError("Instagram Graph API requires a publicly reachable HTTPS video_url.")

    base = f"https://graph.facebook.com/{settings.META_GRAPH_VERSION}"
    container_payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true",
        "access_token": settings.META_PAGE_ACCESS_TOKEN,
    }
    if cover_url and not (cover_url.startswith("http://localhost") or cover_url.startswith("http://127.0.0.1")):
        container_payload["cover_url"] = cover_url

    create_resp = requests.post(f"{base}/{settings.IG_USER_ID}/media", data=container_payload, timeout=30)
    create_resp.raise_for_status()
    creation_id = create_resp.json()["id"]

    deadline = time.monotonic() + poll_timeout_sec
    while time.monotonic() < deadline:
        status_resp = requests.get(
            f"{base}/{creation_id}",
            params={"fields": "status_code", "access_token": settings.META_PAGE_ACCESS_TOKEN},
            timeout=15,
        )
        status_resp.raise_for_status()
        code = status_resp.json().get("status_code")
        if code == "FINISHED":
            break
        if code == "ERROR":
            raise RuntimeError(f"Instagram container {creation_id} entered ERROR state.")
        time.sleep(3)
    else:
        raise TimeoutError(f"Timed out waiting for Instagram container {creation_id} to finish processing.")

    publish_resp = requests.post(
        f"{base}/{settings.IG_USER_ID}/media_publish",
        data={"creation_id": creation_id, "access_token": settings.META_PAGE_ACCESS_TOKEN},
        timeout=30,
    )
    publish_resp.raise_for_status()
    return str(publish_resp.json()["id"])


def publish_to_facebook_page(video_path: str, title: str, description: str) -> str:
    """Uploads an MP4 video directly to a Facebook Page."""
    if not settings.META_PAGE_ID or not settings.META_PAGE_ACCESS_TOKEN:
        raise ValueError("META_PAGE_ID and META_PAGE_ACCESS_TOKEN must be configured.")

    url = f"https://graph-video.facebook.com/{settings.META_GRAPH_VERSION}/{settings.META_PAGE_ID}/videos"
    with open(video_path, "rb") as vid_fp:
        resp = requests.post(
            url,
            data={
                "title": title[:100],
                "description": description,
                "access_token": settings.META_PAGE_ACCESS_TOKEN,
            },
            files={"source": ("news_video.mp4", vid_fp, "video/mp4")},
            timeout=180,
        )
    resp.raise_for_status()
    data = resp.json()
    return str(data.get("id") or data.get("post_id"))