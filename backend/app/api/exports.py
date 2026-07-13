from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_db
from app.schemas.exports import DatasetExportOut
from app.services.exporter import (
    EXPORT_SPLITS,
    dataset_export_path,
    export_reviewed_dataset,
    get_latest_dataset_export,
)

router = APIRouter(tags=["exports"])


@router.post("/exports/dataset", response_model=DatasetExportOut)
def create_dataset_export(db: Session = Depends(get_db)) -> DatasetExportOut:
    settings = get_settings()
    return export_reviewed_dataset(db=db, data_dir=settings.data_dir)


@router.get("/exports/latest", response_model=DatasetExportOut | None)
def get_latest_export() -> DatasetExportOut | None:
    settings = get_settings()
    return get_latest_dataset_export(settings.data_dir)


@router.get("/exports/files/{split}")
def download_export_file(split: str) -> FileResponse:
    latest = get_latest_dataset_export(get_settings().data_dir)
    if latest is None:
        raise HTTPException(status_code=404, detail="Export file not found")
    return _download_export_file(latest.export_id, split)


@router.get("/exports/files/{export_id}/{split}")
def download_versioned_export_file(export_id: str, split: str) -> FileResponse:
    return _download_export_file(export_id, split)


def _download_export_file(export_id: str, split: str) -> FileResponse:
    if split not in EXPORT_SPLITS:
        raise HTTPException(status_code=404, detail="Export split not found")

    settings = get_settings()
    path = dataset_export_path(settings.data_dir, split, export_id).resolve()
    export_root = (settings.data_dir / "exports").resolve()
    _ensure_export_path(path, export_root)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Export file not found")

    return FileResponse(
        path,
        media_type="application/x-ndjson",
        filename=path.name,
    )


def _ensure_export_path(path: Path, export_root: Path) -> None:
    try:
        path.relative_to(export_root)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Export file not found") from exc
