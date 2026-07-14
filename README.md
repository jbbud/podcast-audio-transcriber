# Podcast Audio Transcriber

A local-first app for turning authorized podcast audio into reviewed transcription
data. The current workflow covers:

1. RSS ingestion
2. Audio download and normalization
3. Baseline transcription
4. Optional diarization
5. Chunk generation
6. Transcript correction
7. Dataset export
8. Training readiness checks for future Whisper fine-tuning

Private podcast feed URLs, excluded episode GUIDs, tokens, and speaker names should
live only in your local `.env` file. They should not be committed to GitHub.

## Architecture

- Frontend: Next.js and React in `frontend/`
- Backend: FastAPI in `backend/`
- Database: PostgreSQL, run locally through Docker
- Queue/cache: Redis, run locally through Docker
- Storage: local files under `data/`
- Audio tools: `ffmpeg` and `ffprobe`
- Transcription: provider interface with local faster-whisper and API-provider hooks
- Diarization: optional pyannote provider

## What Docker Is Doing Here

Docker Desktop runs PostgreSQL and Redis in isolated local containers.

- PostgreSQL stores episodes, jobs, transcript segments, chunks, speaker turns, and
  review metadata.
- Redis is optional for local background jobs. The default setup uses FastAPI
  background tasks, but Redis/RQ is already wired for longer-running workers.
- Docker volumes keep database data between restarts.

You do not need to install PostgreSQL or Redis directly on Windows if Docker is
working.

## Prerequisites

- Windows PowerShell
- Docker Desktop
- Python 3.11+
- Node.js 20+
- `ffmpeg` and `ffprobe` available on PATH

Check Docker:

```powershell
docker info
docker compose version
```

Check audio tools:

```powershell
ffmpeg -version
ffprobe -version
```

If `ffmpeg` or `ffprobe` is installed but not on PATH, set explicit paths in
`.env`.

## First-Time Setup

From the repository root:

```powershell
Copy-Item .env.example .env
```

Then edit:

```text
<repo-root>\.env
```

Set the private project values there:

```env
RSS_FEED_URL=https://your-authorized-podcast.example/rss
EXCLUDED_RSS_GUIDS=guid-to-skip-1,guid-to-skip-2
SPEAKER_MAP_TARGETS=Host A,Host B,Guest,Unknown
```

Leave `EXCLUDED_RSS_GUIDS` blank if there are no episodes to skip. Do not put
private values in `.env.example`; that file is tracked only as a safe template.
Use `SPEAKER_MAP_TARGETS` for the host names you want to appear in the speaker
map dropdown. Restart the backend after changing it.

## Environment Reference

Important local defaults:

```env
DATABASE_URL=postgresql+psycopg://transcriber:transcriber@localhost:5432/podcast_transcriber
REDIS_URL=redis://localhost:6379/0
FRONTEND_ORIGIN=http://localhost:3000
NEXT_PUBLIC_API_BASE_URL=http://localhost:8010
DATA_DIR=./data
FFMPEG_PATH=ffmpeg
FFPROBE_PATH=ffprobe
JOB_QUEUE_BACKEND=background
SPEAKER_MAP_TARGETS=Host A,Host B,Guest,Unknown
```

Local faster-whisper baseline:

```env
TRANSCRIPTION_PROVIDER=faster-whisper
LOCAL_WHISPER_MODEL=small.en
LOCAL_WHISPER_DEVICE=cpu
LOCAL_WHISPER_COMPUTE_TYPE=int8
LOCAL_WHISPER_WORD_TIMESTAMPS=true
LOCAL_WHISPER_VAD_FILTER=true
LOCAL_WHISPER_DOWNLOAD_ROOT=./data/models/whisper
```

Optional API transcription hook:

```env
TRANSCRIPTION_PROVIDER=api
TRANSCRIPTION_API_PROVIDER=openai
TRANSCRIPTION_MODEL=
TRANSCRIPTION_API_KEY=
```

Optional diarization:

```env
DIARIZATION_ENABLED=true
DIARIZATION_PROVIDER=pyannote
HF_TOKEN=hf_your_token_here
PYANNOTE_MODEL=pyannote/speaker-diarization-community-1
PYANNOTE_DEVICE=cpu
PYANNOTE_MIN_SPEAKERS=2
PYANNOTE_MAX_SPEAKERS=2
PYANNOTE_CACHE_DIR=./data/models/pyannote
PYANNOTE_METRICS_ENABLED=false
HF_HUB_DISABLE_XET=true
HF_HUB_DOWNLOAD_TIMEOUT=60
```

Pyannote models may require accepting terms on Hugging Face and using a token
with read access.

## Start PostgreSQL And Redis

From the repository root:

```powershell
docker compose up -d
```

Verify both containers are healthy:

```powershell
docker compose ps
docker compose exec postgres pg_isready -U transcriber -d podcast_transcriber
docker compose exec redis redis-cli ping
```

