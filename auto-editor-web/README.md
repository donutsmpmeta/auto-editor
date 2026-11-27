# Auto Editor — Web Edition

A web conversion of the original Auto Editor macOS/Tkinter MVP. It keeps the existing evenly-spaced gaming montage workflow and adds a responsive browser interface with upload, job progress, and MP4 download.

## Current features

- Upload MP4, MOV, MKV, AVI, WEBM, or M4V footage.
- Fast / Balanced / Chill montage pacing.
- Target montage length from 15 to 600 seconds.
- Keep original, YouTube 16:9, or Shorts 9:16 output.
- Optional opening title overlay and 8% speed boost.
- Background FFmpeg processing and download link.

## Important behavior and limitations

This is not semantic AI editing. It samples evenly distributed portions of the source footage. It does not detect kills, wins, clutch moments, speech, or subtitles.

The current port retains the original app's approach of removing audio from the individual montage segments and then mapping the source video's audio underneath the montage. Audio therefore remains continuous rather than being cut to match each selected video segment. The opening title is an overlay on the first two seconds, not a separate title-card clip.

### Free-hosting limitations

The included Render configuration targets the free web-service tier. Free instances have limited memory and temporary disk. The app is deliberately limited to one concurrent render and 250 MB uploads by default. Large or high-resolution videos can still exceed the free server's resources or processing time. Temporary uploads, jobs, and exports are lost if the service restarts or its temporary filesystem is cleared. Free services can sleep when idle.

This is a prototype deployment, not yet a hardened public production service. Before sharing widely, add user authentication, per-user quotas, abuse protection, persistent object storage, and a durable background worker. Do not upload private or sensitive footage to an untrusted deployment.

## Run locally with Docker

Install Docker Desktop, then from this folder:

```bash
docker build -t auto-editor .
docker run --rm -p 10000:10000 auto-editor
```

Open http://localhost:10000.

## Deploy free on Render

1. Create a GitHub account if you do not already have one.
2. Create a new **private** GitHub repository named `auto-editor-web`.
3. Upload the contents of this folder to the repository (the files inside this folder, not the containing folder).
4. In Render, choose **New + → Blueprint** and connect the GitHub repository.
5. Review the `auto-editor` service and deploy using the free instance type if Render offers it for your account/region.
6. After deployment, open the `onrender.com` URL shown in your Render dashboard.

Render's free plan and resource policies can change. Confirm the plan and any current limits in Render before deploying. Do not add a paid instance or paid add-on.

## Configuration

- `MAX_UPLOAD_MB`: maximum accepted upload size (default 250).
- `AUTO_EDITOR_DATA`: temporary data root (default `/tmp/auto-editor-data`).

## YouTube uploads

The original desktop app's Google OAuth Desktop flow is not carried over. A web deployment needs a separate OAuth web-client setup, secure token storage, consent/redirect handling, and YouTube API configuration. This first web version intentionally provides a downloadable MP4 instead of asking visitors to connect a YouTube account.

## API

- `GET /api/health`
- `POST /api/jobs` — multipart upload and editing options
- `GET /api/jobs/{job_id}` — job status
- `GET /api/jobs/{job_id}/download` — finished MP4
