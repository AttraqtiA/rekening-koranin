from datetime import datetime

from pydantic import BaseModel

from app.models.job import JobStatus


class JobCreated(BaseModel):
    id: str
    status: JobStatus


class JobRead(BaseModel):
    id: str
    original_filename: str
    status: JobStatus
    page_count: int
    row_count: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

