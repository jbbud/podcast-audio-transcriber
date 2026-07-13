import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


class AudioToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProbeResult:
    duration_seconds: float


def probe_audio_duration(audio_path: Path, ffprobe_path: str = "ffprobe") -> ProbeResult:
    ensure_audio_tool(ffprobe_path, "ffprobe")
    command = [
        ffprobe_path,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(audio_path),
    ]
    try:
        process = subprocess.run(
            command,
            capture_output=True,
            check=False,
            text=True,
        )
    except FileNotFoundError as exc:
        raise AudioToolError(
            f"ffprobe was not found at '{ffprobe_path}'. Add ffprobe to PATH "
            "or set FFPROBE_PATH."
        ) from exc

    if process.returncode != 0:
        message = process.stderr.strip() or process.stdout.strip()
        raise AudioToolError(f"ffprobe failed for {audio_path}: {message}")

    try:
        payload = json.loads(process.stdout)
        duration = float(payload["format"]["duration"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise AudioToolError(f"ffprobe did not return a valid duration for {audio_path}") from exc

    if duration <= 0:
        raise AudioToolError(f"ffprobe returned a non-positive duration for {audio_path}")

    return ProbeResult(duration_seconds=duration)


def ensure_audio_tool(tool_path: str, tool_name: str) -> None:
    configured_path = Path(tool_path)
    try:
        if configured_path.is_file():
            return
    except OSError:
        # Windows package-manager shims can be executable even when stat is denied.
        pass
    if shutil.which(tool_path):
        return
    raise AudioToolError(
        f"{tool_name} was not found at '{tool_path}'. Add {tool_name} to PATH "
        f"or set {tool_name.upper()}_PATH."
    )


def to_storage_path(data_dir: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(data_dir.parent.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def resolve_storage_path(data_dir: Path, stored_path: str) -> Path:
    path = Path(stored_path)
    if path.is_absolute():
        return path
    return data_dir.parent / path
