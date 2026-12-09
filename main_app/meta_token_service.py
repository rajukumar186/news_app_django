from datetime import timedelta
import requests
from django.conf import settings
from django.utils import timezone
from .models import MetaTokenConfig

GRAPH_VERSION = "v26.0"


def get_active_meta_config() -> MetaTokenConfig | None:
    return MetaTokenConfig.objects.order_by("-id").first()


def get_or_create_meta_config(
    config_id: int | None = None,
    label: str = "Primary Meta Config",
    app_id: str = "",
    app_secret: str = "",
    meta_access_token: str = "",
    fb_page_id: str = "",
    fb_page_access_token: str = "",
    ig_user_id: str = "",
    user=None,
) -> tuple[MetaTokenConfig, bool]:
    existing = None
    if config_id:
        existing = MetaTokenConfig.objects.filter(pk=config_id).first()
    if not existing and label:
        existing = MetaTokenConfig.objects.filter(label=label.strip()).order_by("-id").first()
    if not existing:
        existing = get_active_meta_config()

    if existing:
        if label:
            existing.label = label.strip()
        if app_id:
            existing.app_id = app_id.strip()
        if app_secret:
            existing.app_secret = app_secret.strip()
        if meta_access_token:
            existing.meta_access_token = meta_access_token.strip()
        if fb_page_id:
            existing.fb_page_id = fb_page_id.strip()
        if fb_page_access_token:
            existing.fb_page_access_token = fb_page_access_token.strip()
        if ig_user_id:
            existing.ig_user_id = ig_user_id.strip()
        if user and getattr(user, "is_authenticated", False):
            existing.updated_by = user
        existing.save()
        return existing, False

    new_config = MetaTokenConfig.objects.create(
        label=(label or "Primary Meta Config").strip(),
        app_id=app_id.strip(),
        app_secret=app_secret.strip(),
        meta_access_token=meta_access_token.strip(),
        fb_page_id=fb_page_id.strip(),
        fb_page_access_token=fb_page_access_token.strip(),
        ig_user_id=ig_user_id.strip(),
        updated_by=user if user and getattr(user, "is_authenticated", False) else None,
    )
    return new_config, True


def refresh_meta_token_in_db(
    config: MetaTokenConfig | None = None,
    user=None,
    seed_token: str | None = None,
    app_id: str = "",
    app_secret: str = "",
    label: str = "Primary Meta Config",
    fb_page_id: str = "",
    ig_user_id: str = "",
) -> tuple[MetaTokenConfig, bool]:
    env_app_id = getattr(settings, "META_APP_ID", "").strip()
    env_app_secret = getattr(settings, "META_APP_SECRET", "").strip()
    config, created = get_or_create_meta_config(
        config_id=config.pk if config else None,
        label=label or (config.label if config else "Primary Meta Config"),
        app_id="" if env_app_id else app_id or (config.app_id if config else ""),
        app_secret="" if env_app_secret else app_secret or (config.app_secret if config else ""),
        meta_access_token=seed_token or (config.meta_access_token if config else ""),
        fb_page_id=fb_page_id or (config.fb_page_id if config else ""),
        ig_user_id=ig_user_id or (config.ig_user_id if config else ""),
        user=user,
    )

    source_token = (
        seed_token
        or config.meta_access_token
        or getattr(settings, "META_ACCESS_TOKEN", "")
    ).strip()
    if not source_token:
        raise ValueError("No Meta access token available to refresh.")
    client_id = env_app_id or config.app_id.strip()
    client_secret = env_app_secret or config.app_secret.strip()
    if not client_id or not client_secret:
        raise ValueError("App ID and App Secret must be configured before refreshing.")

    token_res = requests.get(
        f"https://graph.facebook.com/{GRAPH_VERSION}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": client_id,
            "client_secret": client_secret,
            "fb_exchange_token": source_token,
        },
        timeout=30,
    )
    token_data = token_res.json()
    if not token_res.ok or "access_token" not in token_data:
        raise RuntimeError(f"Meta token refresh failed: {token_data}")

    new_user_token = token_data["access_token"]
    expires_in = int(token_data.get("expires_in", 60 * 24 * 3600))
    now = timezone.now()

    config.meta_access_token = new_user_token
    config.expires_at = now + timedelta(seconds=expires_in)
    config.last_refreshed_at = now
    if user and getattr(user, "is_authenticated", False):
        config.updated_by = user

    accounts_res = requests.get(
        f"https://graph.facebook.com/{GRAPH_VERSION}/me/accounts",
        params={
            "fields": "id,name,access_token,instagram_business_account",
            "access_token": new_user_token,
        },
        timeout=30,
    )
    accounts_data = accounts_res.json()
    for page in accounts_data.get("data", []):
        if not config.fb_page_id or str(page.get("id")) == str(config.fb_page_id):
            config.fb_page_id = page.get("id", config.fb_page_id)
            if page.get("access_token"):
                config.fb_page_access_token = page["access_token"]
            ig = page.get("instagram_business_account") or {}
            if ig.get("id"):
                config.ig_user_id = ig["id"]
            break

    config.save()
    return config, created