import subprocess
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Chunk, ChunkTurn, Episode, Segment, SpeakerTurn
from app.services.audio_tools import ensure_audio_tool, resolve_storage_path, to_storage_path


class ChunkingError(RuntimeError):
    pass


@dataclass(frozen=True)
class ChunkingConfig:
    minimum_seconds: float = 10.0
    target_seconds: float = 25.0
    maximum_seconds: float = 35.0
    write_audio: bool = True


@dataclass(frozen=True)
class ChunkSpec:
    start_time: float
    end_time: float
    baseline_text: str
    baseline_speaker: str
    segments: tuple[Segment, ...]


@dataclass(frozen=True)
class ChunkTurnSpec:
    start_time: float
    end_time: float
    baseline_text: str
    baseline_speaker: str
    source_segment_id: int | None
    source_speaker_turn_id: int | None


@dataclass(frozen=True)
class ChunkingResult:
    chunks: list[Chunk]


@dataclass(frozen=True)
class ChunkTurnBackfillResult:
    chunks: list[Chunk]
    created_turns: int


def generate_episode_chunks(
    *,
    db: Session,
    episode: Episode,
    data_dir: Path,
    ffmpeg_path: str,
    config: ChunkingConfig,
    force: bool = False,
) -> ChunkingResult:
    if config.minimum_seconds <= 0:
        raise ChunkingError("Chunk minimum duration must be positive")
    if config.target_seconds < config.minimum_seconds:
        raise ChunkingError("Chunk target duration must be at least the minimum duration")
    if config.maximum_seconds < config.target_seconds:
        raise ChunkingError("Chunk maximum duration must be at least the target duration")

    segments = list(
        db.scalars(
            select(Segment)
            .where(Segment.episode_id == episode.id)
            .order_by(Segment.start_time.asc(), Segment.id.asc())
        ).all()
    )
    if not segments:
        raise ChunkingError("Transcribe audio before generating chunks")

    if config.write_audio and not episode.normalized_audio_path:
        raise ChunkingError("Normalize audio before generating audio chunks")

    specs = build_chunk_specs(segments, config)
    if not specs:
        raise ChunkingError("No chunks could be generated from transcript segments")

    audio_source = (
        resolve_storage_path(data_dir, episode.normalized_audio_path)
        if config.write_audio and episode.normalized_audio_path
        else None
    )
    if audio_source and not audio_source.exists():
        raise ChunkingError(f"Normalized audio file does not exist: {audio_source}")

    existing_chunks = list(
        db.scalars(
            select(Chunk)
            .options(selectinload(Chunk.turns))
            .where(Chunk.episode_id == episode.id)
        ).all()
    )
    if existing_chunks and not force:
        reviewed_count = sum(1 for chunk in existing_chunks if _has_review_work(chunk))
        if reviewed_count:
            raise ChunkingError(
                "This episode already has reviewed or edited chunks. "
                "Use force=true only after exporting or backing up the corrections."
            )

    speaker_turns = list(
        db.scalars(
            select(SpeakerTurn)
            .where(SpeakerTurn.episode_id == episode.id)
            .order_by(SpeakerTurn.start_time.asc(), SpeakerTurn.end_time.asc())
        ).all()
    )

    db.execute(delete(Chunk).where(Chunk.episode_id == episode.id))

    chunks: list[Chunk] = []
    chunk_specs: list[tuple[Chunk, ChunkSpec]] = []
    for index, spec in enumerate(specs, start=1):
        audio_chunk_path = None
        if audio_source:
            destination = _audio_chunk_path(data_dir, episode.id, index)
            _write_audio_chunk(
                source_path=audio_source,
                destination_path=destination,
                start_time=spec.start_time,
                end_time=spec.end_time,
                ffmpeg_path=ffmpeg_path,
            )
            audio_chunk_path = to_storage_path(data_dir, destination)

        chunk = Chunk(
            episode_id=episode.id,
            start_time=spec.start_time,
            end_time=spec.end_time,
            audio_chunk_path=audio_chunk_path,
            baseline_text=spec.baseline_text,
            corrected_text=None,
            baseline_speaker=spec.baseline_speaker,
            corrected_speaker=None,
            review_status="unreviewed",
            notes=None,
        )
        chunks.append(chunk)
        chunk_specs.append((chunk, spec))

    db.add_all(chunks)
    db.flush()

    chunk_turns: list[ChunkTurn] = []
    for chunk, spec in chunk_specs:
        turn_specs = build_chunk_turn_specs(spec, speaker_turns)
        chunk_turns.extend(
            ChunkTurn(
                chunk_id=chunk.id,
                start_time=turn.start_time,
                end_time=turn.end_time,
                sort_order=sort_order,
                baseline_text=turn.baseline_text,
                corrected_text=None,
                baseline_speaker=turn.baseline_speaker,
                corrected_speaker=None,
                review_status="unreviewed",
                notes=None,
                manual_split=False,
                split_source_turn_id=None,
                split_source_text=None,
                source_segment_id=turn.source_segment_id,
                source_speaker_turn_id=turn.source_speaker_turn_id,
            )
            for sort_order, turn in enumerate(turn_specs, start=1)
        )

    db.add_all(chunk_turns)
    db.flush()
    return ChunkingResult(chunks=chunks)


