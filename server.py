#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse


ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
DOWNLOAD_DIR = ROOT / "downloads"
HOST = "127.0.0.1"
PORT = 8765

jobs: dict[str, "DownloadJob"] = {}
jobs_lock = threading.Lock()


class DownloadJob:
    def __init__(self, urls: list[str], output_format: str, include_playlists: bool):
        self.id = uuid.uuid4().hex[:12]
        self.urls = urls
        self.output_format = output_format
        self.include_playlists = include_playlists
        self.status = "queued"
        self.started_at = time.time()
        self.finished_at: float | None = None
        self.current_url: str | None = None
        self.files: list[str] = []
        self.errors: list[str] = []
        self.completed = 0
        self._events: queue.Queue[str] = queue.Queue()
        self.events: list[str] = []

    def log(self, message: str) -> None:
        stamped = f"{time.strftime('%H:%M:%S')}  {message}"
        self.events.append(stamped)
        self.events = self.events[-300:]
        self._events.put(stamped)

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "format": self.output_format,
            "includePlaylists": self.include_playlists,
            "currentUrl": self.current_url,
            "total": len(self.urls),
            "completed": self.completed,
            "files": self.files,
            "errors": self.errors,
            "events": self.events,
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
        }


def is_youtube_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    host = parsed.netloc.lower()
    return host == "youtu.be" or host.endswith(".youtube.com") or host == "youtube.com"


def clean_urls(raw_urls: Any) -> list[str]:
    if isinstance(raw_urls, str):
        candidates = raw_urls.replace(",", "\n").splitlines()
    elif isinstance(raw_urls, list):
        candidates = [str(item) for item in raw_urls]
    else:
        candidates = []

    urls: list[str] = []
    for candidate in candidates:
        url = candidate.strip()
        if not url:
            continue
        if not is_youtube_url(url):
            raise ValueError(f"Only YouTube links are supported: {url}")
        urls.append(url)

    if not urls:
        raise ValueError("Add at least one YouTube link.")
    if len(urls) > 50:
        raise ValueError("Please download 50 links or fewer in one batch.")
    return urls


def build_command(job: DownloadJob, url: str) -> list[str]:
    output_template = "%(title).180B [%(id)s].%(ext)s"
    command = [
        "yt-dlp",
        "--newline",
        "--restrict-filenames",
        "--paths",
        str(DOWNLOAD_DIR),
        "-o",
        output_template,
        "--retries",
        "10",
        "--fragment-retries",
        "10",
        "--extractor-retries",
        "3",
        "--force-ipv4",
        "--no-warnings",
        "--match-filter",
        "is_live != True",
    ]

    if not job.include_playlists:
        command.append("--no-playlist")

    if job.output_format == "mp3":
        command.extend(["-x", "--audio-format", "mp3", "--audio-quality", "0"])
    else:
        command.extend(
            [
                "-f",
                "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "--merge-output-format",
                "mp4",
            ]
        )

    command.append(url)
    return command


