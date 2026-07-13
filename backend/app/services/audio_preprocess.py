import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.services.audio_tools import ensure_audio_tool, probe_audio_duration


class AudioPreprocessError(RuntimeError):
    pass


@dataclass(frozen=True)
class AudioNormalizeResult:
    audio_path: Path
    duration_seconds: float


def normalized_audio_path(data_dir: Path, episode_id: int) -> Path:
    return data_dir / "normalized_audio" / f"{episode_id}.wav"


def normalize_audio_file(
    *,
    episode_id: int,
    input_path: Path,
    data_dir: Path,
    ffmpeg_path: str = "ffmpeg",
    ffprobe_path: str = "ffprobe",
) -> AudioNormalizeResult:
    ensure_audio_tool(ffmpeg_path, "ffmpeg")
    ensure_audio_tool(ffprobe_path, "ffprobe")

    if not input_path.exists():
        raise AudioPreprocessError(f"Raw audio file does not exist: {input_path}")

    destination = normalized_audio_path(data_dir, episode_id)
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial_destination = destination.with_name(f"{destination.stem}.part.wav")

    command = [
        ffmpeg_path,
        "-y",
        "-i",
        str(input_path),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-sample_fmt",
        "s16",
        str(partial_destination),
    ]

    try:
        process = subprocess.run(
            command,
            capture_output=True,
            check=False,
            text=True,
        )
    except FileNotFoundError as exc:
        raise AudioPreprocessError(
            f"ffmpeg was not found at '{ffmpeg_path}'. Add ffmpeg to PATH "
            "or set FFMPEG_PATH."
        ) from exc

    if process.returncode != 0:
        partial_destination.unlink(missing_ok=True)
        message = process.stderr.strip() or process.stdout.strip()
        raise AudioPreprocessError(f"ffmpeg failed for {input_path}: {message}")

    partial_destination.replace(destination)
    probe = probe_audio_duration(destination, ffprobe_path=ffprobe_path)
    return AudioNormalizeResult(
        audio_path=destination,
        duration_seconds=probe.duration_seconds,
    )
