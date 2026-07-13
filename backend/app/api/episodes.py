from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.db.models import Chunk, ChunkTurn, Episode, Job, Segment, SpeakerTurn
from app.db.session import get_db
from app.schemas.episodes import EpisodeOut, EpisodeSpeakerMapUpdate, EpisodeSplitUpdate
from app.schemas.jobs import JobOut
from app.schemas.transcription import (
    ChunkOut,
    ChunkUpdate,
    GenerateChunkTurnsResponse,
    SegmentOut,
    SpeakerTurnOut,
)
from app.services.audio_tools import resolve_storage_path
from app.services.chunker import (
    ChunkingError,
    generate_missing_chunk_turns,
)
from app.services.episode_jobs import (
    EpisodeJobError,
    create_episode_job,
)
from app.services.job_queue import JobQueueError, enqueue_episode_job

router = APIRouter(tags=["episodes"])


@router.get("/episodes", response_model=list[EpisodeOut])
def list_episodes(
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[Episode]:
    statement = (
        select(Episode)
        .order_by(Episode.published_at.desc().nullslast(), Episode.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(statement).all())


@router.get("/episodes/{episode_id}", response_model=EpisodeOut)
def get_episode(episode_id: int, db: Session = Depends(get_db)) -> Episode:
    episode = db.get(Episode, episode_id)
    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")
    return episode


@router.get("/episodes/{episode_id}/segments", response_model=list[SegmentOut])
def list_episode_segments(
    episode_id: int,
    db: Session = Depends(get_db),
) -> list[Segment]:
    episode = _get_authorized_episode(episode_id, db)
    statement = (
        select(Segment)
        .where(Segment.episode_id == episode.id)
        .order_by(Segment.start_time.asc(), Segment.id.asc())
    )
    return list(db.scalars(statement).all())


@router.get("/episodes/{episode_id}/speaker-turns", response_model=list[SpeakerTurnOut])
def list_episode_speaker_turns(
    episode_id: int,
    db: Session = Depends(get_db),
) -> list[SpeakerTurn]:
    episode = _get_authorized_episode(episode_id, db)
    statement = (
        select(SpeakerTurn)
        .where(SpeakerTurn.episode_id == episode.id)
        .order_by(SpeakerTurn.start_time.asc(), SpeakerTurn.id.asc())
    )
    return list(db.scalars(statement).all())


@router.get("/episodes/{episode_id}/chunks", response_model=list[ChunkOut])
def list_episode_chunks(
    episode_id: int,
    db: Session = Depends(get_db),
) -> list[Chunk]:
    episode = _get_authorized_episode(episode_id, db)
    return _list_chunks_for_episode(episode.id, db)


@router.get("/chunks/{chunk_id}/audio")
def get_chunk_audio(
    chunk_id: int,
    db: Session = Depends(get_db),
) -> FileResponse:
    chunk = db.get(Chunk, chunk_id)
    if chunk is None:
        raise HTTPException(status_code=404, detail="Chunk not found")

    _get_authorized_episode(chunk.episode_id, db)

    if not chunk.audio_chunk_path:
        raise HTTPException(status_code=404, detail="Chunk has no audio file")

    settings = get_settings()
    audio_path = resolve_storage_path(settings.data_dir, chunk.audio_chunk_path).resolve()
    chunks_root = (settings.data_dir / "chunks").resolve()
    try:
        audio_path.relative_to(chunks_root)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Chunk audio path is invalid") from exc

    if not audio_path.exists():
        raise HTTPException(status_code=404, detail="Chunk audio file not found")

    return FileResponse(
        audio_path,
        media_type="audio/wav",
        filename=audio_path.name,
    )


@router.patch("/chunks/{chunk_id}", response_model=ChunkOut)
def update_chunk(
    chunk_id: int,
    payload: ChunkUpdate,
    db: Session = Depends(get_db),
) -> Chunk:
    chunk = _get_chunk_with_turns(chunk_id, db)
    if chunk is None:
        raise HTTPException(status_code=404, detail="Chunk not found")

    _get_authorized_episode(chunk.episode_id, db)

    update_data = payload.model_dump(
        exclude_unset=True,
        exclude={"replace_turns", "turns"},
    )
    for field_name, value in update_data.items():
        setattr(chunk, field_name, value)

    if payload.turns is not None:
        if payload.replace_turns:
            _replace_chunk_turns(chunk, payload.turns, db)
        else:
            turns_by_id = {turn.id: turn for turn in chunk.turns}
            for turn_payload in payload.turns:
                if turn_payload.id is None:
                    raise HTTPException(
                        status_code=400,
                        detail="New chunk turns require replace_turns=true",
                    )
                turn = turns_by_id.get(turn_payload.id)
                if turn is None:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"Chunk turn {turn_payload.id} does not belong to this chunk"
                        ),
                    )
                turn_update = turn_payload.model_dump(
                    exclude_unset=True,
                    exclude={"id"},
                )
                for field_name, value in turn_update.items():
                    setattr(turn, field_name, value)
                db.add(turn)
        _sync_chunk_correction_rollup(chunk)

    db.add(chunk)
    db.commit()
    updated = _get_chunk_with_turns(chunk.id, db)
    if updated is None:
        raise HTTPException(status_code=404, detail="Chunk not found")
    return updated