def run_job(job: DownloadJob) -> None:
    DOWNLOAD_DIR.mkdir(exist_ok=True)
    job.status = "running"
    job.log(f"Started {job.output_format.upper()} batch with {len(job.urls)} link(s).")

    before = finished_file_names()

    for index, url in enumerate(job.urls, start=1):
        job.current_url = url
        job.log(f"[{index}/{len(job.urls)}] {url}")
        command = build_command(job, url)

        try:
            process = subprocess.Popen(
                command,
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except FileNotFoundError:
            job.status = "failed"
            job.errors.append("yt-dlp is not installed or not on PATH.")
            job.log("Could not find yt-dlp.")
            break

        assert process.stdout is not None
        for line in process.stdout:
            line = line.strip()
            if line:
                job.log(line)

        exit_code = process.wait()
        if exit_code != 0:
            message = f"yt-dlp exited with code {exit_code} for {url}"
            job.errors.append(message)
            job.log(message)
        else:
            job.completed += 1

    after = finished_file_names()
    job.files = sorted(after - before)
    job.current_url = None
    job.finished_at = time.time()
    job.status = "failed" if job.errors and not job.completed else "finished"
    summary = f"Done. Downloaded {job.completed}/{len(job.urls)} link(s). Created {len(job.files)} new file(s)."
    if job.errors:
        summary += " Some links failed."
    job.log(summary)


def finished_file_names() -> set[str]:
    if not DOWNLOAD_DIR.exists():
        return set()
    return {
        path.name
        for path in DOWNLOAD_DIR.iterdir()
        if path.is_file() and not is_temporary_download(path)
    }


def is_temporary_download(path: Path) -> bool:
    temporary_suffixes = (".part", ".ytdl", ".temp", ".tmp")
    return path.name.endswith(temporary_suffixes) or ".part-" in path.name


def content_type_for(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".html":
        return "text/html; charset=utf-8"
    if suffix == ".css":
        return "text/css; charset=utf-8"
    if suffix == ".js":
        return "application/javascript; charset=utf-8"
    if suffix == ".mp3":
        return "audio/mpeg"
    if suffix == ".mp4":
        return "video/mp4"
    return "application/octet-stream"


def safe_ascii_filename(filename: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", filename).strip(" .")
    return cleaned or "download"


class Handler(BaseHTTPRequestHandler):
    server_version = "PersonalYouTubeDownloader/1.0"

    def do_HEAD(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type_for(STATIC_DIR / "index.html"))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path == "/":
            self.serve_file(STATIC_DIR / "index.html")
            return
        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Cache-Control", "max-age=86400")
            self.end_headers()
            return
        if path == "/api/status":
            self.send_json(
                {
                    "python": True,
                    "ytDlp": shutil.which("yt-dlp") is not None,
                    "ffmpeg": shutil.which("ffmpeg") is not None,
                    "downloadDir": str(DOWNLOAD_DIR),
                }
            )
            return
        if path.startswith("/api/jobs/"):
            job_id = path.rsplit("/", 1)[-1]
            with jobs_lock:
                job = jobs.get(job_id)
            if not job:
                self.send_json({"error": "Job not found."}, HTTPStatus.NOT_FOUND)
                return
            self.send_json(job.snapshot())
            return
        if path == "/api/files":
            self.send_json({"files": sorted(finished_file_names())})
            return
        if path == "/download":
            filename = parse_qs(parsed.query).get("file", [""])[0]
            target = (DOWNLOAD_DIR / filename).resolve()
            if DOWNLOAD_DIR.resolve() not in target.parents or not target.is_file():
                self.send_json({"error": "File not found."}, HTTPStatus.NOT_FOUND)
                return
            self.serve_file(target, attachment_name=target.name)
            return
        if path.startswith("/static/"):
            target = (STATIC_DIR / path.replace("/static/", "", 1)).resolve()
            if STATIC_DIR.resolve() not in target.parents or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.serve_file(target)
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        if self.path != "/api/download":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
            urls = clean_urls(payload.get("urls"))
            output_format = str(payload.get("format", "mp4")).lower()
            if output_format not in {"mp3", "mp4"}:
                raise ValueError("Choose MP3 or MP4.")
            include_playlists = bool(payload.get("includePlaylists", False))
        except (json.JSONDecodeError, ValueError) as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        job = DownloadJob(urls, output_format, include_playlists)
        with jobs_lock:
            jobs[job.id] = job
        threading.Thread(target=run_job, args=(job,), daemon=True).start()
        self.send_json(job.snapshot(), HTTPStatus.CREATED)

    def serve_file(
        self,
        path: Path,
        attachment_name: str | None = None,
    ) -> None:
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type_for(path))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if attachment_name:
            ascii_name = safe_ascii_filename(attachment_name)
            encoded_name = quote(attachment_name)
            self.send_header(
                "Content-Disposition",
                f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{encoded_name}",
            )
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: Any) -> None:
        print(f"{self.address_string()} - {format % args}")


def main() -> None:
    DOWNLOAD_DIR.mkdir(exist_ok=True)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{HOST}:{PORT}"
    print(f"Personal YouTube Downloader running at {url}")
    print(f"Downloads folder: {DOWNLOAD_DIR}")
    if os.environ.get("OPEN_BROWSER", "1") == "1":
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
