from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import httpx

from app.config import Settings


@dataclass(frozen=True)
class WordTimestamp:
    word: str
    start_time: float
    end_time: float
    confidence: float | None = None


@dataclass(frozen=True)
class TranscriptionSegment:
    start_time: float
    end_time: float
    text: str
    word_timestamps: list[WordTimestamp] | None
    confidence: float | None
    provider: str
    model_name: str


class TranscriptionProvider(Protocol):
    provider: str
    model_name: str

    def transcribe(self, audio_path: Path) -> list[TranscriptionSegment]:
        """Return timestamped transcript segments for one normalized audio file."""


class ApiTranscriptionProvider:
    def __init__(self, api_provider: str, model_name: str, api_key: str) -> None:
        self.provider = api_provider.strip().lower()
        self.model_name = model_name or "whisper-1"
        self.api_key = api_key

    def transcribe(self, audio_path: Path) -> list[TranscriptionSegment]:
        if self.provider != "openai":
            raise RuntimeError(
                "Unsupported API transcription provider. "
                "Set TRANSCRIPTION_API_PROVIDER=openai."
            )
        if not self.api_key:
            raise RuntimeError("Set TRANSCRIPTION_API_KEY before using API transcription.")

        try:
            with audio_path.open("rb") as audio_file:
                response = httpx.post(
                    "https://api.openai.com/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    files={"file": (audio_path.name, audio_file, "audio/wav")},
                    data=[
                        ("model", self.model_name),
                        ("response_format", "verbose_json"),
                        ("timestamp_granularities[]", "segment"),
                        ("timestamp_granularities[]", "word"),
                    ],
                    timeout=None,
                )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"OpenAI transcription failed with HTTP {exc.response.status_code}: "
                f"{exc.response.text}"
            ) from exc
        except httpx.HTTPError as exc:
            raise RuntimeError(f"OpenAI transcription failed: {exc}") from exc

        payload = response.json()
        return _openai_payload_to_segments(
            payload=payload,
            provider=self.provider,
            model_name=self.model_name,
        )


class FasterWhisperProvider:
    provider = "faster-whisper"

    def __init__(
        self,
        *,
        model_name: str,
        device: str,
        compute_type: str,
        download_root: Path,
        word_timestamps: bool,
        vad_filter: bool,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self.download_root = download_root
        self.word_timestamps = word_timestamps
        self.vad_filter = vad_filter

    def transcribe(self, audio_path: Path) -> list[TranscriptionSegment]:
        model = _load_faster_whisper_model(
            model_name=self.model_name,
            device=self.device,
            compute_type=self.compute_type,
            download_root=str(self.download_root),
        )

        segments, _ = model.transcribe(
            str(audio_path),
            beam_size=5,
            language="en",
            task="transcribe",
            word_timestamps=self.word_timestamps,
            vad_filter=self.vad_filter,
            condition_on_previous_text=False,
        )

        return [_to_transcription_segment(segment, self.model_name) for segment in segments]


def create_transcription_provider(settings: Settings) -> TranscriptionProvider:
    provider = settings.transcription_provider.strip().lower()

    if provider == "faster-whisper":
        return FasterWhisperProvider(
            model_name=settings.local_whisper_model,
            device=settings.local_whisper_device,
            compute_type=settings.local_whisper_compute_type,
            download_root=settings.local_whisper_download_root,
            word_timestamps=settings.local_whisper_word_timestamps,
            vad_filter=settings.local_whisper_vad_filter,
        )

    if provider == "api":
        return ApiTranscriptionProvider(
            api_provider=settings.transcription_api_provider,
            model_name=settings.transcription_model,
            api_key=settings.transcription_api_key,
        )

    raise ValueError(f"Unsupported transcription provider: {settings.transcription_provider}")


@lru_cache(maxsize=4)
def _load_faster_whisper_model(
    *,
    model_name: str,
    device: str,
    compute_type: str,
    download_root: str,
):
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed in the backend environment. "
            "Run: pip install -r backend/requirements.txt"
        ) from exc

    Path(download_root).mkdir(parents=True, exist_ok=True)
    return WhisperModel(
        model_name,
        device=device,
        compute_type=compute_type,
        download_root=download_root,
    )


def _to_transcription_segment(segment, model_name: str) -> TranscriptionSegment:
    words = _extract_word_timestamps(segment)
    return TranscriptionSegment(
        start_time=float(segment.start),
        end_time=float(segment.end),
        text=str(segment.text).strip(),
        word_timestamps=words,
        confidence=_segment_confidence(words),
        provider=FasterWhisperProvider.provider,
        model_name=model_name,
    )


def _openai_payload_to_segments(
    *,
    payload: dict,
    provider: str,
    model_name: str,
) -> list[TranscriptionSegment]:
    raw_segments = payload.get("segments") or []
    raw_words = payload.get("words") or []

    if raw_segments:
        return [
            TranscriptionSegment(
                start_time=float(segment.get("start", 0.0)),
                end_time=float(segment.get("end", 0.0)),
                text=str(segment.get("text", "")).strip(),
                word_timestamps=_words_for_segment(segment, raw_words),
                confidence=None,
                provider=provider,
                model_name=model_name,
            )
            for segment in raw_segments
            if str(segment.get("text", "")).strip()
        ]

    text = str(payload.get("text", "")).strip()
    if not text:
        return []

    words = _to_word_timestamps(raw_words)
    end_time = words[-1].end_time if words else 0.0
    return [
        TranscriptionSegment(
            start_time=0.0,
            end_time=end_time,
            text=text,
            word_timestamps=words or None,
            confidence=None,
            provider=provider,
            model_name=model_name,
        )
    ]


def _words_for_segment(
    segment: dict,
    raw_words: list[dict],
) -> list[WordTimestamp] | None:
    segment_words = segment.get("words")
    if segment_words:
        return _to_word_timestamps(segment_words)

    start_time = float(segment.get("start", 0.0))
    end_time = float(segment.get("end", 0.0))
    words = [
        word
        for word in _to_word_timestamps(raw_words)
        if start_time <= word.start_time and word.end_time <= end_time
    ]
    return words or None


def _to_word_timestamps(raw_words: list[dict]) -> list[WordTimestamp]:
    words: list[WordTimestamp] = []
    for raw_word in raw_words:
        word = str(raw_word.get("word", "")).strip()
        if not word:
            continue
        words.append(
            WordTimestamp(
                word=word,
                start_time=float(raw_word.get("start", 0.0)),
                end_time=float(raw_word.get("end", 0.0)),
                confidence=_safe_float(raw_word.get("probability")),
            )
        )
    return words


def _extract_word_timestamps(segment) -> list[WordTimestamp] | None:
    raw_words = getattr(segment, "words", None)
    if not raw_words:
        return None

    words: list[WordTimestamp] = []
    for word in raw_words:
        words.append(
            WordTimestamp(
                word=str(getattr(word, "word", "")).strip(),
                start_time=float(getattr(word, "start", 0.0)),
                end_time=float(getattr(word, "end", 0.0)),
                confidence=_safe_float(getattr(word, "probability", None)),
            )
        )
    return words


def _segment_confidence(words: list[WordTimestamp] | None) -> float | None:
    probabilities = [
        word.confidence for word in words or [] if word.confidence is not None
    ]
    if not probabilities:
        return None
    return sum(probabilities) / len(probabilities)


def _safe_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
