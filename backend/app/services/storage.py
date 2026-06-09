import shutil
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings


ALLOWED_CONTENT_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}


def job_root(job_id: str) -> Path:
    UUID(job_id)
    root = get_settings().storage_root / "jobs" / job_id
    root.mkdir(parents=True, exist_ok=True)
    return root


def export_path(job_id: str, extension: str) -> Path:
    return job_root(job_id) / "exports" / f"transactions.{extension}"


def original_path(job_id: str, extension: str) -> Path:
    return job_root(job_id) / "original" / f"statement{extension}"


async def store_upload(job_id: str, upload: UploadFile) -> Path:
    settings = get_settings()
    extension = ALLOWED_CONTENT_TYPES.get(upload.content_type or "")
    if extension is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a PDF, JPG, or PNG bank statement.",
        )

    path = original_path(job_id, extension)
    path.parent.mkdir(parents=True, exist_ok=True)

    total = 0
    with path.open("wb") as target:
        while chunk := await upload.read(1024 * 1024):
            total += len(chunk)
            if total > settings.max_upload_bytes:
                target.close()
                path.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Maximum upload size is {settings.max_upload_mb} MB.",
                )
            target.write(chunk)

    return path


def remove_job_files(job_id: str) -> None:
    root = get_settings().storage_root / "jobs" / job_id
    if root.exists():
        shutil.rmtree(root)
