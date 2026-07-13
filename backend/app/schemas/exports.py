from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ExportSplitSummaryOut(BaseModel):
    split: str
    count: int
    duration_seconds: float
    path: str


class DatasetExportOut(BaseModel):
    export_id: str
    generated_at: datetime
    output_dir: str
    total_count: int
    total_duration_seconds: float
    splits: list[ExportSplitSummaryOut]
    preview: list[dict[str, Any]]
    manifest_path: str
