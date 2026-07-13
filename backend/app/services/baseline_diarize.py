import os
import warnings
import wave
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Episode, Segment, SpeakerTurn
from app.services.audio_tools import resolve_storage_path, to_storage_path


class BaselineDiarizationError(RuntimeError):
    pass


@dataclass(frozen=True)
class DiarizationTurn:
    start_time: float
    end_time: float
    speaker_label: str
    confidence: float | None
    provider: str
    model_name: str


@dataclass(frozen=True)
class ProviderDiarizationResult:
    turns: list[DiarizationTurn]


@dataclass(frozen=True)
class BaselineDiarizationResult:
    speaker_turns: list[SpeakerTurn]
    segments: list[Segment]
    rttm_path: str
    updated_segments: int


class DiarizationProvider(Protocol):
    provider: str
    model_name: str

    def diarize(self, audio_path: Path) -> ProviderDiarizationResult:
        """Return timestamped speaker turns for one normalized audio file."""


class PyannoteDiarizationProvider:
    provider = "pyannote"

    def __init__(
        self,
        *,
        model_name: str,
        hf_token: str,
        device: str,
        min_speakers: int | None,
        max_speakers: int | None,
        cache_dir: Path,
        metrics_enabled: bool,
        disable_xet: bool,
        download_timeout: int,
    ) -> None:
        self.model_name = model_name
        self.hf_token = hf_token
        self.device = device
        self.min_speakers = min_speakers
        self.max_speakers = max_speakers
        self.cache_dir = cache_dir
        self.metrics_enabled = metrics_enabled
        self.disable_xet = disable_xet
        self.download_timeout = download_timeout

    def diarize(self, audio_path: Path) -> ProviderDiarizationResult:
        pipeline = _load_pyannote_pipeline(
            self.model_name,
            self.hf_token,
            self.device,
            str(self.cache_dir),
            self.metrics_enabled,
            self.disable_xet,
            self.download_timeout,
        )

        options: dict[str, int] = {}
        if self.min_speakers and self.max_speakers and self.min_speakers == self.max_speakers:
            options["num_speakers"] = self.min_speakers
        else:
            if self.min_speakers:
                options["min_speakers"] = self.min_speakers
            if self.max_speakers:
                options["max_speakers"] = self.max_speakers

        try:
            output = pipeline(_load_waveform_input(audio_path), **options)
        except Exception as exc:  # pragma: no cover - depends on local model/runtime
            raise BaselineDiarizationError(f"pyannote diarization failed: {exc}") from exc

        annotation = (
            getattr(output, "exclusive_speaker_diarization", None)
            or getattr(output, "speaker_diarization", None)
            or output
        )
        turns = _annotation_to_turns(
            annotation=annotation,
            provider=self.provider,
            model_name=self.model_name,
        )
        return ProviderDiarizationResult(turns=turns)


def create_diarization_provider(settings: Settings) -> DiarizationProvider:
    if not settings.diarization_enabled:
        raise ValueError("Diarization is disabled. Set DIARIZATION_ENABLED=true.")

    provider = settings.diarization_provider.strip().lower()
    if provider != "pyannote":
        raise ValueError(
            "Unsupported diarization provider. Set DIARIZATION_PROVIDER=pyannote."
        )

    if not settings.hf_token:
        raise ValueError("Set HF_TOKEN to a Hugging Face token with pyannote read access.")

    return PyannoteDiarizationProvider(
        model_name=settings.pyannote_model,
        hf_token=settings.hf_token,
        device=settings.pyannote_device,
        min_speakers=settings.pyannote_min_speakers,
        max_speakers=settings.pyannote_max_speakers,
        cache_dir=settings.pyannote_cache_dir,
        metrics_enabled=settings.pyannote_metrics_enabled,
        disable_xet=settings.hf_hub_disable_xet,
        download_timeout=settings.hf_hub_download_timeout,
    )