def generate_missing_chunk_turns(
    *,
    db: Session,
    episode: Episode,
) -> ChunkTurnBackfillResult:
    chunks = list(
        db.scalars(
            select(Chunk)
            .where(Chunk.episode_id == episode.id)
            .order_by(Chunk.start_time.asc(), Chunk.id.asc())
        ).all()
    )
    if not chunks:
        raise ChunkingError("Generate chunks before generating chunk turn splits")

    chunk_ids = [chunk.id for chunk in chunks]
    chunk_ids_with_turns = set(
        db.scalars(
            select(ChunkTurn.chunk_id).where(ChunkTurn.chunk_id.in_(chunk_ids))
        ).all()
    )

    segments = list(
        db.scalars(
            select(Segment)
            .where(Segment.episode_id == episode.id)
            .order_by(Segment.start_time.asc(), Segment.id.asc())
        ).all()
    )
    speaker_turns = list(
        db.scalars(
            select(SpeakerTurn)
            .where(SpeakerTurn.episode_id == episode.id)
            .order_by(SpeakerTurn.start_time.asc(), SpeakerTurn.end_time.asc())
        ).all()
    )

    created_turns: list[ChunkTurn] = []
    for chunk in chunks:
        if chunk.id in chunk_ids_with_turns:
            continue

        turn_specs = _turn_specs_for_existing_chunk(chunk, segments, speaker_turns)
        created_turns.extend(
            ChunkTurn(
                chunk_id=chunk.id,
                start_time=turn.start_time,
                end_time=turn.end_time,
                sort_order=sort_order,
                baseline_text=turn.baseline_text,
                corrected_text=(
                    chunk.corrected_text if len(turn_specs) == 1 else None
                ),
                baseline_speaker=turn.baseline_speaker,
                corrected_speaker=(
                    chunk.corrected_speaker if len(turn_specs) == 1 else None
                ),
                review_status=chunk.review_status,
                notes=chunk.notes if len(turn_specs) == 1 else None,
                manual_split=False,
                split_source_turn_id=None,
                split_source_text=None,
                source_segment_id=turn.source_segment_id,
                source_speaker_turn_id=turn.source_speaker_turn_id,
            )
            for sort_order, turn in enumerate(turn_specs, start=1)
        )

    db.add_all(created_turns)
    db.flush()
    return ChunkTurnBackfillResult(chunks=chunks, created_turns=len(created_turns))


def build_chunk_specs(
    segments: list[Segment],
    config: ChunkingConfig,
) -> list[ChunkSpec]:
    valid_segments = [
        segment
        for segment in segments
        if segment.end_time > segment.start_time and segment.baseline_text.strip()
    ]
    if not valid_segments:
        return []

    groups: list[list[Segment]] = []
    current: list[Segment] = []

    for segment in valid_segments:
        if current and _should_start_new_chunk(current, segment, config):
            groups.append(current)
            current = []
        current.append(segment)

    if current:
        groups.append(current)

    groups = _merge_short_final_group(groups, config)
    return [_group_to_chunk_spec(group) for group in groups]


def _should_start_new_chunk(
    current: list[Segment],
    next_segment: Segment,
    config: ChunkingConfig,
) -> bool:
    current_start = current[0].start_time
    current_end = current[-1].end_time
    current_duration = current_end - current_start
    duration_with_next = next_segment.end_time - current_start
    speaker_changed = next_segment.baseline_speaker != current[-1].baseline_speaker

    if duration_with_next > config.maximum_seconds and current_duration >= config.minimum_seconds:
        return True
    if speaker_changed and current_duration >= config.minimum_seconds:
        return True
    if current_duration >= config.target_seconds:
        return True
    return False


def _merge_short_final_group(
    groups: list[list[Segment]],
    config: ChunkingConfig,
) -> list[list[Segment]]:
    if len(groups) < 2:
        return groups

    final_group = groups[-1]
    final_duration = final_group[-1].end_time - final_group[0].start_time
    if final_duration >= config.minimum_seconds:
        return groups

    previous_group = groups[-2]
    if _group_speaker(previous_group) != _group_speaker(final_group):
        return groups

    merged_duration = final_group[-1].end_time - previous_group[0].start_time
    if merged_duration <= config.maximum_seconds:
        return [*groups[:-2], [*previous_group, *final_group]]

    return groups


