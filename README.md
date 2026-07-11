# Fetch — YouTube & Instagram Downloader (Web App)

A small self-hosted web app: paste a YouTube or Instagram link, pick a
quality, download the file. Built with Flask + [yt-dlp](https://github.com/yt-dlp/yt-dlp).

## Why WhatsApp isn't included

YouTube and Instagram both expose public URLs for content, which is what
makes "paste a link → get a file" possible. WhatsApp doesn't work that
way — media lives inside private chats or 24-hour Status updates with no
stable public link, so there's no legitimate equivalent to build here.
(If what you actually need is "save my own WhatsApp Status videos before
they expire," that's a different tool — it reads files already saved
locally on your own phone — happy to build that separately if useful.)

## Setup

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open **http://localhost:5000** in your browser.

## How it works

- `POST /api/info` — takes a URL, uses yt-dlp to read the title,
  thumbnail, duration, and available quality options, without downloading.
- `POST /api/download` — takes a URL + chosen format, downloads it
  server-side with yt-dlp, streams the finished file back to the browser,
  then deletes the temp copy a few seconds later.
- A domain allow-list restricts requests to YouTube and Instagram URLs
  only, so the endpoint can't be used as a general-purpose URL fetcher.

## Requirements

- Python 3.9+
- **ffmpeg** installed and on your PATH, so yt-dlp can merge separate
  video+audio streams into a single file for higher qualities.
  - Mac: `brew install ffmpeg`
  - Ubuntu/Debian: `sudo apt install ffmpeg`
  - Windows: [download a build](https://www.gyan.dev/ffmpeg/builds/) and
    add it to PATH.

## Notes on reliability

- Instagram frequently changes its internal API and may require you to
  keep yt-dlp updated (`pip install -U yt-dlp`) or, for some private/
  login-gated content, supply cookies — this app only supports public
  posts/reels/videos.
- YouTube downloads work for public videos; age-restricted or
  region-locked videos may fail depending on your network.

## Legal note

Only download content you own, have explicit permission to use, or that
carries a license allowing reuse (e.g. Creative Commons). Downloading
copyrighted material without permission can violate a platform's Terms
of Service and copyright law. This tool doesn't grant any rights beyond
what you already have to the content.

## Deploying beyond localhost

This is a dev-server setup (`app.run(...)`). For anything beyond your
own machine, run it behind a production WSGI server (e.g. gunicorn) and
add rate-limiting, since video downloads and encoding are CPU/bandwidth
heavy per request.
