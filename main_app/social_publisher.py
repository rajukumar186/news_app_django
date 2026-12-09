import os
import time
import uuid
import requests
from django.conf import settings
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .meta_token_service import get_active_meta_config

BRAND_SITE = "thepeoplesera.com"
SUPPORT_EMAIL = "support@thepeoplesera.com"
DEFAULT_BRAND_TAGS = "#ThePeoplesEra #NewsUpdate"


def get_meta_credentials() -> dict[str, str]:
    cfg = get_active_meta_config()
    if cfg and cfg.meta_access_token:
        return {
            "meta_access_token": cfg.meta_access_token,
            "fb_page_id": cfg.fb_page_id or os.environ.get("FB_PAGE_ID", ""),
            "fb_page_access_token": cfg.fb_page_access_token or cfg.meta_access_token,
            "ig_user_id": cfg.ig_user_id or os.environ.get("IG_USER_ID", ""),
        }
    return {
        "meta_access_token": os.environ.get("META_ACCESS_TOKEN", ""),
        "fb_page_id": os.environ.get("FB_PAGE_ID", ""),
        "fb_page_access_token": os.environ.get("FB_PAGE_ACCESS_TOKEN", ""),
        "ig_user_id": os.environ.get("IG_USER_ID", ""),
    }


def _require_meta_keys(creds: dict[str, str], keys: tuple[str, ...]) -> None:
    missing = [k for k in keys if not (creds.get(k) or "").strip()]
    if missing:
        raise ValueError(
            f"Missing Meta credentials: {', '.join(missing)}. "
            "Configure them in MetaTokenConfig (DB) or environment variables."
        )


def save_temp_upload(uploaded_file) -> str:
    temp_dir = os.path.join(settings.MEDIA_ROOT, "temp_publish")
    os.makedirs(temp_dir, exist_ok=True)
    ext = uploaded_file.name.rsplit(".", 1)[-1].lower()
    filename = f"{uuid.uuid4().hex}.{ext}"
    path = os.path.join(temp_dir, filename)
    with open(path, "wb") as out:
        for chunk in uploaded_file.chunks():
            out.write(chunk)
    return path


def build_public_media_url(file_path: str) -> str:
    rel_path = os.path.relpath(file_path, settings.MEDIA_ROOT).replace("\\", "/")
    base_url = os.environ.get("SITE_URL") or os.environ.get("PUBLIC_SITE_URL", "")
    if not base_url.strip():
        raise ValueError("Missing SITE_URL / PUBLIC_SITE_URL environment variable.")
    return f"{base_url.rstrip('/')}{settings.MEDIA_URL}{rel_path}"


def build_final_caption(caption: str, hashtags: str) -> str:
    tags_clean = " ".join(
        tag if tag.startswith("#") else f"#{tag}"
        for tag in hashtags.split()
        if tag.strip()
    )
    combined_tags = f"{tags_clean} {DEFAULT_BRAND_TAGS}".strip()
    return (
        f"{caption.strip()}\n\n"
        f"{combined_tags}\n"
        f"Source: {BRAND_SITE} | Contact: {SUPPORT_EMAIL}\n"
        f"Disclaimer: Shared for news and informational purposes."
    )


# ================= VIDEO APIS =================