def _group_to_chunk_spec(group: list[Segment]) -> ChunkSpec:
    speaker = _group_speaker(group)
    return ChunkSpec(
        start_time=group[0].start_time,
        end_time=group[-1].end_time,
        baseline_text=" ".join(
            segment.baseline_text.strip()
            for segment in group
            if segment.baseline_text.strip()
        ),
        baseline_speaker=speaker,
        segments=tuple(group),
    )


def build_chunk_turn_specs(
    chunk: ChunkSpec,
    speaker_turns: list[SpeakerTurn],
) -> list[ChunkTurnSpec]:
    word_specs = _build_word_timestamp_turn_specs(chunk, speaker_turns)
    if word_specs:
        return word_specs
    return _build_segment_turn_specs(chunk, speaker_turns)


def _turn_specs_for_existing_chunk(
    chunk: Chunk,
    segments: list[Segment],
    speaker_turns: list[SpeakerTurn],
) -> list[ChunkTurnSpec]:
    if _has_chunk_level_review(chunk):
        return [
            ChunkTurnSpec(
                start_time=chunk.start_time,
                end_time=chunk.end_time,
                baseline_text=chunk.baseline_text,
                baseline_speaker=chunk.baseline_speaker,
                source_segment_id=None,
                source_speaker_turn_id=None,
            )
        ]

    overlapping_segments = [
        segment
        for segment in segments
        if _overlap_seconds(
            chunk.start_time,
            chunk.end_time,
            segment.start_time,
            segment.end_time,
        )
        > 0
        and segment.baseline_text.strip()
    ]
    spec = ChunkSpec(
        start_time=chunk.start_time,
        end_time=chunk.end_time,
        baseline_text=chunk.baseline_text,
        baseline_speaker=chunk.baseline_speaker,
        segments=tuple(overlapping_segments),
    )
    turn_specs = build_chunk_turn_specs(spec, speaker_turns)
    if turn_specs:
        return turn_specs

    return [
        ChunkTurnSpec(
            start_time=chunk.start_time,
            end_time=chunk.end_time,
            baseline_text=chunk.baseline_text,
            baseline_speaker=chunk.baseline_speaker,
            source_segment_id=None,
            source_speaker_turn_id=None,
        )
    ]


def _has_chunk_level_review(chunk: Chunk) -> bool:
    return bool(
        chunk.corrected_text
        or chunk.corrected_speaker
        or chunk.notes
        or chunk.review_status != "unreviewed"
    )


def _has_review_work(chunk: Chunk) -> bool:
    if _has_chunk_level_review(chunk):
        return True
    return any(_has_turn_review_work(turn) for turn in chunk.turns)


def _has_turn_review_work(turn: ChunkTurn) -> bool:
    return bool(
        turn.corrected_text
        or turn.corrected_speaker
        or turn.notes
        or turn.manual_split
        or turn.review_status != "unreviewed"
    )


@dataclass(frozen=True)
class _WordSpec:
    start_time: float
    end_time: float
    text: str
    speaker_label: str
    source_segment_id: int | None
    source_speaker_turn_id: int | None


def _build_word_timestamp_turn_specs(
    chunk: ChunkSpec,
    speaker_turns: list[SpeakerTurn],
) -> list[ChunkTurnSpec]:
    words: list[_WordSpec] = []
    for segment in chunk.segments:
        for raw_word in segment.word_timestamps or []:
            text = str(raw_word.get("word", "")).strip()
            start_time = _timestamp_value(raw_word, "start_time", "start")
            end_time = _timestamp_value(raw_word, "end_time", "end")
            if not text or start_time is None or end_time is None:
                continue

            start_time = max(float(start_time), chunk.start_time)
            end_time = min(float(end_time), chunk.end_time)
            if end_time <= start_time:
                continue

            speaker_turn = _speaker_turn_for_interval(
                start_time,
                end_time,
                speaker_turns,
            )
            words.append(
                _WordSpec(
                    start_time=start_time,
                    end_time=end_time,
                    text=text,
                    speaker_label=(
                        speaker_turn.speaker_label
                        if speaker_turn is not None
                        else segment.baseline_speaker
                    ),
                    source_segment_id=segment.id,
                    source_speaker_turn_id=(
                        speaker_turn.id if speaker_turn is not None else None
                    ),
                )
            )

    if not words:
        return []

    turns: list[ChunkTurnSpec] = []
    current: list[_WordSpec] = []
    for word in words:
        if current and word.speaker_label != current[-1].speaker_label:
            turns.append(_words_to_turn_spec(current))
            current = []
        current.append(word)

    if current:
        turns.append(_words_to_turn_spec(current))
    return turns


