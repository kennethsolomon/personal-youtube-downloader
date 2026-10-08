# Personal YouTube Downloader

Personal YouTube Downloader is a small local web app for downloading YouTube videos you created, own, or have permission to save. It supports multiple links at once and lets you choose either MP4 video or MP3 audio output.

The app runs on your own computer at `http://127.0.0.1:8765`. It does not require an account, database, cloud server, or browser extension.

## Features

- Paste one or many YouTube links.
- Choose MP4 video or MP3 audio.
- Optionally include playlist downloads.
- See live download logs while each batch runs.
- View completed downloads from the app.
- Saves output files locally in the `downloads/` folder.
- Skips unfinished temporary files so broken `.part` downloads are not shown as completed files.
- Skips currently-live YouTube streams because they may never finish like normal videos.

## Important Usage Note

Only use this app for content you created, own, or have permission to download. Some websites and creators restrict downloading, even for personal use. This app is intended as a local personal utility, not a tool for bypassing rights, access controls, subscriptions, or DRM.

## Project Structure

```text
personal-youtube-downloader/
├── README.md
├── server.py
├── static/
│   ├── app.js
│   ├── index.html
│   └── styles.css
└── downloads/
```

The `downloads/` folder is created automatically when the app starts. It is ignored by Git so your downloaded files are not committed to the repository.

## Requirements

You need these installed on your computer:

- Python 3
- `yt-dlp`
- `ffmpeg`

### Check Python

```bash
python3 --version
```

If Python is missing, install it from [python.org](https://www.python.org/downloads/) or with Homebrew on macOS:

```bash
brew install python
```

### Check yt-dlp

```bash
yt-dlp --version
```

If `yt-dlp` is missing, install it with Python:

```bash
python3 -m pip install --upgrade yt-dlp
```

YouTube changes often, so keep `yt-dlp` updated if downloads begin failing:

```bash
python3 -m pip install --upgrade yt-dlp
```

### Check ffmpeg

```bash
ffmpeg -version
```

If `ffmpeg` is missing on macOS, install it with Homebrew:

```bash
brew install ffmpeg
```

`ffmpeg` is required for MP3 conversion and for merging some MP4 video/audio streams.

## Setup

Clone the repository:

```bash
git clone <your-repository-url>
cd personal-youtube-downloader
```

If you already have the project folder locally, just open a terminal in that folder.

Install or update `yt-dlp`:

```bash
python3 -m pip install --upgrade yt-dlp
```

Make sure `ffmpeg` is available:

```bash
ffmpeg -version
```

## Run The App

Start the local server:

```bash
python3 server.py
```

You should see output like this:

```text
Personal YouTube Downloader running at http://127.0.0.1:8765
Downloads folder: /path/to/personal-youtube-downloader/downloads
```

Open the app in your browser:

```text
http://127.0.0.1:8765
```

## How To Download

1. Paste one YouTube link per line.
2. Choose `MP4` for video or `MP3` for audio.
3. Leave `Include playlists` turned off if you only want the single pasted video.
4. Turn `Include playlists` on only when you intentionally paste a playlist URL.
5. Click `Start Download`.
6. Watch the live log panel for progress.
7. Completed files appear in the downloads list.

Downloaded files are saved to:

```text
downloads/
```

## MP3 vs MP4

Use `MP3` when you only want audio. The app downloads the best available audio stream and converts it to MP3 with `ffmpeg`.

Use `MP4` when you want video. The app asks `yt-dlp` for MP4-compatible video and audio streams, then merges them into a final `.mp4` when needed.

## Playlists

By default, the app uses single-video mode so a playlist link does not accidentally download a long playlist.

To download a playlist, enable `Include playlists` before starting the batch.

## Live Streams

The app skips currently-live YouTube streams. Live streams can behave like endless downloads and may leave incomplete `.part` files. Finished livestream replays may work once YouTube publishes them as normal videos.

## Troubleshooting

### The app says yt-dlp is missing

Install or update `yt-dlp`:

```bash
python3 -m pip install --upgrade yt-dlp
```

Then stop and restart the app.

### The app says ffmpeg is missing

Install `ffmpeg`:

```bash
brew install ffmpeg
```

Then stop and restart the app.

### Downloads fail with 403 Forbidden

Update `yt-dlp`:

```bash
python3 -m pip install --upgrade yt-dlp
```

YouTube changes its download behavior often, and an outdated `yt-dlp` is the most common cause.

### The browser still shows an older version of the app

Refresh the page. The server sends `Cache-Control: no-store`, so a normal refresh should load the latest files.

### A video fails but other videos work

Some videos may be unavailable, private, region-restricted, age-restricted, live-only, or otherwise blocked by YouTube. Try a different video you have permission to download.

### Port 8765 is already in use

Stop the other process using port `8765`, or edit `PORT = 8765` in `server.py` and restart the app.

## Stop The App

In the terminal where the app is running, press:

```text
Ctrl+C
```

## Development Notes

This project intentionally uses only Python's standard library for the web server. The external command-line tools are:

- `yt-dlp` for retrieving media from YouTube.
- `ffmpeg` for conversion and stream merging.

No downloaded media files are committed to Git.