@router.post("/episodes/{episode_id}/download", response_model=JobOut)
def download_episode_audio(
    episode_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Job:
    episode = _get_authorized_episode(episode_id, db)
    return _queue_episode_job(
        db=db,
        background_tasks=background_tasks,
        episode=episode,
        job_type="download_audio",
    )


@router.post("/episodes/{episode_id}/normalize", response_model=JobOut)
def normalize_episode_audio(
    episode_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Job:
    episode = _get_authorized_episode(episode_id, db)

    if not episode.local_audio_path:
        raise HTTPException(status_code=400, detail="Download audio before normalizing")

    return _queue_episode_job(
        db=db,
        background_tasks=background_tasks,
        episode=episode,
        job_type="normalize_audio",
    )


@router.post("/episodes/{episode_id}/transcribe", response_model=JobOut)
def transcribe_episode_audio(
    episode_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Job:
    episode = _get_authorized_episode(episode_id, db)

    if not episode.normalized_audio_path:
        raise HTTPException(status_code=400, detail="Normalize audio before transcription")

    return _queue_episode_job(
        db=db,
        background_tasks=background_tasks,
        episode=episode,
        job_type="transcribe_episode",
    )


@router.post("/episodes/{episode_id}/diarize", response_model=JobOut)
def diarize_episode_audio(
    episode_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Job:
    episode = _get_authorized_episode(episode_id, db)

    if not episode.normalized_audio_path:
        raise HTTPException(status_code=400, detail="Normalize audio before diarization")

    return _queue_episode_job(
        db=db,
        background_tasks=background_tasks,
        episode=episode,
        job_type="diarize_episode",
    )


@router.post("/episodes/{episode_id}/chunks", response_model=JobOut)
def generate_episode_review_chunks(
    episode_id: int,
    background_tasks: BackgroundTasks,
    force: bool = Query(False),
    db: Session = Depends(get_db),
) -> Job:
    episode = _get_authorized_episode(episode_id, db)

    if not episode.normalized_audio_path:
        raise HTTPException(status_code=400, detail="Normalize audio before chunking")

    return _queue_episode_job(
        db=db,
        background_tasks=background_tasks,
        episode=episode,
        job_type="chunk_episode",
        options={"force": force},
    )


@router.post(
    "/episodes/{episode_id}/chunk-turns",
    response_model=GenerateChunkTurnsResponse,
)
def generate_episode_review_chunk_turns(
    episode_id: int,
    db: Session = Depends(get_db),
) -> GenerateChunkTurnsResponse:
    episode = _get_authorized_episode(episode_id, db)

    try:
        result = generate_missing_chunk_turns(db=db, episode=episode)
    except ChunkingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.commit()
    db.refresh(episode)

    return GenerateChunkTurnsResponse(
        episode=episode,
        chunks=_list_chunks_for_episode(episode.id, db),
        created_turns=result.created_turns,
    )


@router.patch("/episodes/{episode_id}/split", response_model=EpisodeOut)
def update_episode_split(
    episode_id: int,
    payload: EpisodeSplitUpdate,
    db: Session = Depends(get_db),
) -> Episode:
    episode = db.get(Episode, episode_id)
    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    episode.split = payload.split
    db.add(episode)
    db.commit()
    db.refresh(episode)
    return episode


@router.patch("/episodes/{episode_id}/speaker-map", response_model=EpisodeOut)
def update_episode_speaker_map(
    episode_id: int,
    payload: EpisodeSpeakerMapUpdate,
    db: Session = Depends(get_db),
) -> Episode:
    episode = _get_authorized_episode(episode_id, db)
    episode.speaker_label_map = _normalize_speaker_map(payload.speaker_label_map)
    db.add(episode)
    db.commit()
    db.refresh(episode)
    return episode


def _get_authorized_episode(episode_id: int, db: Session) -> Episode:
    episode = db.get(Episode, episode_id)
    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    excluded_guids = get_settings().excluded_rss_guid_set
    if episode.rss_guid and episode.rss_guid in excluded_guids:
        raise HTTPException(
            status_code=403,
            detail="This episode is excluded from the authorized dataset",
        )
    return episode


def _normalize_speaker_map(raw_map: dict[str, str]) -> dict[str, str]:
    speaker_map: dict[str, str] = {}
    for source_label, speaker_name in raw_map.items():
        source_label = source_label.strip()
        speaker_name = speaker_name.strip()
        if source_label and speaker_name:
            speaker_map[source_label] = speaker_name
    return speaker_map


def _get_chunk_with_turns(chunk_id: int, db: Session) -> Chunk | None:
    statement = (
        select(Chunk)
        .options(selectinload(Chunk.turns))
        .where(Chunk.id == chunk_id)
    )
    return db.scalars(statement).one_or_none()


def _list_chunks_for_episode(episode_id: int, db: Session) -> list[Chunk]:
    statement = (
        select(Chunk)
        .options(selectinload(Chunk.turns))
        .where(Chunk.episode_id == episode_id)
        .order_by(Chunk.start_time.asc(), Chunk.id.asc())
    )
    return list(db.scalars(statement).all())


def _queue_episode_job(
    *,
    db: Session,
    background_tasks: BackgroundTasks,
    episode: Episode,
    job_type: str,
    options: dict | None = None,
) -> Job:
    try:
        job = create_episode_job(db, episode=episode, job_type=job_type)
    except EpisodeJobError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        enqueue_episode_job(
            background_tasks=background_tasks,
            job=job,
            episode_id=episode.id,
            job_type=job_type,
            options=options or {},
        )
    except JobQueueError as exc:
        job.status = "failed"
        job.error_message = str(exc)
        episode.status = "job_queue_failed"
        db.add_all([job, episode])
        db.commit()
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return job


def _replace_chunk_turns(chunk: Chunk, turn_payloads: list, db: Session) -> None:
    if not turn_payloads:
        raise HTTPException(status_code=400, detail="A chunk needs at least one turn")

    chunk.turns.clear()
    db.flush()

    replacement_turns: list[ChunkTurn] = []
    for index, turn_payload in enumerate(turn_payloads, start=1):
        start_time = (
            turn_payload.start_time
            if turn_payload.start_time is not None
            else chunk.start_time
        )
        end_time = (
            turn_payload.end_time if turn_payload.end_time is not None else chunk.end_time
        )
        if end_time <= start_time:
            raise HTTPException(
                status_code=400,
                detail="Chunk turn end_time must be greater than start_time",
            )

        baseline_text = (
            turn_payload.baseline_text
            or turn_payload.corrected_text
            or ""
        ).strip()
        if not baseline_text:
            raise HTTPException(
                status_code=400,
                detail="Chunk turn baseline_text cannot be empty",
            )

        replacement_turns.append(
            ChunkTurn(
                chunk_id=chunk.id,
                start_time=start_time,
                end_time=end_time,
                sort_order=turn_payload.sort_order or index,
                baseline_text=baseline_text,
                corrected_text=turn_payload.corrected_text,
                baseline_speaker=turn_payload.baseline_speaker or "Unknown",
                corrected_speaker=turn_payload.corrected_speaker,
                review_status=turn_payload.review_status or "unreviewed",
                notes=turn_payload.notes,
                manual_split=bool(turn_payload.manual_split),
                split_source_turn_id=turn_payload.split_source_turn_id,
                split_source_text=turn_payload.split_source_text,
                source_segment_id=turn_payload.source_segment_id,
                source_speaker_turn_id=turn_payload.source_speaker_turn_id,
            )
        )

    chunk.turns.extend(replacement_turns)
    db.flush()


def _sync_chunk_correction_rollup(chunk: Chunk) -> None:
    if not chunk.turns:
        return

    ordered_turns = sorted(chunk.turns, key=lambda turn: turn.sort_order)
    corrected_text_parts = [
        turn.corrected_text or turn.baseline_text
        for turn in ordered_turns
        if (turn.corrected_text or turn.baseline_text).strip()
    ]
    chunk.corrected_text = " ".join(corrected_text_parts) or None

    speakers = {
        turn.corrected_speaker or turn.baseline_speaker
        for turn in ordered_turns
        if (turn.corrected_speaker or turn.baseline_speaker).strip()
    }
    if len(speakers) == 1:
        chunk.corrected_speaker = next(iter(speakers))
    elif len(speakers) > 1:
        chunk.corrected_speaker = "Mixed"
    else:
        chunk.corrected_speaker = None
