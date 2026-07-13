from datetime import datetime

from pydantic import BaseModel, ConfigDict


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_type: str
    episode_id: int | None
    status: str
    progress: float
    error_message: str | None
    created_at: datetime
    updated_at: datetime
