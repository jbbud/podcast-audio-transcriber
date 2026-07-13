from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.jobs import JobOut

EpisodeSplit = Literal["train", "validation", "test", "exclude", "unset"]


class EpisodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rss_feed_url: str
    rss_guid: str | None
    title: str
    description: str | None
    published_at: datetime | None
    episode_url: str | None
    enclosure_url: str
    enclosure_type: str | None
    enclosure_length: int | None
    local_audio_path: str | None
    normalized_audio_path: str | None
    duration_seconds: float | None
    status: str
    split: EpisodeSplit
    speaker_label_map: dict[str, str] | None
    created_at: datetime
    updated_at: datetime


class EpisodeSplitUpdate(BaseModel):
    split: EpisodeSplit


class EpisodeSpeakerMapUpdate(BaseModel):
    speaker_label_map: dict[str, str]


class IngestRssRequest(BaseModel):
    rss_feed_url: str | None = Field(default=None, min_length=1)


class IngestSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    feed_url: str
    parsed: int
    created: int
    updated: int
    skipped: int


class IngestRssResponse(BaseModel):
    job: JobOut
    summary: IngestSummary
    episodes: list[EpisodeOut]