def run_baseline_diarization(
    *,
    db: Session,
    episode: Episode,
    data_dir: Path,
    provider: DiarizationProvider,
) -> BaselineDiarizationResult:
    if not episode.normalized_audio_path:
        raise BaselineDiarizationError("Normalize audio before diarization")

    audio_path = resolve_storage_path(data_dir, episode.normalized_audio_path)
    if not audio_path.exists():
        raise BaselineDiarizationError(f"Normalized audio file does not exist: {audio_path}")

    provider_result = provider.diarize(audio_path)
    if not provider_result.turns:
        raise BaselineDiarizationError("Diarization produced no speaker turns")

    diarization_dir = data_dir / "diarization"
    diarization_dir.mkdir(parents=True, exist_ok=True)
    rttm_path = diarization_dir / f"{episode.id}.rttm"
    rttm_path.write_text(
        _to_rttm(episode_id=episode.id, turns=provider_result.turns),
        encoding="utf-8",
    )

    db.execute(
        delete(SpeakerTurn).where(
            SpeakerTurn.episode_id == episode.id,
            SpeakerTurn.provider == provider.provider,
            SpeakerTurn.model_name == provider.model_name,
        )
    )

    speaker_turns = [
        SpeakerTurn(
            episode_id=episode.id,
            start_time=turn.start_time,
            end_time=turn.end_time,
            speaker_label=turn.speaker_label,
            confidence=turn.confidence,
            source="diarization",
            provider=turn.provider,
            model_name=turn.model_name,
        )
        for turn in provider_result.turns
    ]
    db.add_all(speaker_turns)

    segments = list(
        db.scalars(
            select(Segment)
            .where(Segment.episode_id == episode.id)
            .order_by(Segment.start_time.asc(), Segment.id.asc())
        ).all()
    )
    updated_segments = _apply_speaker_turns_to_segments(segments, provider_result.turns)
    db.flush()

    return BaselineDiarizationResult(
        speaker_turns=speaker_turns,
        segments=segments,
        rttm_path=to_storage_path(data_dir, rttm_path),
        updated_segments=updated_segments,
    )


def default_speaker_label(enabled: bool) -> str:
    return "SPEAKER_00" if enabled else "Unknown"


@lru_cache
def _load_pyannote_pipeline(
    model_name: str,
    hf_token: str,
    device: str,
    cache_dir: str,
    metrics_enabled: bool,
    disable_xet: bool,
    download_timeout: int,
):
    cache_path = Path(cache_dir)
    cache_path.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(cache_path))
    os.environ.setdefault("HF_HUB_CACHE", str(cache_path / "hub"))
    os.environ.setdefault("HF_XET_CACHE", str(cache_path / "xet"))
    os.environ["HF_HUB_DISABLE_XET"] = "1" if disable_xet else "0"
    os.environ["HF_HUB_DOWNLOAD_TIMEOUT"] = str(download_timeout)
    os.environ.setdefault("MPLCONFIGDIR", str(cache_path / "matplotlib"))
    Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)
    os.environ["PYANNOTE_METRICS_ENABLED"] = "1" if metrics_enabled else "0"

    try:
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=r"\s*torchcodec is not installed correctly.*",
                category=UserWarning,
            )
            from pyannote.audio import Pipeline
    except ImportError as exc:  # pragma: no cover - depends on optional dependency
        raise BaselineDiarizationError(
            "pyannote.audio is not installed in the backend environment. "
            "Run pip install -r backend/requirements.txt."
        ) from exc

    try:
        pipeline = Pipeline.from_pretrained(model_name, token=hf_token)
    except TypeError:
        pipeline = Pipeline.from_pretrained(model_name, use_auth_token=hf_token)
    except Exception as exc:  # pragma: no cover - depends on HF/network/token
        raise BaselineDiarizationError(
            "Could not load pyannote pipeline. Confirm HF_TOKEN has read access "
            f"to {model_name} and that the model terms were accepted."
        ) from exc

    if device:
        try:
            import torch

            pipeline.to(torch.device(device))
        except Exception as exc:  # pragma: no cover - depends on local torch/device
            raise BaselineDiarizationError(
                f"Could not move pyannote pipeline to device '{device}': {exc}"
            ) from exc

    return pipeline


