"""
rhythmiq Instagram Auto-Poster (one-shot mode — designed for GitHub Actions)
- Called once per scheduled run (12:00 PM and 8:00 PM IST via GitHub Actions cron)
- Posts the next queued item from posts/pending/
- Moves it to posts/done/ and logs it to posted_videos.json
- Saves updated session.json so login persists across runs

Media handling:
  - Images (.jpg/.png/.webp) are turned into a music-backed video and posted as a Reel.
  - Videos (.mp4/.mov/.webm/.mkv) are posted as-is (format-normalized only, no music mixed in).

Credentials (in order of priority):
  1. IG_USERNAME / IG_PASSWORD environment variables  <- GitHub Actions Secrets
  2. config.json (for local testing only — never commit this file)

Folder flow:
  posts/pending/  <- commit your images/videos here (optionally in category subfolders)
  posts/done/     <- moved here automatically after posting
  music/          <- .mp3/.wav files used as background music for image posts
"""

import json
import os
import shutil
import sys
import time
from pathlib import Path

from caption_generator import generate_caption

sys.stdout.reconfigure(encoding="utf-8")

CONFIG_FILE = "config.json"
PENDING_DIR = Path("posts/pending")
DONE_DIR    = Path("posts/done")
MUSIC_DIR   = Path("music")
MUSIC_STATE = Path("music_state.json")
TEMP_DIR    = Path("temp")
POSTED_LOG  = Path("posted_videos.json")

VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MUSIC_EXTS = {".mp3", ".wav", ".aac", ".m4a"}
IMAGE_VIDEO_SECONDS = 15  # length of the video generated from a still image


# ── Credentials ───────────────────────────────────────────────────────────────

def get_credentials() -> tuple[str, str]:
    username = os.environ.get("IG_USERNAME")
    password = os.environ.get("IG_PASSWORD")
    if username and password:
        return username, password
    if Path(CONFIG_FILE).exists():
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg["username"], cfg["password"]
    raise RuntimeError(
        "No credentials found. Set IG_USERNAME and IG_PASSWORD env vars, "
        "or provide a local config.json."
    )


# ── Posted-video log ──────────────────────────────────────────────────────────

def load_posted_log() -> set[str]:
    if POSTED_LOG.exists():
        return set(json.loads(POSTED_LOG.read_text(encoding="utf-8")))
    return set()


def mark_as_posted(filename: str):
    log = load_posted_log()
    log.add(filename)
    POSTED_LOG.write_text(json.dumps(sorted(log), indent=2), encoding="utf-8")


def already_posted(filename: str) -> bool:
    return filename in load_posted_log()


# ── FFmpeg ────────────────────────────────────────────────────────────────────

def get_ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"


# ── Login ─────────────────────────────────────────────────────────────────────

def login(username: str, password: str):
    from instagrapi import Client
    cl = Client()
    session_file = Path("session.json")
    if session_file.exists():
        try:
            cl.load_settings(session_file)
            cl.login(username, password)
            cl.dump_settings(session_file)
            print("[*] Logged in via saved session.")
            return cl
        except Exception:
            print("[!] Session expired — logging in fresh...")
            session_file.unlink(missing_ok=True)
    cl.login(username, password)
    cl.dump_settings(session_file)
    print("[*] Logged in and session saved.")
    return cl


# ── Music rotation ────────────────────────────────────────────────────────────

def get_music_files() -> list[Path]:
    if not MUSIC_DIR.exists():
        return []
    return sorted(f for f in MUSIC_DIR.iterdir() if f.suffix.lower() in MUSIC_EXTS)


def next_music_file() -> Path | None:
    files = get_music_files()
    if not files:
        return None
    state = json.loads(MUSIC_STATE.read_text(encoding="utf-8")) if MUSIC_STATE.exists() else {"last_index": -1}
    next_index = (state["last_index"] + 1) % len(files)
    MUSIC_STATE.write_text(json.dumps({"last_index": next_index}, indent=2), encoding="utf-8")
    chosen = files[next_index]
    print(f"[*] Music [{next_index + 1}/{len(files)}]: {chosen.name}")
    return chosen


# ── Media processing ──────────────────────────────────────────────────────────

def _run_ffmpeg(cmd: list[str], out: Path):
    import subprocess
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg failed:\n{result.stderr[-600:]}")
    print(f"[*] Ready: {out.name}")


