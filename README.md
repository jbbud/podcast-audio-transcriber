# Podcast Audio Transcriber

A full-stack MVP for building corrected podcast transcription datasets. The first milestone covers project scaffolding, RSS ingestion, episode storage, and the `/episodes` UI. The workflow is designed to grow into audio download, API transcription, chunk correction, dataset export, and evaluation.

## Architecture

- Frontend: Next.js + React in `frontend/`
- Backend: FastAPI in `backend/`
- Database: PostgreSQL
- Queue dependency: Redis/RQ optional, with FastAPI background jobs as the default local backend
- Storage: local filesystem under `data/`
- Audio tools: `ffmpeg` and `ffprobe`
- Transcription: provider interface with local faster-whisper baseline
- Diarization: optional pyannote provider for speaker pre-labeling

## Current Milestone

Implemented:

- Configurable RSS feed URL
- RSS parsing from enclosure URLs, not Spotify embeds
- Episode upsert by RSS guid or enclosure URL
- Configured RSS GUID exclusions for guest episodes not authorized for the dataset
- Database models for episodes, jobs, transcripts, segments, chunks, speakers, and evaluations
- RSS ingestion job tracking
- Background job start/polling for long-running episode actions
- `/api/episodes`, `/api/ingest/rss`, `/api/jobs/{id}` endpoints
- `/episodes` frontend with ingest, refresh, status, and episode split controls
- One-episode audio download from RSS enclosure URLs
- ffprobe duration validation
- Audio normalization to mono 16 kHz WAV
- Episode detail controls for download and normalize
- Local faster-whisper baseline transcription
- OpenAI API transcription provider implementation behind the same provider interface
- Timestamped segment persistence and baseline transcript display
- Transcription provider interface shape for `ApiProvider` and `FasterWhisperProvider`
- Optional pyannote diarization, RTTM export, speaker-turn storage, and segment speaker-label alignment
- Diarization config defaults:
  - `DIARIZATION_ENABLED=false`
  - `DIARIZATION_PROVIDER=pyannote`
  - `HF_TOKEN=`
- Versioned dataset exports under `data/exports/{export_id}/`

## Prerequisites

- Python 3.11+
- Node.js 20+
- Docker Desktop, for PostgreSQL and Redis
- `ffmpeg` and `ffprobe` available on your PATH

Check audio tools:

```powershell
ffmpeg -version
ffprobe -version
```

If those commands fail, install ffmpeg or add its `bin` folder to your PATH.
If the tools are installed but not on PATH, set:

```env
FFMPEG_PATH=C:\path\to\ffmpeg.exe
FFPROBE_PATH=C:\path\to\ffprobe.exe
```

## Setup

Copy environment settings:

```powershell
Copy-Item .env.example .env
```

Start PostgreSQL and Redis:

```powershell
docker compose up -d
```

Install backend dependencies:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run the backend:

```powershell
uvicorn app.main:app --reload --port 8010
```

By default, long-running episode actions use FastAPI background tasks:

```env
JOB_QUEUE_BACKEND=background
```

To use Redis/RQ instead, keep Redis running through Docker, set:

```env
JOB_QUEUE_BACKEND=rq
JOB_QUEUE_NAME=episode_jobs
JOB_TIMEOUT_SECONDS=7200
```

Then start a worker in a second backend terminal:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m app.worker
```

If Docker is not available and you only want to exercise the milestone UI/API locally, you can temporarily use SQLite:

```powershell
$env:DATABASE_URL="sqlite:///../data/dev.db"
uvicorn app.main:app --reload --port 8010
```

Use PostgreSQL for the real workflow.

Install frontend dependencies:

```powershell
cd frontend
npm install
```

Run the frontend:

```powershell
npm run dev
```

Open:

- Frontend: http://localhost:3000/episodes
- Backend health: http://localhost:8010/health
- API docs: http://localhost:8010/docs

## Configuration

The authorized feed is configured by default:

```env
RSS_FEED_URL=https://anchor.fm/s/1d3661a0/podcast/rss
EXCLUDED_RSS_GUIDS=95353d46-cca1-4495-9f3b-77dc837e3445,c56d1396-a366-40c6-bc23-4f220f3a4e24,a2dded14-da7f-46b5-9b91-0786b942b108,7fa8186b-665b-4d3f-8c76-bed5c0545226,9ddf639a-ed89-43f6-9151-a26db8b5face,843575d8-ce6d-4ff3-bf92-01450ec72f1d,7b4508d7-0b2f-48d6-b537-918ba94f8aa6
```

The app can ingest other authorized podcast RSS feeds by entering a different URL in the `/episodes` screen or changing `RSS_FEED_URL`.
Episodes listed in `EXCLUDED_RSS_GUIDS` are skipped during ingestion. This protects the project from reimporting guest episodes that are not authorized for the training dataset.

## Milestone 2: Audio Download And Normalization

Download one authorized episode:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/60/download" -Method Post
```