Expected results:

- PostgreSQL status is `healthy`
- `pg_isready` says `accepting connections`
- Redis returns `PONG`

Stop the services when you are done:

```powershell
docker compose down
```

This keeps database data because Docker volumes remain. To delete all local
database and Redis data, use `docker compose down -v`.

## Backend Setup

Create and activate a virtual environment:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run the API:

```powershell
uvicorn app.main:app --reload --port 8010
```

Open:

```text
http://localhost:8010/health
http://localhost:8010/docs
```

If port `8000` is blocked on Windows, use `8010` as shown above.

## Frontend Setup

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open:

```text
http://localhost:3000/episodes
```

The Episodes page has an RSS input. Leave it blank to use the backend
`RSS_FEED_URL` from `.env`, or paste another authorized feed URL for one-off
ingestion.

## Basic Workflow

1. Start Docker, backend, and frontend.
2. Ingest an authorized RSS feed from `/episodes`.
3. Open an episode detail page.
4. Download audio.
5. Normalize audio to mono 16 kHz WAV.
6. Transcribe with the configured provider.
7. Optionally diarize speakers.
8. Generate chunks.
9. Review chunks in the Transcript Updater.
10. Assign episodes to `train`, `validation`, or `test`.
11. Export the reviewed dataset from `/exports`.
12. Check future fine-tuning readiness from `/training`.

## API Examples

Ingest the feed configured in `.env`:

```powershell
$body = @{ rss_feed_url = $null } | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://localhost:8010/api/ingest/rss" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

Download and normalize one episode:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/{episode_id}/download" -Method Post
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/{episode_id}/normalize" -Method Post
```

Transcribe:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/{episode_id}/transcribe" -Method Post
```

Diarize, if enabled:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/{episode_id}/diarize" -Method Post
```

Generate chunks:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/{episode_id}/chunks" -Method Post
```

Generate missing chunk turn rows:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/{episode_id}/chunk-turns" -Method Post
```

Create a dataset export:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/exports/dataset" -Method Post
```

Check training readiness:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/training/readiness"
```

## Data And Generated Files

Generated files are intentionally ignored by Git:

- `data/raw_audio/`
- `data/normalized_audio/`
- `data/chunks/`
- `data/transcripts/`
- `data/diarization/`
- `data/exports/`
- `data/models/`

The app stores paths to these files in PostgreSQL. If you delete generated audio
files, you may need to rerun download, normalization, transcription, or chunking.

## Review And Export Notes

- Dataset export includes only chunks with `review_status=reviewed`.
- If a chunk has speaker-specific turn rows, every turn row must also be
  reviewed before that chunk is exportable.
- Only episodes assigned to `train`, `validation`, or `test` are exported.
- Episodes marked `unset` or `exclude` are skipped.
- Speaker maps should use generic labels or locally meaningful names that you
  are comfortable keeping in your private database.
- The speaker-map dropdown is populated from `SPEAKER_MAP_TARGETS` in `.env` via
  `GET /api/config/ui`, so real host names can appear locally without being
  committed to Git.

## Training Readiness

The Training page is a gated placeholder for future Whisper fine-tuning. It does
not train a model yet.

It currently reports:

- reviewed chunk count
- reviewed duration
- train, validation, and test coverage
- training-ready chunks, meaning reviewed chunks whose split rows are also
  reviewed
- required minimum data before training should become available

## Troubleshooting

Docker image pull fails with `EOF`:

```powershell
docker compose pull
docker pull postgres:16
docker pull redis:7
docker compose up -d
```

If this keeps happening, restart Docker Desktop and check network or proxy
settings.

PostgreSQL connection fails:

```powershell
docker compose ps
docker compose exec postgres pg_isready -U transcriber -d podcast_transcriber
```

Make sure `DATABASE_URL` matches the `docker-compose.yml` credentials.

Frontend cannot reach backend:

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8010
```

Then restart the frontend dev server. Next.js reads `NEXT_PUBLIC_*` values at
startup.

New API route returns `Not Found`:

Restart the backend. A stale `uvicorn --reload` process can keep serving old
routes.

Port is unavailable:

Use another port and update `NEXT_PUBLIC_API_BASE_URL` if needed:

```powershell
uvicorn app.main:app --reload --port 8011
```

## Development Checks

Backend tests:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m unittest discover -s tests
```

Frontend checks:

```powershell
cd frontend
npm run typecheck
npm run build
```

Search for private values before pushing:

```powershell
rg "your-private-feed|private-guid|private-speaker-name"
git status --short
```

## Git Hygiene

`.env` is ignored by Git. Keep private values there:

```text
<repo-root>\.env
```

`.env.example` is tracked by Git and should contain only safe placeholders.

If private values were ever committed and pushed, removing them from current
files is not enough to erase GitHub history. Rewrite repository history or rotate
the exposed values if that matters for your use case.
