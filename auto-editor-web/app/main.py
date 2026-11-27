from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = Path(os.getenv("AUTO_EDITOR_DATA", "/tmp/auto-editor-data"))
UPLOAD_DIR = DATA_DIR / "uploads"
EXPORT_DIR = DATA_DIR / "exports"
WORK_DIR = DATA_DIR / "work"
for folder in (UPLOAD_DIR, EXPORT_DIR, WORK_DIR):
    folder.mkdir(parents=True, exist_ok=True)

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "250"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()
EDIT_LOCK = threading.Lock()

app = FastAPI(title="Auto Editor", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def ffmpeg_binary() -> str:
    binary = shutil.which("ffmpeg")
    if not binary:
        raise RuntimeError("FFmpeg is not installed on the server.")
    return binary


def update_job(job_id: str, **values: Any) -> None:
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(values)


def run_command(command: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, check=True)


def probe_video(path: Path) -> tuple[float, int, int]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("FFprobe is not installed on the server.")
    result = run_command([
        ffprobe, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "format=duration:stream=width,height",
        "-of", "default=noprint_wrappers=1", str(path)
    ])
    values: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    duration = float(values.get("duration", "0"))
    width, height = int(values.get("width", "0")), int(values.get("height", "0"))
    if duration <= 0 or width <= 0 or height <= 0:
        raise RuntimeError("Could not read this video's duration or dimensions.")
    return duration, width, height


def escape_drawtext(text: str) -> str:
    # Escape text for FFmpeg's drawtext filter expression.
    return (text.replace("\\", r"\\").replace(":", r"\:")
            .replace("'", r"\'").replace("%", r"\%").replace(",", r"\,"))


def create_edit(job_id: str, source: Path, options: dict[str, Any]) -> None:
    output = EXPORT_DIR / f"{job_id}.mp4"
    work = WORK_DIR / job_id
    work.mkdir(parents=True, exist_ok=True)
    lock_acquired = False
    try:
        lock_acquired = EDIT_LOCK.acquire(blocking=False)
        if not lock_acquired:
            raise RuntimeError("The free server is processing another edit. Please try again in a few minutes.")
        ffmpeg = ffmpeg_binary()
        total, _, _ = probe_video(source)
        target = min(float(options["duration"]), total)
        segment_length = {"Fast": 5.0, "Balanced": 8.0, "Chill": 12.0}[options["pace"]]
        count = max(1, int(target / segment_length))
        span = total / count
        parts: list[Path] = []

        for index in range(count):
            start = max(0.0, (index * span) + (span - segment_length) / 2)
            length = min(segment_length, total - start)
            if length <= 0:
                continue
            part = work / f"part_{index:04d}.mp4"
            filters: list[str] = []
            if options["speed"]:
                filters.append("setpts=0.92*PTS")
            if options["ratio"] == "YouTube 16:9":
                filters.append("scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2")
            elif options["ratio"] == "Shorts 9:16":
                filters.append("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920")
            run_command([
                ffmpeg, "-y", "-ss", str(start), "-i", str(source), "-t", str(length),
                "-an", "-vf", ",".join(filters) if filters else "null",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
                "-pix_fmt", "yuv420p", str(part)
            ])
            parts.append(part)
            update_job(job_id, progress=min(85, int((index + 1) / count * 85)),
                       message=f"Building montage · segment {index + 1} of {count}")

        if not parts:
            raise RuntimeError("No usable video segments were produced.")

        concat_file = work / "concat.txt"
        concat_file.write_text("".join(f"file '{part.as_posix()}'\n" for part in parts))
        joined = work / "joined.mp4"
        run_command([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
                     "-c", "copy", str(joined)])

        command = [ffmpeg, "-y", "-i", str(joined), "-i", str(source),
                   "-map", "0:v:0", "-map", "1:a?", "-c:a", "aac",
                   "-b:a", "128k", "-shortest"]
        if options["intro"]:
            title_file = work / "title.txt"
            title_file.write_text(options["title"], encoding="utf-8")
            # Use a text file so punctuation in titles does not break the filter.
            command += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
                        "-vf", f"drawtext=textfile='{title_file.as_posix()}':fontcolor=white:fontsize=48:box=1:boxcolor=black@0.55:boxborderw=18:x=(w-text_w)/2:y=h*0.12:enable='lt(t,2)'"]
        else:
            command += ["-c:v", "copy"]
        command += ["-movflags", "+faststart", str(output)]
        run_command(command)
        update_job(job_id, status="complete", progress=100,
                   message="Your edit is ready to download.", output_name=output.name,
                   completed_at=time.time())
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "FFmpeg failed.")[-1800:]
        update_job(job_id, status="error", message=f"Video processing failed: {detail}")
    except Exception as exc:
        update_job(job_id, status="error", message=str(exc))
    finally:
        if lock_acquired:
            EDIT_LOCK.release()
        try:
            shutil.rmtree(work, ignore_errors=True)
            source.unlink(missing_ok=True)
        except Exception:
            pass


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "engine": "ffmpeg" if shutil.which("ffmpeg") else "missing"}


@app.post("/api/jobs")
async def create_job(
    video: UploadFile = File(...),
    duration: int = Form(60),
    pace: str = Form("Fast"),
    ratio: str = Form("Keep original"),
    intro: bool = Form(True),
    speed: bool = Form(False),
    title: str = Form("My Gaming Highlights"),
) -> dict[str, str]:
    filename = Path(video.filename or "upload.mp4").name
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "Please upload an MP4, MOV, MKV, AVI, WEBM, or M4V video.")
    if not 15 <= duration <= 600:
        raise HTTPException(400, "Target length must be between 15 and 600 seconds.")
    if pace not in {"Fast", "Balanced", "Chill"}:
        raise HTTPException(400, "Invalid pacing option.")
    if ratio not in {"Keep original", "YouTube 16:9", "Shorts 9:16"}:
        raise HTTPException(400, "Invalid video format.")
    if len(title) > 100:
        raise HTTPException(400, "Title must be 100 characters or fewer.")

    job_id = uuid.uuid4().hex
    source = UPLOAD_DIR / f"{job_id}{suffix}"
    size = 0
    try:
        with source.open("wb") as target_file:
            while chunk := await video.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, f"Maximum upload size is {MAX_UPLOAD_MB} MB on this free server.")
                target_file.write(chunk)
    except Exception:
        source.unlink(missing_ok=True)
        raise
    finally:
        await video.close()

    if size == 0:
        source.unlink(missing_ok=True)
        raise HTTPException(400, "The uploaded file was empty.")

    with JOBS_LOCK:
        JOBS[job_id] = {"id": job_id, "status": "queued", "progress": 0,
                        "message": "Upload received. Preparing your edit.",
                        "created_at": time.time()}
    options = {"duration": duration, "pace": pace, "ratio": ratio,
               "intro": intro, "speed": speed, "title": title}
    threading.Thread(target=create_edit, args=(job_id, source, options), daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(404, "This editing job was not found. It may have expired after a server restart.")
        return {key: value for key, value in job.items() if key != "output_name"}


@app.get("/api/jobs/{job_id}/download")
def download_edit(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job or job.get("status") != "complete":
        raise HTTPException(404, "The finished video is not available.")
    path = EXPORT_DIR / job.get("output_name", "")
    if not path.is_file():
        raise HTTPException(404, "The export has expired because the free server restarted or cleared temporary storage.")
    return FileResponse(path, media_type="video/mp4", filename="auto-editor-export.mp4")
