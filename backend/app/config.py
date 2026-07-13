from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Podcast Audio Transcriber"
    api_prefix: str = "/api"
    rss_feed_url: str = "https://anchor.fm/s/1d3661a0/podcast/rss"
    excluded_rss_guids: str = (
        "95353d46-cca1-4495-9f3b-77dc837e3445,"
        "c56d1396-a366-40c6-bc23-4f220f3a4e24,"
        "a2dded14-da7f-46b5-9b91-0786b942b108,"
        "7fa8186b-665b-4d3f-8c76-bed5c0545226,"
        "9ddf639a-ed89-43f6-9151-a26db8b5face,"
        "843575d8-ce6d-4ff3-bf92-01450ec72f1d,"
        "7b4508d7-0b2f-48d6-b537-918ba94f8aa6"
    )
    database_url: str = (
        "postgresql+psycopg://transcriber:transcriber@localhost:5432/"
        "podcast_transcriber"
    )
    redis_url: str = "redis://localhost:6379/0"
    job_queue_backend: str = "background"
    job_queue_name: str = "episode_jobs"
    job_timeout_seconds: int = 7200
    frontend_origin: str = "http://localhost:3000"
    data_dir: Path = Path("./data")
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"

    transcription_provider: str = "api"
    transcription_api_provider: str = "openai"
    transcription_model: str = ""
    transcription_api_key: str = Field(default="", repr=False)
    local_whisper_model: str = "small.en"
    local_whisper_device: str = "cpu"
    local_whisper_compute_type: str = "int8"
    local_whisper_word_timestamps: bool = True
    local_whisper_vad_filter: bool = True
    local_whisper_download_root: Path = Path("./data/models/whisper")

    diarization_enabled: bool = False
    diarization_provider: str = "none"
    hf_token: str = Field(default="", repr=False)
    pyannote_model: str = "pyannote/speaker-diarization-community-1"
    pyannote_device: str = "cpu"
    pyannote_min_speakers: int | None = 2
    pyannote_max_speakers: int | None = 2
    pyannote_cache_dir: Path = Path("./data/models/pyannote")
    pyannote_metrics_enabled: bool = False
    hf_hub_disable_xet: bool = True
    hf_hub_download_timeout: int = 60

    chunk_minimum_seconds: float = 10.0
    chunk_target_seconds: float = 25.0
    chunk_maximum_seconds: float = 35.0
    chunk_write_audio: bool = True

    @model_validator(mode="after")
    def resolve_paths(self) -> "Settings":
        if not self.data_dir.is_absolute():
            self.data_dir = (PROJECT_ROOT / self.data_dir).resolve()
        if not self.local_whisper_download_root.is_absolute():
            self.local_whisper_download_root = (
                PROJECT_ROOT / self.local_whisper_download_root
            ).resolve()
        if not self.pyannote_cache_dir.is_absolute():
            self.pyannote_cache_dir = (
                PROJECT_ROOT / self.pyannote_cache_dir
            ).resolve()
        return self

    @property
    def excluded_rss_guid_set(self) -> set[str]:
        return {
            guid.strip()
            for guid in self.excluded_rss_guids.split(",")
            if guid.strip()
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
