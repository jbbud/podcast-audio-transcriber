from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.episodes import EpisodeOut


class SegmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    episode_id: int
    start_time: float
    end_time: float
    baseline_text: str
    baseline_speaker: str
    confidence: float | None
    needs_review: bool
    provider: str
    model_name: str
    created_at: datetime
    updated_at: datetime


class TranscriptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    episode_id: int
    source: str
    provider: str | None
    model_name: str | None
    text: str
    created_at: datetime
    updated_at: datetime


class TranscribeEpisodeResponse(BaseModel):
    episode: EpisodeOut
    transcript: TranscriptOut
    segments: list[SegmentOut]


class SpeakerTurnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    episode_id: int
    start_time: float
    end_time: float
    speaker_label: str
    confidence: float | None
    source: str
    provider: str
    model_name: str
    created_at: datetime
    updated_at: datetime


class DiarizeEpisodeResponse(BaseModel):
    episode: EpisodeOut
    speaker_turns: list[SpeakerTurnOut]
    segments: list[SegmentOut]
    rttm_path: str
    updated_segments: int


class ChunkTurnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    chunk_id: int
    start_time: float
    end_time: float
    sort_order: int
    baseline_text: str
    corrected_text: str | None
    baseline_speaker: str
    corrected_speaker: str | None
    review_status: str
    notes: str | None
    manual_split: bool
    split_source_turn_id: int | None
    split_source_text: str | None
    source_segment_id: int | None
    source_speaker_turn_id: int | None
    created_at: datetime
    updated_at: datetime


class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    episode_id: int
    start_time: float
    end_time: float
    audio_chunk_path: str | None
    baseline_text: str
    corrected_text: str | None
    baseline_speaker: str
    corrected_speaker: str | None
    review_status: str
    notes: str | None
    turns: list[ChunkTurnOut] = []
    created_at: datetime
    updated_at: datetime


class GenerateChunksResponse(BaseModel):
    episode: EpisodeOut
    chunks: list[ChunkOut]


class GenerateChunkTurnsResponse(BaseModel):
    episode: EpisodeOut
    chunks: list[ChunkOut]
    created_turns: int


class ChunkUpdate(BaseModel):
    corrected_text: str | None = None
    corrected_speaker: str | None = None
    review_status: str | None = None
    notes: str | None = None
    replace_turns: bool = False
    turns: list["ChunkTurnUpdate"] | None = None

    @field_validator("review_status")
    @classmethod
    def validate_review_status(cls, value: str | None) -> str | None:
        if value is None:
            return value
        allowed = {"unreviewed", "reviewed", "needs_followup", "excluded"}
        if value not in allowed:
            raise ValueError(
                "review_status must be one of: unreviewed, reviewed, needs_followup, excluded"
            )
        return value

    @field_validator("corrected_text", "corrected_speaker", "notes")
    @classmethod
    def normalize_empty_strings(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        return value or None


class ChunkTurnUpdate(BaseModel):
    id: int | None = None
    start_time: float | None = None
    end_time: float | None = None
    sort_order: int | None = None
    baseline_text: str | None = None
    baseline_speaker: str | None = None
    corrected_text: str | None = None
    corrected_speaker: str | None = None
    review_status: str | None = None
    notes: str | None = None
    manual_split: bool | None = None
    split_source_turn_id: int | None = None
    split_source_text: str | None = None
    source_segment_id: int | None = None
    source_speaker_turn_id: int | None = None

    @field_validator("review_status")
    @classmethod
    def validate_review_status(cls, value: str | None) -> str | None:
        return ChunkUpdate.validate_review_status(value)

    @field_validator(
        "baseline_text",
        "baseline_speaker",
        "corrected_text",
        "corrected_speaker",
        "notes",
        "split_source_text",
    )
    @classmethod
    def normalize_empty_strings(cls, value: str | None) -> str | None:
        return ChunkUpdate.normalize_empty_strings(value)
