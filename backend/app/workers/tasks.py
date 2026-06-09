from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.job import JobStatus, ProcessingJob
from app.services.pipeline import extractor
from app.services.storage import remove_job_files
from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.tasks.process_document")
def process_document(job_id: str, source_path: str) -> None:
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_id)
        if job is None:
            return

        job.status = JobStatus.processing
        job.error_message = None
        db.commit()

        try:
            result = extractor.extract(job_id, Path(source_path))
            job.status = JobStatus.completed
            job.page_count = result["page_count"]
            job.row_count = result["row_count"]
            job.csv_path = result["csv_path"]
            job.xlsx_path = result["xlsx_path"]
        except Exception as exc:
            job.status = JobStatus.failed
            job.error_message = str(exc)
        finally:
            db.commit()


@celery_app.task(name="app.workers.tasks.cleanup_expired_jobs")
def cleanup_expired_jobs() -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=get_settings().job_retention_hours)
    removed = 0
    with SessionLocal() as db:
        jobs = db.scalars(select(ProcessingJob).where(ProcessingJob.created_at < cutoff)).all()
        for job in jobs:
            remove_job_files(job.id)
            db.delete(job)
            removed += 1
        db.commit()
    return removed