def publish_video_to_youtube(video_path: str, title: str, description: str) -> str:
    creds = Credentials.from_authorized_user_file(
        os.environ["YT_TOKEN_FILE"],
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title[:95],
            "description": description,
            "categoryId": "25",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4")
    res = youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    return res["id"]


def publish_video_to_instagram_reel(public_video_url: str, caption: str) -> str:
    creds = get_meta_credentials()
    _require_meta_keys(creds, ("ig_user_id", "meta_access_token"))

    ig_id = creds["ig_user_id"]
    token = creds["meta_access_token"]
    base = f"https://graph.facebook.com/v26.0/{ig_id}"

    create_res = requests.post(
        f"{base}/media",
        data={
            "media_type": "REELS",
            "video_url": public_video_url,
            "caption": caption,
            "share_to_feed": "true",
            "access_token": token,
        },
        timeout=30,
    ).json()
    creation_id = create_res.get("id")
    if not creation_id:
        raise RuntimeError(f"Instagram Reel container failed: {create_res}")

    for _ in range(24):
        status = requests.get(
            f"https://graph.facebook.com/v26.0/{creation_id}",
            params={"fields": "status_code", "access_token": token},
            timeout=15,
        ).json().get("status_code")
        if status == "FINISHED":
            break
        if status == "ERROR":
            raise RuntimeError("Instagram Reel processing failed.")
        time.sleep(5)

    pub_res = requests.post(
        f"{base}/media_publish",
        data={"creation_id": creation_id, "access_token": token},
        timeout=30,
    ).json()
    if "id" not in pub_res:
        raise RuntimeError(f"Instagram Reel publish failed: {pub_res}")
    return pub_res["id"]


def publish_video_to_facebook_reel(video_path: str, description: str) -> str:
    creds = get_meta_credentials()
    _require_meta_keys(creds, ("fb_page_id", "fb_page_access_token"))

    page_id = creds["fb_page_id"]
    page_token = creds["fb_page_access_token"]
    url = f"https://graph.facebook.com/v27.0/{page_id}/video_reels"

    start_res = requests.post(
        url, json={"upload_phase": "start", "access_token": page_token}, timeout=30
    ).json()
    video_id = start_res["video_id"]
    upload_url = start_res["upload_url"]

    size = os.path.getsize(video_path)
    with open(video_path, "rb") as f:
        requests.post(
            upload_url,
            data=f,
            headers={
                "Authorization": f"OAuth {page_token}",
                "offset": "0",
                "file_size": str(size),
            },
            timeout=120,
        ).raise_for_status()

    requests.post(
        url,
        data={
            "upload_phase": "finish",
            "video_id": video_id,
            "video_state": "PUBLISHED",
            "description": description,
            "access_token": page_token,
        },
        timeout=30,
    ).raise_for_status()
    return video_id


# ================= IMAGE APIS =================

def publish_image_to_instagram(public_image_url: str, caption: str) -> str:
    creds = get_meta_credentials()
    _require_meta_keys(creds, ("ig_user_id", "meta_access_token"))

    ig_id = creds["ig_user_id"]
    token = creds["meta_access_token"]
    base = f"https://graph.facebook.com/v26.0/{ig_id}"

    create_res = requests.post(
        f"{base}/media",
        data={
            "image_url": public_image_url,
            "caption": caption,
            "access_token": token,
        },
        timeout=30,
    ).json()
    creation_id = create_res.get("id")
    if not creation_id:
        raise RuntimeError(f"Instagram image container failed: {create_res}")

    pub_res = requests.post(
        f"{base}/media_publish",
        data={"creation_id": creation_id, "access_token": token},
        timeout=30,
    ).json()
    if "id" not in pub_res:
        raise RuntimeError(f"Instagram image publish failed: {pub_res}")
    return pub_res["id"]


def publish_image_to_facebook(image_path: str, caption: str) -> str:
    creds = get_meta_credentials()
    _require_meta_keys(creds, ("fb_page_id", "fb_page_access_token"))

    page_id = creds["fb_page_id"]
    page_token = creds["fb_page_access_token"]
    url = f"https://graph.facebook.com/v26.0/{page_id}/photos"

    with open(image_path, "rb") as img_file:
        res = requests.post(
            url,
            data={
                "caption": caption,
                "published": "true",
                "access_token": page_token,
            },
            files={"source": img_file},
            timeout=60,
        ).json()

    if "id" not in res:
        raise RuntimeError(f"Facebook photo publish failed: {res}")
    return res.get("post_id", res["id"])


def cleanup_files(*paths: str) -> None:
    for p in paths:
        if p and os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass