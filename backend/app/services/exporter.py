import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Chunk, Episode

EXPORT_SPLITS = ("train", "validation", "test")
EXPORTABLE_REVIEW_STATUSES = ("reviewed",)


class DatasetExportError(RuntimeError):
    pass


@dataclass(frozen=True)
class ExportSplitSummary:
    split: str
    count: int
    duration_seconds: float
    path: str


@dataclass(frozen=True)
class DatasetExportResult:
    export_id: str
    generated_at: datetime
    output_dir: str
    total_count: int
    total_duration_seconds: float
    splits: list[ExportSplitSummary]
    preview: list[dict[str, Any]]
    manifest_path: str


def dataset_export_path(data_dir: Path, split: str, export_id: str) -> Path:
    return data_dir / "exports" / export_id / f"{split}.jsonl"


def latest_dataset_manifest_path(data_dir: Path) -> Path:
    return data_dir / "exports" / "manifest.json"


def dataset_manifest_path(data_dir: Path, export_id: str) -> Path:
    return data_dir / "exports" / export_id / "manifest.json"


def export_reviewed_dataset(
    *,
    db: Session,
    data_dir: Path,
    preview_limit: int = 20,
) -> DatasetExportResult:
    generated_at = datetime.now(timezone.utc)
    export_id = generated_at.strftime("dataset_%Y%m%dT%H%M%S%fZ")
    export_dir = data_dir / "exports" / export_id
    export_dir.mkdir(parents=True, exist_ok=True)

    chunks = _load_exportable_chunks(db)
    records_by_split = _records_by_split(chunks)

    split_summaries: list[ExportSplitSummary] = []
    preview: list[dict[str, Any]] = []
    for split in EXPORT_SPLITS:
        records = records_by_split[split]
        output_path = dataset_export_path(data_dir, split, export_id)
        _write_jsonl(output_path, records)
        split_summaries.append(
            ExportSplitSummary(
                split=split,
                count=len(records),
                duration_seconds=sum(record["duration_seconds"] for record in records),
                path=_storage_path(data_dir, output_path),
            )
        )
        if len(preview) < preview_limit:
            preview.extend(records[: preview_limit - len(preview)])

    result = DatasetExportResult(
        export_id=export_id,
        generated_at=generated_at,
        output_dir=_storage_path(data_dir, export_dir),
        total_count=sum(summary.count for summary in split_summaries),
        total_duration_seconds=sum(
            summary.duration_seconds for summary in split_summaries
        ),
        splits=split_summaries,
        preview=preview,
        manifest_path=_storage_path(data_dir, dataset_manifest_path(data_dir, export_id)),
    )
    _write_manifest(data_dir, result)
    return result


def get_latest_dataset_export(data_dir: Path) -> DatasetExportResult | None:
    manifest_path = latest_dataset_manifest_path(data_dir)
    if not manifest_path.exists():
        return None

    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return DatasetExportResult(
        export_id=data["export_id"],
        generated_at=datetime.fromisoformat(data["generated_at"]),
        output_dir=data["output_dir"],
        total_count=data["total_count"],
        total_duration_seconds=data["total_duration_seconds"],
        splits=[
            ExportSplitSummary(
                split=item["split"],
                count=item["count"],
                duration_seconds=item["duration_seconds"],
                path=item["path"],
            )
            for item in data["splits"]
        ],
        preview=data.get("preview", []),
        manifest_path=data["manifest_path"],
    )


def _load_exportable_chunks(db: Session) -> list[Chunk]:
    statement = (
        select(Chunk)
        .join(Chunk.episode)
        .options(selectinload(Chunk.episode), selectinload(Chunk.turns))
        .where(Episode.split.in_(EXPORT_SPLITS))
        .where(Chunk.review_status.in_(EXPORTABLE_REVIEW_STATUSES))
        .order_by(Episode.split.asc(), Episode.published_at.asc(), Chunk.start_time.asc())
    )
    return [
        chunk
        for chunk in db.scalars(statement).all()
        if _chunk_turns_are_exportable(chunk)
    ]


def _records_by_split(chunks: list[Chunk]) -> dict[str, list[dict[str, Any]]]:
    records: dict[str, list[dict[str, Any]]] = {split: [] for split in EXPORT_SPLITS}
    for chunk in chunks:
        split = chunk.episode.split
        if split in records:
            records[split].append(_chunk_to_record(chunk))
    return records


def _chunk_to_record(chunk: Chunk) -> dict[str, Any]:
    episode = chunk.episode
    turns = sorted(chunk.turns, key=lambda turn: turn.sort_order)
    export_turns = [_turn_to_record(turn, episode) for turn in turns]
    text = _chunk_text(chunk, export_turns)

    return {
        "id": f"episode_{episode.id}_chunk_{chunk.id}",
        "episode_id": episode.id,
        "chunk_id": chunk.id,
        "split": episode.split,
        "audio_path": chunk.audio_chunk_path,
        "start_time": chunk.start_time,
        "end_time": chunk.end_time,
        "duration_seconds": max(0.0, chunk.end_time - chunk.start_time),
        "speaker": _map_speaker(
            episode,
            chunk.corrected_speaker or chunk.baseline_speaker,
        ),
        "text": text,
        "speaker_turns": export_turns,
        "speaker_text": _speaker_text(export_turns, text),
        "review_status": chunk.review_status,
        "chunk_updated_at": chunk.updated_at.isoformat(),
        "episode": {
            "title": episode.title,
            "rss_guid": episode.rss_guid,
            "published_at": (
                episode.published_at.isoformat() if episode.published_at else None
            ),
        },
    }


def _turn_to_record(turn, episode: Episode) -> dict[str, Any]:
    text = turn.corrected_text or turn.baseline_text
    speaker = _map_speaker(episode, turn.corrected_speaker or turn.baseline_speaker)
    return {
        "id": turn.id,
        "start_time": turn.start_time,
        "end_time": turn.end_time,
        "speaker": speaker,
        "text": text,
        "baseline_text": turn.baseline_text,
        "baseline_speaker": turn.baseline_speaker,
        "review_status": turn.review_status,
        "manual_split": turn.manual_split,
        "split_source_turn_id": turn.split_source_turn_id,
        "split_source_text": turn.split_source_text,
    }


def _chunk_text(chunk: Chunk, turns: list[dict[str, Any]]) -> str:
    if chunk.corrected_text:
        return chunk.corrected_text
    if turns:
        return " ".join(turn["text"].strip() for turn in turns if turn["text"].strip())
    return chunk.baseline_text


def _speaker_text(turns: list[dict[str, Any]], fallback_text: str) -> str:
    if not turns:
        return fallback_text
    return "\n".join(
        f"{turn['speaker']}: {turn['text']}".strip()
        for turn in turns
        if turn["text"].strip()
    )


def _map_speaker(episode: Episode, speaker: str) -> str:
    speaker_map = episode.speaker_label_map or {}
    return speaker_map.get(speaker, speaker)


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False) + "\n")


def _write_manifest(data_dir: Path, result: DatasetExportResult) -> None:
    manifest = {
        "export_id": result.export_id,
        "generated_at": result.generated_at.isoformat(),
        "output_dir": result.output_dir,
        "total_count": result.total_count,
        "total_duration_seconds": result.total_duration_seconds,
        "splits": [
            {
                "split": split.split,
                "count": split.count,
                "duration_seconds": split.duration_seconds,
                "path": split.path,
            }
            for split in result.splits
        ],
        "preview": result.preview,
        "manifest_path": result.manifest_path,
    }
    manifest_text = json.dumps(manifest, ensure_ascii=False, indent=2)
    versioned_manifest = dataset_manifest_path(data_dir, result.export_id)
    versioned_manifest.write_text(manifest_text, encoding="utf-8")
    latest_dataset_manifest_path(data_dir).write_text(manifest_text, encoding="utf-8")


def _chunk_turns_are_exportable(chunk: Chunk) -> bool:
    if not chunk.turns:
        return True
    return all(turn.review_status == "reviewed" for turn in chunk.turns)


def _storage_path(data_dir: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(data_dir.resolve()).as_posix()
    except ValueError:
        return path.as_posix()
