"""
Media Downloader — Flask backend
Fetches video/media info and downloads content from YouTube and Instagram
links using yt-dlp.

IMPORTANT / LEGAL NOTE:
Only download content you own, have permission to use, or that is
explicitly licensed for reuse (e.g. Creative Commons). Downloading
copyrighted content without permission may violate the platform's
Terms of Service and copyright law in your country. This tool is
provided for personal, legal use cases such as saving your own
uploads or content you have rights to.
"""

import os
import re
import uuid
import shutil
import threading
import time

from flask import Flask, request, jsonify, send_file, after_this_request, render_template
import yt_dlp

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Vercel's serverless filesystem is read-only except /tmp, so downloads
# must be written there in production. Locally this still works fine.
DOWNLOAD_DIR = os.path.join("/tmp", "downloads") if os.environ.get("VERCEL") else os.path.join(BASE_DIR, "downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Simple allow-list so this tool can't be used as a generic URL fetcher
ALLOWED_DOMAINS = (
    "youtube.com", "youtu.be", "www.youtube.com", "m.youtube.com",
    "instagram.com", "www.instagram.com",
)


def is_allowed_url(url: str) -> bool:
    match = re.match(r"^https?://([^/]+)/?", url.strip(), re.IGNORECASE)
    if not match:
        return False
    host = match.group(1).lower()
    return any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS)


def cleanup_old_files(max_age_seconds=1800):
    """Background sweep so the downloads folder doesn't grow forever."""
    now = time.time()
    for name in os.listdir(DOWNLOAD_DIR):
        path = os.path.join(DOWNLOAD_DIR, name)
        try:
            if os.path.isfile(path) and now - os.path.getmtime(path) > max_age_seconds:
                os.remove(path)
        except OSError:
            pass


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/info", methods=["POST"])
def get_info():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()

    if not url:
        return jsonify({"error": "Please paste a link first."}), 400
    if not is_allowed_url(url):
        return jsonify({"error": "Only YouTube and Instagram links are supported."}), 400

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as e:
        return jsonify({"error": f"Couldn't read that link: {clean_error(str(e))}"}), 422
    except Exception as e:
        return jsonify({"error": f"Unexpected error: {clean_error(str(e))}"}), 500

    # Build a simple list of downloadable quality options.
    #
    # NOTE: This deployment runs on Vercel, which has no ffmpeg available.
    # yt-dlp normally gets top resolutions by downloading separate video-only
    # and audio-only streams and merging them with ffmpeg. Without ffmpeg,
    # that merge fails, so we intentionally only offer formats that already
    # have video+audio combined into a single stream (has_video and
    # has_audio both true). This caps the max available quality (YouTube in
    # particular often only offers its highest resolutions as split
    # streams), but every option shown is guaranteed to download cleanly.
    formats = []
    seen_labels = set()
    for f in info.get("formats", []) or []:
        has_audio = f.get("acodec") != "none"
        has_video = f.get("vcodec") != "none"
        if not (has_audio and has_video):
            continue
        height = f.get("height")
        ext = f.get("ext")
        label = f"{height}p" if height else (f.get("format_note") or f.get("format_id"))
        key = (label, ext)
        if key in seen_labels:
            continue
        seen_labels.add(key)
        formats.append({
            "format_id": f.get("format_id"),
            "label": f"{label} · .{ext}",
            "ext": ext,
        })

    # Fallback: a "best" option that still resolves to a single pre-muxed
    # stream (see the "best" handling in /api/download below).
    formats.append({"format_id": "best", "label": "Best available (no merge needed) · .mp4", "ext": "mp4"})

    return jsonify({
        "title": info.get("title") or "Untitled",
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "uploader": info.get("uploader"),
        "formats": list(reversed(formats)),
    })


@app.route("/api/download", methods=["POST"])
def download():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    format_id = (data.get("format_id") or "best").strip()

    if not url:
        return jsonify({"error": "Please paste a link first."}), 400
    if not is_allowed_url(url):
        return jsonify({"error": "Only YouTube and Instagram links are supported."}), 400

    job_id = uuid.uuid4().hex
    out_template = os.path.join(DOWNLOAD_DIR, f"{job_id}.%(ext)s")

    # No ffmpeg on Vercel, so we never request a merge. "best" here means
    # "best single pre-muxed stream" (yt-dlp's own definition of `best`
    # when ffmpeg isn't available for merging), not "best split streams."
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "outtmpl": out_template,
        "format": format_id if format_id != "best" else "best",
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filepath = ydl.prepare_filename(info)
            # merge_output_format may change the extension after postprocessing
            root, _ = os.path.splitext(filepath)
            for ext in (".mp4", ".mkv", ".webm", ".m4a", ".mp3"):
                candidate = root + ext
                if os.path.exists(candidate):
                    filepath = candidate
                    break
    except yt_dlp.utils.DownloadError as e:
        return jsonify({"error": f"Download failed: {clean_error(str(e))}"}), 422
    except Exception as e:
        return jsonify({"error": f"Unexpected error: {clean_error(str(e))}"}), 500

    if not os.path.exists(filepath):
        return jsonify({"error": "Download finished but the file could not be found."}), 500

    safe_title = re.sub(r"[^\w\-. ]", "_", info.get("title") or "download")
    ext = os.path.splitext(filepath)[1]
    download_name = f"{safe_title}{ext}"

    @after_this_request
    def cleanup(response):
        def _delayed_remove(path):
            time.sleep(5)
            try:
                os.remove(path)
            except OSError:
                pass
        threading.Thread(target=_delayed_remove, args=(filepath,), daemon=True).start()
        return response

    threading.Thread(target=cleanup_old_files, daemon=True).start()

    return send_file(filepath, as_attachment=True, download_name=download_name)


def clean_error(msg: str) -> str:
    """Strip yt-dlp's verbose prefixes so errors read cleanly in the UI."""
    msg = msg.replace("ERROR: ", "").strip()
    return msg[:300]


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)