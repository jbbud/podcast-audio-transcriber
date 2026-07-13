from typing import Any

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Episode, Job
from app.db.session import SessionLocal
from app.services.audio_download import AudioDownloadError, download_audio_file
from app.services.audio_preprocess import AudioPreprocessError, normalize_audio_file
from app.services.audio_tools import AudioToolError, resolve_storage_path, to_storage_path
from app.services.baseline_diarize import (
    BaselineDiarizationError,
    create_diarization_provider,
    run_baseline_diarization,
)
from app.services.baseline_transcribe import (
    BaselineTranscriptionError,
    run_baseline_transcription,
)
from app.services.chunker import ChunkingConfig, ChunkingError, generate_episode_chunks
from app.services.transcription import create_transcription_provider


JOB_RUNNING_STATUS = {
    "download_audio": "downloading",
    "normalize_audio": "normalizing",
    "transcribe_episode": "transcribing",
    "diarize_episode": "diarizing",
    "chunk_episode": "chunking",
}

JOB_SUCCESS_STATUS = {
    "download_audio": "downloaded",
    "normalize_audio": "normalized",
    "transcribe_episode": "transcribed",
    "diarize_episode": "diarized",
    "chunk_episode": "chunked",
}

JOB_FAILED_STATUS = {
    "download_audio": "download_failed",
    "normalize_audio": "normalize_failed",
    "transcribe_episode": "transcribe_failed",
    "diarize_episode": "diarize_failed",
    "chunk_episode": "chunk_failed",
}


class EpisodeJobError(RuntimeError):
    pass


def create_episode_job(db: Session, *, episode: Episode, job_type: str) -> Job:
    if job_type not in JOB_RUNNING_STATUS:
        raise EpisodeJobError(f"Unsupported episode job type: {job_type}")

    job = Job(
        job_type=job_type,
        episode_id=episode.id,
        status="queued",
        progress=0.0,
    )
    episode.status = JOB_RUNNING_STATUS[job_type]
    db.add_all([episode, job])
    db.commit()
    db.refresh(job)
    return job


def run_episode_job(
    *,
    job_id: int,
    episode_id: int,
    job_type: str,
    options: dict[str, Any] | None = None,
) -> None:
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        episode = db.get(Episode, episode_id)
        if job is None or episode is None:
            return

        options = options or {}
        _mark_running(db, job, episode)

        try:
            _run_job(db, episode, job_type, options)
        except (
            AudioDownloadError,
            AudioPreprocessError,
            AudioToolError,
            BaselineTranscriptionError,
            BaselineDiarizationError,
            ChunkingError,
            RuntimeError,
            ValueError,
        ) as exc:
            db.rollback()
            _mark_failed(db, job_id, episode_id, job_type, str(exc))
            return

        _mark_succeeded(db, job, episode, job_type)


def _run_job(
    db: Session,
    episode: Episode,
    job_type: str,
    options: dict[str, Any],
) -> None:
    settings = get_settings()

    if job_type == "download_audio":
        result = download_audio_file(
            episode_id=episode.id,
            enclosure_url=episode.enclosure_url,
            enclosure_type=episode.enclosure_type,
            data_dir=settings.data_dir,
            ffprobe_path=settings.ffprobe_path,
        )
        episode.local_audio_path = to_storage_path(settings.data_dir, result.audio_path)
        episode.duration_seconds = result.duration_seconds
        db.add(episode)
        return

    if job_type == "normalize_audio":
        if not episode.local_audio_path:
            raise EpisodeJobError("Download audio before normalizing")
        input_path = resolve_storage_path(settings.data_dir, episode.local_audio_path)
        result = normalize_audio_file(
            episode_id=episode.id,
            input_path=input_path,
            data_dir=settings.data_dir,
            ffmpeg_path=settings.ffmpeg_path,
            ffprobe_path=settings.ffprobe_path,
        )
        episode.normalized_audio_path = to_storage_path(settings.data_dir, result.audio_path)
        episode.duration_seconds = result.duration_seconds
        db.add(episode)
        return

    if job_type == "transcribe_episode":
        provider = create_transcription_provider(settings)
        run_baseline_transcription(
            db=db,
            episode=episode,
            data_dir=settings.data_dir,
            provider=provider,
        )
        return

    if job_type == "diarize_episode":
        provider = create_diarization_provider(settings)
        run_baseline_diarization(
            db=db,
            episode=episode,
            data_dir=settings.data_dir,
            provider=provider,
        )
        return

    if job_type == "chunk_episode":
        generate_episode_chunks(
            db=db,
            episode=episode,
            data_dir=settings.data_dir,
            ffmpeg_path=settings.ffmpeg_path,
            config=ChunkingConfig(
                minimum_seconds=settings.chunk_minimum_seconds,
                target_seconds=settings.chunk_target_seconds,
                maximum_seconds=settings.chunk_maximum_seconds,
                write_audio=settings.chunk_write_audio,
            ),
            force=bool(options.get("force", False)),
        )
        return

    raise EpisodeJobError(f"Unsupported episode job type: {job_type}")


def _mark_running(db: Session, job: Job, episode: Episode) -> None:
    job.status = "running"
    job.progress = 0.05
    episode.status = JOB_RUNNING_STATUS[job.job_type]
    db.add_all([job, episode])
    db.commit()


def _mark_succeeded(db: Session, job: Job, episode: Episode, job_type: str) -> None:
    episode.status = JOB_SUCCESS_STATUS[job_type]
    job.status = "succeeded"
    job.progress = 1.0
    job.error_message = None
    db.add_all([episode, job])
    db.commit()


def _mark_failed(
    db: Session,
    job_id: int,
    episode_id: int,
    job_type: str,
    message: str,
) -> None:
    job = db.get(Job, job_id)
    episode = db.get(Episode, episode_id)
    if job is None or episode is None:
        return

    episode.status = JOB_FAILED_STATUS[job_type]
    job.status = "failed"
    job.error_message = message
    db.add_all([episode, job])
    db.commit()
