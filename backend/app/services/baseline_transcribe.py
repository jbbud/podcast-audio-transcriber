from dataclasses import asdict, dataclass
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.models import Episode, Segment, Transcript
from app.services.audio_tools import resolve_storage_path
from app.services.transcription import (
    TranscriptionProvider,
    TranscriptionSegment,
)


class BaselineTranscriptionError(RuntimeError):
    pass


@dataclass(frozen=True)
class BaselineTranscriptionResult:
    transcript: Transcript
    segments: list[Segment]


def run_baseline_transcription(
    *,
    db: Session,
    episode: Episode,
    data_dir: Path,
    provider: TranscriptionProvider,
) -> BaselineTranscriptionResult:
    if not episode.normalized_audio_path:
        raise BaselineTranscriptionError("Normalize audio before transcription")

    audio_path = resolve_storage_path(data_dir, episode.normalized_audio_path)
    if not audio_path.exists():
        raise BaselineTranscriptionError(f"Normalized audio file does not exist: {audio_path}")

    provider_segments = provider.transcribe(audio_path)
    if not provider_segments:
        raise BaselineTranscriptionError("Transcription produced no segments")

    db.execute(
        delete(Segment).where(
            Segment.episode_id == episode.id,
            Segment.provider == provider.provider,
            Segment.model_name == provider.model_name,
        )
    )

    transcript = Transcript(
        episode_id=episode.id,
        source="baseline",
        provider=provider.provider,
        model_name=provider.model_name,
        text=_join_segment_text(provider_segments),
    )
    db.add(transcript)

    segments = [
        _build_segment(episode.id, provider_segment)
        for provider_segment in provider_segments
    ]
    db.add_all(segments)
    db.flush()

    return BaselineTranscriptionResult(transcript=transcript, segments=segments)


def _build_segment(
    episode_id: int,
    provider_segment: TranscriptionSegment,
) -> Segment:
    return Segment(
        episode_id=episode_id,
        start_time=provider_segment.start_time,
        end_time=provider_segment.end_time,
        baseline_text=provider_segment.text,
        baseline_speaker="Unknown",
        confidence=provider_segment.confidence,
        needs_review=False,
        provider=provider_segment.provider,
        model_name=provider_segment.model_name,
        word_timestamps=[
            asdict(word) for word in provider_segment.word_timestamps or []
        ]
        or None,
    )


def _join_segment_text(segments: list[TranscriptionSegment]) -> str:
    return " ".join(segment.text.strip() for segment in segments if segment.text.strip())
