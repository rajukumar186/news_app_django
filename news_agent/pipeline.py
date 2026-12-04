import json
import subprocess
import time
from pathlib import Path
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFont
import yt_dlp


def download_video(source_url: str, output_dir: Path, prefix: str) -> Path:
    """Downloads the best MP4 video from source_url using yt-dlp."""
    output_dir.mkdir(parents=True, exist_ok=True)
    out_template = str(output_dir / f"{prefix}.%(ext)s")

    ydl_opts = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": out_template,
        "noplaylist": True,
        "merge_output_format": "mp4",
        "quiet": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([source_url])

    mp4_path = output_dir / f"{prefix}.mp4"
    if not mp4_path.exists():
        matches = list(output_dir.glob(f"{prefix}.*"))
        if not matches:
            raise FileNotFoundError("yt-dlp did not produce a downloaded video file.")
        return matches[0]
    return mp4_path


def extract_frame(video_path: Path, frame_out: Path, timestamp_sec: int = 2) -> Path:
    """Extracts a single frame using ffmpeg."""
    frame_out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(timestamp_sec),
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(frame_out),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return frame_out


def generate_polished_copy(
    video_path: Path,
    raw_notes: str,
    brand_name: str,
    site_domain: str,
    contact_email: str,
) -> tuple[str, str]:
    """Uses Gemini Flash via Files API to watch the video and return (headline, caption)."""
    client = genai.Client()

    uploaded_file = client.files.upload(file=str(video_path)) #
    try:
        while uploaded_file.state.name == "PROCESSING":
            time.sleep(2)
            uploaded_file = client.files.get(name=uploaded_file.name) #

        if uploaded_file.state.name != "ACTIVE":
            raise RuntimeError(f"Gemini file processing failed: {uploaded_file.state.name}")

        prompt = f"""
You are a news editor for {brand_name} ({site_domain}).
Watch this video and review any optional context below.
Optional context: {raw_notes or "None"}

Return ONLY valid JSON with two keys:
1. "headline": A punchy 3 to 6 word thumbnail headline in plain, direct English (no clickbait fluff or emojis).
2. "caption": A concise, direct, factual news caption (2 to 4 short sentences) followed by 2-3 relevant hashtags, and ending with these two exact lines:
Disclaimer: For informational reporting purposes; verify details independently.
Contact ({site_domain}): {contact_email}
"""

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[uploaded_file, prompt], #
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            ),
        )
    finally:
        try:
            client.files.delete(name=uploaded_file.name) #
        except Exception:
            pass

    parsed = json.loads(response.text)
    headline = parsed.get("headline", "Breaking Update").strip()
    caption = parsed.get("caption", "").strip()
    return headline, caption


def build_thumbnail(frame_path: Path, output_path: Path, headline: str, badge_text: str) -> Path:
    """Overlays a dark lower bar, headline, and brand badge onto the extracted frame."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(frame_path).convert("RGBA") as base:
        width, height = base.size
        overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        banner_h = max(int(height * 0.24), 90)
        draw.rectangle([(0, height - banner_h), (width, height)], fill=(15, 23, 42, 225))
        draw.rectangle([(16, 16), (16 + max(len(badge_text) * 10, 140), 52)], fill=(220, 38, 38, 235))

        font = ImageFont.load_default()
        draw.text((24, 26), badge_text[:32], fill=(255, 255, 255, 255), font=font)
        draw.text((24, height - banner_h + 24), headline[:70], fill=(255, 255, 255, 255), font=font)

        combined = Image.alpha_composite(base, overlay).convert("RGB")
        combined.save(output_path, format="JPEG", quality=92)

    return output_path