Normalize it to mono 16 kHz WAV:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/60/normalize" -Method Post
```

The same actions are available on each episode detail page:

```text
http://localhost:3000/episodes/{episode_id}
```

Outputs:

- Raw audio: `data/raw_audio/{episode_id}.{ext}`
- Normalized audio: `data/normalized_audio/{episode_id}.wav`
- Episode fields updated: `local_audio_path`, `normalized_audio_path`, `duration_seconds`, `status`
- Action endpoints return a `Job`; poll `/api/jobs/{job_id}` until `status` is `succeeded` or `failed`

Transcription is intentionally behind a provider interface:

```env
TRANSCRIPTION_PROVIDER=faster-whisper
TRANSCRIPTION_API_PROVIDER=openai
TRANSCRIPTION_MODEL=
TRANSCRIPTION_API_KEY=
LOCAL_WHISPER_MODEL=small.en
LOCAL_WHISPER_DEVICE=cpu
LOCAL_WHISPER_COMPUTE_TYPE=int8
LOCAL_WHISPER_WORD_TIMESTAMPS=true
LOCAL_WHISPER_VAD_FILTER=true
LOCAL_WHISPER_DOWNLOAD_ROOT=./data/models/whisper
```

The local faster-whisper provider is the MVP baseline. Both API and local providers return the same segment shape: `start_time`, `end_time`, `text`, optional `word_timestamps`, optional `confidence`, `provider`, and `model_name`.

## Milestone 3: Baseline Transcription

Episode 25 is the first validated test case once it is normalized:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/25/transcribe" -Method Post
```

The endpoint:

- requires `normalized_audio_path`
- loads the local faster-whisper model
- stores full baseline text in `transcripts`
- stores timestamped rows in `segments`
- defaults `baseline_speaker` to `Unknown`
- marks the episode `transcribed`
- returns immediately with a queued job id; poll `/api/jobs/{job_id}` for completion

The first run may download model files into:

```text
data/models/whisper
```

For CPU-only testing, start with:

```env
LOCAL_WHISPER_MODEL=small.en
LOCAL_WHISPER_DEVICE=cpu
LOCAL_WHISPER_COMPUTE_TYPE=int8
```

## Milestone 4: Speaker Diarization

Diarization is optional and uses `pyannote.audio` locally. Before running it:

1. Accept the model terms for `pyannote/speaker-diarization-community-1` on Hugging Face.
2. Create a Hugging Face token with read access to that model.
3. Put the token in `.env`.

Recommended local settings:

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

Run diarization for a normalized episode:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/25/diarize" -Method Post
```

The endpoint:

- requires `normalized_audio_path`
- loads the pyannote diarization pipeline
- stores speaker turns in `speaker_turns`
- writes RTTM output to `data/diarization/{episode_id}.rttm`
- updates existing transcript segments with `SPEAKER_00`, `SPEAKER_01`, or `Unknown`
- marks the episode `diarized`
- returns immediately with a queued job id; poll `/api/jobs/{job_id}` for completion

View saved turns:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/25/speaker-turns"
```

## Milestone 5: Chunk Generation

Chunks are generated from existing transcript segments and speaker labels:

```env
CHUNK_MINIMUM_SECONDS=10
CHUNK_TARGET_SECONDS=25
CHUNK_MAXIMUM_SECONDS=35
CHUNK_WRITE_AUDIO=true
```

