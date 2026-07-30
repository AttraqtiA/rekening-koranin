from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, status, Form
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.job import JobStatus, ProcessingJob
from app.schemas.jobs import JobCreated, JobRead
from app.services.storage import store_upload
from app.workers.tasks import process_document

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.post("", response_model=JobCreated, status_code=status.HTTP_202_ACCEPTED)
async def create_job(
    files: list[UploadFile], 
    db: Session = Depends(get_db)
) -> JobCreated:
    job = ProcessingJob(
        id=str(uuid4()),
        original_filename=f"{len(files)} files" if len(files) > 1 else (files[0].filename or "statement"),
        content_type=files[0].content_type or "application/octet-stream",
    )
    await store_upload(job.id, files)

    db.add(job)
    db.commit()
    db.refresh(job)

    process_document.delay(job.id)

    return JobCreated(id=job.id, status=job.status)


@router.get("/{job_id}", response_model=JobRead)
def read_job(job_id: str, db: Session = Depends(get_db)) -> ProcessingJob:
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return job


@router.get("/{job_id}/download")
def download_job(
    job_id: str,
    format: str = Query(pattern="^(csv|xlsx)$"),
    db: Session = Depends(get_db),
) -> FileResponse:
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    if job.status != JobStatus.completed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Job is not complete yet.")

    path_value = job.csv_path if format == "csv" else job.xlsx_path
    if not path_value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found.")

    path = Path(path_value)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export file is missing.")

    media_type = "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return FileResponse(path, media_type=media_type, filename=f"rekening-koranin-{job.id}.{format}")