def _annotation_to_turns(
    *,
    annotation,
    provider: str,
    model_name: str,
) -> list[DiarizationTurn]:
    turns: list[DiarizationTurn] = []

    if hasattr(annotation, "itertracks"):
        iterator = annotation.itertracks(yield_label=True)
        for turn, _, speaker in iterator:
            _append_turn(turns, turn, str(speaker), provider, model_name)
    else:
        for item in annotation:
            if len(item) == 2:
                turn, speaker = item
            elif len(item) == 3:
                turn, _, speaker = item
            else:
                continue
            _append_turn(turns, turn, str(speaker), provider, model_name)

    return sorted(turns, key=lambda turn: (turn.start_time, turn.end_time))


def _append_turn(
    turns: list[DiarizationTurn],
    turn,
    speaker_label: str,
    provider: str,
    model_name: str,
) -> None:
    start_time = float(turn.start)
    end_time = float(turn.end)
    if end_time <= start_time:
        return

    turns.append(
        DiarizationTurn(
            start_time=start_time,
            end_time=end_time,
            speaker_label=speaker_label,
            confidence=None,
            provider=provider,
            model_name=model_name,
        )
    )


def _load_waveform_input(audio_path: Path) -> dict[str, object]:
    try:
        import numpy as np
        import torch
    except ImportError as exc:  # pragma: no cover - pyannote requires these
        raise BaselineDiarizationError(
            "numpy and torch are required for pyannote diarization."
        ) from exc

    try:
        with wave.open(str(audio_path), "rb") as wav_file:
            channels = wav_file.getnchannels()
            sample_width = wav_file.getsampwidth()
            sample_rate = wav_file.getframerate()
            frames = wav_file.readframes(wav_file.getnframes())
    except wave.Error as exc:
        raise BaselineDiarizationError(f"Could not read normalized WAV file: {exc}") from exc

    if channels <= 0:
        raise BaselineDiarizationError("Normalized WAV file has no audio channels")

    if sample_width == 1:
        samples = np.frombuffer(frames, dtype=np.uint8).astype(np.float32)
        samples = (samples - 128.0) / 128.0
    elif sample_width == 2:
        samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    elif sample_width == 4:
        samples = np.frombuffer(frames, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise BaselineDiarizationError(
            f"Unsupported WAV sample width for diarization: {sample_width} bytes"
        )

    if samples.size % channels != 0:
        raise BaselineDiarizationError("Normalized WAV file has incomplete audio frames")

    waveform = samples.reshape(-1, channels).T
    if channels > 1:
        waveform = waveform.mean(axis=0, keepdims=True)

    return {
        "waveform": torch.from_numpy(waveform.copy()),
        "sample_rate": sample_rate,
    }


def _apply_speaker_turns_to_segments(
    segments: list[Segment],
    turns: list[DiarizationTurn],
) -> int:
    updated = 0
    for segment in segments:
        speaker_label = _speaker_for_segment(segment, turns)
        if segment.baseline_speaker != speaker_label:
            segment.baseline_speaker = speaker_label
            updated += 1
    return updated


def _speaker_for_segment(segment: Segment, turns: list[DiarizationTurn]) -> str:
    midpoint = (segment.start_time + segment.end_time) / 2
    for turn in turns:
        if turn.start_time <= midpoint <= turn.end_time:
            return turn.speaker_label

    best_label = "Unknown"
    best_overlap = 0.0
    for turn in turns:
        overlap = min(segment.end_time, turn.end_time) - max(
            segment.start_time,
            turn.start_time,
        )
        if overlap > best_overlap:
            best_overlap = overlap
            best_label = turn.speaker_label

    return best_label


def _to_rttm(*, episode_id: int, turns: list[DiarizationTurn]) -> str:
    lines = []
    for turn in turns:
        duration = max(0.0, turn.end_time - turn.start_time)
        lines.append(
            "SPEAKER "
            f"episode_{episode_id} 1 {turn.start_time:.3f} {duration:.3f} "
            f"<NA> <NA> {turn.speaker_label} <NA> <NA>"
        )
    return "\n".join(lines) + "\n"