def prepare_video(src: Path) -> Path:
    """Videos are posted as-is — just format-normalized for Reels, no music mixed in."""
    TEMP_DIR.mkdir(exist_ok=True)
    out = TEMP_DIR / (src.stem + "_ready.mp4")
    if out.exists():
        out.unlink()

    ffmpeg = get_ffmpeg()
    print(f"[*] Converting to H.264 (no music): {src.name}")
    cmd = [
        ffmpeg, "-y",
        "-i", str(src),
        "-vcodec", "libx264",
        "-acodec", "aac",
        "-vf", "scale=1080:-2",
        "-preset", "fast",
        "-crf", "23",
        "-movflags", "+faststart",
        str(out)
    ]
    _run_ffmpeg(cmd, out)
    return out


def prepare_image_video(src: Path) -> Path:
    """Turns a still image into a short music-backed video for posting as a Reel."""
    TEMP_DIR.mkdir(exist_ok=True)
    out = TEMP_DIR / (src.stem + "_ready.mp4")
    if out.exists():
        out.unlink()

    music  = next_music_file()
    ffmpeg = get_ffmpeg()

    if music:
        print(f"[*] Building video from image + music: {src.name}")
        cmd = [
            ffmpeg, "-y",
            "-loop", "1", "-i", str(src),
            "-stream_loop", "-1", "-i", str(music),
            "-map", "0:v:0", "-map", "1:a:0",
            "-vcodec", "libx264",
            "-acodec", "aac",
            "-vf", "scale=1080:-2,format=yuv420p",
            "-preset", "fast",
            "-crf", "23",
            "-t", str(IMAGE_VIDEO_SECONDS),
            "-movflags", "+faststart",
            str(out)
        ]
    else:
        print(f"[*] Building video from image (no music available): {src.name}")
        cmd = [
            ffmpeg, "-y",
            "-loop", "1", "-i", str(src),
            "-vcodec", "libx264",
            "-vf", "scale=1080:-2,format=yuv420p",
            "-preset", "fast",
            "-crf", "23",
            "-t", str(IMAGE_VIDEO_SECONDS),
            "-movflags", "+faststart",
            str(out)
        ]

    _run_ffmpeg(cmd, out)
    return out


# ── Queue ─────────────────────────────────────────────────────────────────────

def pending_media() -> list[Path]:
    """
    Images and videos may sit directly in posts/pending/, or in a category
    subfolder (e.g. posts/pending/voice-ai/clip.mp4) so caption_generator can
    pick the right hashtag set from the folder name.
    """
    if not PENDING_DIR.exists():
        return []
    exts = VIDEO_EXTS | IMAGE_EXTS
    return sorted(
        f for f in PENDING_DIR.rglob("*")
        if f.is_file() and f.suffix.lower() in exts and not already_posted(f.name)
    )


def move_to_done(media_path: Path):
    if media_path.parent != PENDING_DIR:
        dest_dir = DONE_DIR / media_path.parent.name
    else:
        dest_dir = DONE_DIR
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / media_path.name
    if dest.exists():
        dest = dest_dir / f"{media_path.stem}_{int(time.time())}{media_path.suffix}"
    shutil.move(str(media_path), dest)


# ── Post ──────────────────────────────────────────────────────────────────────

def post_media(cl, media_path: Path):
    category = media_path.parent.name if media_path.parent != PENDING_DIR else "pending"
    caption  = generate_caption(media_path.name, category)
    is_image = media_path.suffix.lower() in IMAGE_EXTS
    ready    = prepare_image_video(media_path) if is_image else prepare_video(media_path)
    try:
        print(f"[*] Uploading: {media_path.name}")
        media = cl.clip_upload(ready, caption=caption)
        mark_as_posted(media_path.name)
        print(f"[+] Posted! https://www.instagram.com/p/{media.code}/")
    finally:
        ready.unlink(missing_ok=True)


# ── Entry point ───────────────────────────────────────────────────────────────

def run():
    PENDING_DIR.mkdir(parents=True, exist_ok=True)

    queue = pending_media()
    if not queue:
        print("[~] No media in posts/pending/ — nothing to post this slot.")
        sys.exit(0)

    username, password = get_credentials()
    print("[*] Logging into Instagram...")
    cl = login(username, password)
    print("[*] Ready.\n")

    item = queue[0]
    try:
        post_media(cl, item)
        move_to_done(item)
    except Exception as e:
        print(f"[!] Failed to post: {e}")
        sys.exit(1)


if __name__ == "__main__":
    run()