def _words_to_turn_spec(words: list[_WordSpec]) -> ChunkTurnSpec:
    source_segment_ids = {word.source_segment_id for word in words}
    source_speaker_turn_ids = {word.source_speaker_turn_id for word in words}
    return ChunkTurnSpec(
        start_time=words[0].start_time,
        end_time=words[-1].end_time,
        baseline_text=_join_words(word.text for word in words),
        baseline_speaker=words[0].speaker_label,
        source_segment_id=(
            next(iter(source_segment_ids)) if len(source_segment_ids) == 1 else None
        ),
        source_speaker_turn_id=(
            next(iter(source_speaker_turn_ids))
            if len(source_speaker_turn_ids) == 1
            else None
        ),
    )


def _build_segment_turn_specs(
    chunk: ChunkSpec,
    speaker_turns: list[SpeakerTurn],
) -> list[ChunkTurnSpec]:
    turns: list[ChunkTurnSpec] = []
    for segment in chunk.segments:
        text = segment.baseline_text.strip()
        start_time = max(segment.start_time, chunk.start_time)
        end_time = min(segment.end_time, chunk.end_time)
        if not text or end_time <= start_time:
            continue

        speaker_turn = _speaker_turn_for_interval(
            start_time,
            end_time,
            speaker_turns,
        )
        turns.append(
            ChunkTurnSpec(
                start_time=start_time,
                end_time=end_time,
                baseline_text=text,
                baseline_speaker=(
                    speaker_turn.speaker_label
                    if speaker_turn is not None
                    else segment.baseline_speaker
                ),
                source_segment_id=segment.id,
                source_speaker_turn_id=(
                    speaker_turn.id if speaker_turn is not None else None
                ),
            )
        )
    return turns


def _speaker_turn_for_interval(
    start_time: float,
    end_time: float,
    speaker_turns: list[SpeakerTurn],
) -> SpeakerTurn | None:
    midpoint = (start_time + end_time) / 2
    for speaker_turn in speaker_turns:
        if speaker_turn.start_time <= midpoint <= speaker_turn.end_time:
            return speaker_turn

    best_turn = None
    best_overlap = 0.0
    for speaker_turn in speaker_turns:
        overlap = min(end_time, speaker_turn.end_time) - max(
            start_time,
            speaker_turn.start_time,
        )
        if overlap > best_overlap:
            best_overlap = overlap
            best_turn = speaker_turn
    return best_turn


def _overlap_seconds(
    start_time: float,
    end_time: float,
    other_start_time: float,
    other_end_time: float,
) -> float:
    return max(0.0, min(end_time, other_end_time) - max(start_time, other_start_time))


def _timestamp_value(
    raw_word: dict[str, object],
    preferred_key: str,
    fallback_key: str,
) -> float | None:
    for key in (preferred_key, fallback_key):
        value = raw_word.get(key)
        if value is None:
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
    return None


def _join_words(words: object) -> str:
    return " ".join(str(word).strip() for word in words if str(word).strip())


def _group_speaker(group: list[Segment]) -> str:
    speakers = {
        segment.baseline_speaker
        for segment in group
        if segment.baseline_speaker.strip()
    }
    return next(iter(speakers)) if len(speakers) == 1 else "Mixed"


def _audio_chunk_path(data_dir: Path, episode_id: int, chunk_index: int) -> Path:
    return data_dir / "chunks" / str(episode_id) / f"{chunk_index:04d}.wav"


def _write_audio_chunk(
    *,
    source_path: Path,
    destination_path: Path,
    start_time: float,
    end_time: float,
    ffmpeg_path: str,
) -> None:
    ensure_audio_tool(ffmpeg_path, "ffmpeg")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.001, end_time - start_time)
    command = [
        ffmpeg_path,
        "-y",
        "-ss",
        f"{start_time:.3f}",
        "-t",
        f"{duration:.3f}",
        "-i",
        str(source_path),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-sample_fmt",
        "s16",
        str(destination_path),
    ]
    try:
        process = subprocess.run(
            command,
            capture_output=True,
            check=False,
            text=True,
        )
    except FileNotFoundError as exc:
        raise ChunkingError(
            f"ffmpeg was not found at '{ffmpeg_path}'. Add ffmpeg to PATH or set FFMPEG_PATH."
        ) from exc

    if process.returncode != 0:
        message = process.stderr.strip() or process.stdout.strip()
        raise ChunkingError(f"ffmpeg failed while writing audio chunk: {message}")
