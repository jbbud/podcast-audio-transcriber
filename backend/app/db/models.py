from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class Episode(TimestampMixin, Base):
    __tablename__ = "episodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rss_feed_url: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    rss_guid: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    episode_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    enclosure_url: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    enclosure_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    enclosure_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    local_audio_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_audio_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(64), default="discovered", nullable=False)
    split: Mapped[str] = mapped_column(String(32), default="unset", nullable=False)
    speaker_label_map: Mapped[dict[str, str] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    jobs: Mapped[list["Job"]] = relationship(back_populates="episode")
    transcripts: Mapped[list["Transcript"]] = relationship(back_populates="episode")
    segments: Mapped[list["Segment"]] = relationship(back_populates="episode")
    speaker_turns: Mapped[list["SpeakerTurn"]] = relationship(back_populates="episode")
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="episode")

    __table_args__ = (
        Index("ix_episodes_guid_or_enclosure", "rss_guid", "enclosure_url"),
    )


class Job(TimestampMixin, Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    episode_id: Mapped[int | None] = mapped_column(
        ForeignKey("episodes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    progress: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    episode: Mapped[Episode | None] = relationship(back_populates="jobs")


class Transcript(TimestampMixin, Base):
    __tablename__ = "transcripts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    episode_id: Mapped[int] = mapped_column(
        ForeignKey("episodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    episode: Mapped[Episode] = relationship(back_populates="transcripts")


class Segment(TimestampMixin, Base):
    __tablename__ = "segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    episode_id: Mapped[int] = mapped_column(
        ForeignKey("episodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_text: Mapped[str] = mapped_column(Text, nullable=False)
    baseline_speaker: Mapped[str] = mapped_column(
        String(64),
        default="Unknown",
        nullable=False,
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    word_timestamps: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    episode: Mapped[Episode] = relationship(back_populates="segments")


class SpeakerTurn(TimestampMixin, Base):
    __tablename__ = "speaker_turns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    episode_id: Mapped[int] = mapped_column(
        ForeignKey("episodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    speaker_label: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="diarization", nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)

    episode: Mapped[Episode] = relationship(back_populates="speaker_turns")

    __table_args__ = (
        Index("ix_speaker_turns_episode_time", "episode_id", "start_time", "end_time"),
    )


class Chunk(TimestampMixin, Base):
    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    episode_id: Mapped[int] = mapped_column(
        ForeignKey("episodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    audio_chunk_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    baseline_text: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    baseline_speaker: Mapped[str] = mapped_column(
        String(64),
        default="Unknown",
        nullable=False,
    )
    corrected_speaker: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(64),
        default="unreviewed",
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    episode: Mapped[Episode] = relationship(back_populates="chunks")
    turns: Mapped[list["ChunkTurn"]] = relationship(
        back_populates="chunk",
        cascade="all, delete-orphan",
        order_by="ChunkTurn.sort_order",
    )


class ChunkTurn(TimestampMixin, Base):
    __tablename__ = "chunk_turns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chunk_id: Mapped[int] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    baseline_text: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    baseline_speaker: Mapped[str] = mapped_column(
        String(64),
        default="Unknown",
        nullable=False,
    )
    corrected_speaker: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(64),
        default="unreviewed",
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    manual_split: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    split_source_turn_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    split_source_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_segment_id: Mapped[int | None] = mapped_column(
        ForeignKey("segments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_speaker_turn_id: Mapped[int | None] = mapped_column(
        ForeignKey("speaker_turns.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    chunk: Mapped[Chunk] = relationship(back_populates="turns")

    __table_args__ = (
        Index("ix_chunk_turns_chunk_order", "chunk_id", "sort_order"),
    )


class Speaker(TimestampMixin, Base):
    __tablename__ = "speakers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    voiceprint_path: Mapped[str | None] = mapped_column(Text, nullable=True)


class Evaluation(TimestampMixin, Base):
    __tablename__ = "evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dataset_split: Mapped[str] = mapped_column(String(32), nullable=False)
    wer: Mapped[float | None] = mapped_column(Float, nullable=True)
    cer: Mapped[float | None] = mapped_column(Float, nullable=True)
    mer: Mapped[float | None] = mapped_column(Float, nullable=True)
    wil: Mapped[float | None] = mapped_column(Float, nullable=True)
    num_words: Mapped[int | None] = mapped_column(Integer, nullable=True)
    num_chunks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    details_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class TrainingRun(TimestampMixin, Base):
    __tablename__ = "training_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_type: Mapped[str] = mapped_column(
        String(64),
        default="whisper_finetune",
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), default="planned", nullable=False)
    base_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    base_model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    dataset_export_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_chunks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reviewed_duration_seconds: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )
    output_model_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    config_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    metrics_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