Generate review chunks for a transcribed episode:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/25/chunks" -Method Post
```

View saved chunks:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/25/chunks"
```

Listen to one saved chunk in the browser:

```text
http://localhost:8010/api/chunks/{chunk_id}/audio
```

The endpoint:

- requires transcript segments
- writes rows to `chunks`
- cuts WAV snippets to `data/chunks/{episode_id}/{chunk_number}.wav`
- serves chunk audio to the episode detail page with native browser controls
- uses `SPEAKER_00`, `SPEAKER_01`, `Unknown`, or `Mixed` as the baseline speaker
- refuses to replace reviewed or edited chunks unless `force=true` is passed
- marks the episode `chunked`

## Milestone 6: Chunk Correction UI

The episode detail page includes a review editor for each chunk:

- audio playback
- playback speed and replay controls
- previous/next chunk context
- corrected transcript text
- corrected speaker label
- speaker labels for Benjamin, Oren, Guest, Unknown, Overlap, Ad, Music, Skip, Mixed, plus detected machine labels
- episode-level speaker mapping from labels like `SPEAKER_00` to human names
- diarization/transcript split rows for mixed-speaker chunks
- review status
- reviewer notes
- keyboard shortcuts while editing: `Ctrl+Enter` saves, `Alt+R` marks reviewed, `Alt+P` toggles playback

When chunks are generated, the backend also creates `chunk_turns` rows. These rows are the editable speaker-specific spans inside a chunk. If word timestamps are available, turn rows are split by diarization boundaries at the word level. If word timestamps are unavailable, the app falls back to one editable row per transcript segment.

Manual split workflow:

1. In a turn textarea, select the words that should become their own speaker row.
2. Click **Split Selection**.
3. Set the speaker for each resulting row.
4. Save the chunk.

If no text is selected, the split button uses the cursor position and creates two rows.

If you generated chunks before this feature existed, create missing split rows without deleting existing chunk corrections:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/episodes/25/chunk-turns" -Method Post
```

Save one corrected chunk through the API:

```powershell
$body = @{
  corrected_text = "Corrected transcript text"
  corrected_speaker = "SPEAKER_00"
  review_status = "reviewed"
  notes = "Checked against audio"
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://localhost:8010/api/chunks/42" `
  -Method Patch `
  -ContentType "application/json" `
  -Body $body
```

Save turn-level corrections through the same endpoint:

```powershell
$body = @{
  review_status = "reviewed"
  turns = @(
    @{
      id = 101
      corrected_text = "Corrected text for this speaker span"
      corrected_speaker = "SPEAKER_00"
      review_status = "reviewed"
      notes = "Boundary checked"
    }
  )
} | ConvertTo-Json -Depth 4

Invoke-RestMethod `
  -Uri "http://localhost:8010/api/chunks/42" `
  -Method Patch `
  -ContentType "application/json" `
  -Body $body
```

Allowed review statuses:

```text
unreviewed
reviewed
needs_followup
excluded
```

## Milestone 7: Dataset Export

The export page is available at:

```text
http://localhost:3000/exports
```

Create a reviewed dataset export:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/exports/dataset" -Method Post
```

Load the latest export manifest:

```powershell
Invoke-RestMethod -Uri "http://localhost:8010/api/exports/latest"
```

Download split files:

```text
http://localhost:8010/api/exports/files/train
http://localhost:8010/api/exports/files/validation
http://localhost:8010/api/exports/files/test
```

The exporter:

- includes only chunks with `review_status=reviewed`
- includes turn-split chunks only when every turn is also `reviewed`
- includes only episodes assigned to `train`, `validation`, or `test`
- skips episodes marked `unset` or `exclude`
- writes versioned files to `data/exports/{export_id}/train.jsonl`, `validation.jsonl`, and `test.jsonl`
- writes `data/exports/{export_id}/manifest.json` and updates `data/exports/manifest.json` as the latest pointer
- includes chunk text, audio path, timings, episode metadata, and speaker turns
- includes manual-split provenance fields for corrected turn rows
- resolves unmapped machine labels through the episode speaker map when available

Assign episode splits on the Episodes page before exporting records.

## Next Milestones

1. Define the evaluation target and reporting workflow
