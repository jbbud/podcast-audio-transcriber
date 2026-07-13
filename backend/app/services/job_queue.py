from typing import Any

from fastapi import BackgroundTasks

from app.config import get_settings
from app.db.models import Job
from app.services.episode_jobs import run_episode_job


class JobQueueError(RuntimeError):
    pass


def enqueue_episode_job(
    *,
    background_tasks: BackgroundTasks,
    job: Job,
    episode_id: int,
    job_type: str,
    options: dict[str, Any] | None = None,
) -> None:
    settings = get_settings()
    backend = settings.job_queue_backend.strip().lower()
    options = options or {}

    if backend == "background":
        background_tasks.add_task(
            run_episode_job,
            job_id=job.id,
            episode_id=episode_id,
            job_type=job_type,
            options=options,
        )
        return

    if backend == "rq":
        _enqueue_rq_job(
            job_id=job.id,
            episode_id=episode_id,
            job_type=job_type,
            options=options,
        )
        return

    raise JobQueueError(
        "Unsupported JOB_QUEUE_BACKEND. Use 'background' or 'rq'."
    )


def _enqueue_rq_job(
    *,
    job_id: int,
    episode_id: int,
    job_type: str,
    options: dict[str, Any],
) -> None:
    settings = get_settings()
    try:
        from redis import Redis
        from rq import Queue
    except ImportError as exc:  # pragma: no cover - optional runtime backend
        raise JobQueueError(
            "Redis/RQ job backend requires redis and rq. "
            "Run pip install -r backend/requirements.txt."
        ) from exc

    redis_connection = Redis.from_url(settings.redis_url)
    queue = Queue(settings.job_queue_name, connection=redis_connection)
    queue.enqueue(
        "app.services.episode_jobs.run_episode_job",
        kwargs={
            "job_id": job_id,
            "episode_id": episode_id,
            "job_type": job_type,
            "options": options,
        },
        job_timeout=settings.job_timeout_seconds,
    )
