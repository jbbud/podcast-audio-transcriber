import posixpath
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx


from app.services.audio_tools import ensure_audio_tool, probe_audio_duration


class AudioDownloadError(RuntimeError):
    pass


@dataclass(frozen=True)
class AudioDownloadResult:
    audio_path: Path
    duration_seconds: float
    bytes_written: int


MIME_EXTENSION_MAP = {
    "audio/aac": ".aac",
    "audio/flac": ".flac",
    "audio/m4a": ".m4a",
    "audio/mp4": ".m4a",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
    "audio/wave": ".wav",
    "audio/x-m4a": ".m4a",
    "audio/x-wav": ".wav",
    "audio/webm": ".webm",
}

AUDIO_EXTENSIONS = {
    ".aac",
    ".flac",
    ".m4a",
    ".mp3",
    ".mp4",
    ".ogg",
    ".wav",
    ".webm",
}


def raw_audio_path(data_dir: Path, episode_id: int, extension: str) -> Path:
    return data_dir / "raw_audio" / f"{episode_id}.{extension.lstrip('.')}"


def infer_audio_extension(enclosure_url: str, enclosure_type: str | None) -> str:
    content_type = (enclosure_type or "").split(";", maxsplit=1)[0].strip().lower()
    if content_type in MIME_EXTENSION_MAP:
        return MIME_EXTENSION_MAP[content_type]

    parsed = urlparse(enclosure_url)
    decoded_path = unquote(parsed.path)
    suffix = Path(posixpath.basename(decoded_path)).suffix.lower()
    if suffix in AUDIO_EXTENSIONS:
        return suffix

    return ".audio"


def download_audio_file(
    *,
    episode_id: int,
    enclosure_url: str,
    enclosure_type: str | None,
    data_dir: Path,
    ffprobe_path: str = "ffprobe",
) -> AudioDownloadResult:
    ensure_audio_tool(ffprobe_path, "ffprobe")
    extension = infer_audio_extension(enclosure_url, enclosure_type)
    destination = raw_audio_path(data_dir, episode_id, extension)
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists() and destination.stat().st_size > 0:
        probe = probe_audio_duration(destination, ffprobe_path=ffprobe_path)
        return AudioDownloadResult(
            audio_path=destination,
            duration_seconds=probe.duration_seconds,
            bytes_written=destination.stat().st_size,
        )

    partial_destination = destination.with_name(f"{destination.name}.part")
    bytes_written = 0

    try:
        with httpx.Client(timeout=60.0, follow_redirects=True) as client:
            with client.stream("GET", enclosure_url) as response:
                response.raise_for_status()
                _validate_audio_response(response, enclosure_type)

                with partial_destination.open("wb") as output:
                    for chunk in response.iter_bytes():
                        if not chunk:
                            continue
                        output.write(chunk)
                        bytes_written += len(chunk)
    except httpx.HTTPError as exc:
        partial_destination.unlink(missing_ok=True)
        raise AudioDownloadError(f"Audio download failed: {exc}") from exc
    except OSError as exc:
        partial_destination.unlink(missing_ok=True)
        raise AudioDownloadError(f"Could not write audio file: {exc}") from exc

    if bytes_written <= 0:
        partial_destination.unlink(missing_ok=True)
        raise AudioDownloadError("Downloaded audio file was empty")

    partial_destination.replace(destination)
    probe = probe_audio_duration(destination, ffprobe_path=ffprobe_path)
    return AudioDownloadResult(
        audio_path=destination,
        duration_seconds=probe.duration_seconds,
        bytes_written=bytes_written,
    )


def _validate_audio_response(
    response: httpx.Response,
    expected_enclosure_type: str | None,
) -> None:
    header_type = response.headers.get("content-type", "")
    content_type = header_type.split(";", maxsplit=1)[0].strip().lower()
    expected_type = (expected_enclosure_type or "").split(";", maxsplit=1)[0].lower()

    if content_type.startswith("audio/"):
        return
    if content_type in {"application/octet-stream", "binary/octet-stream"}:
        return
    if expected_type.startswith("audio/") and not content_type:
        return
    if not content_type:
        return

    raise AudioDownloadError(f"Enclosure response was not audio: {content_type}")
