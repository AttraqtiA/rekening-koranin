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


def original_path(job_id: str, filename: str) -> Path:
    return job_root(job_id) / "original" / filename


async def store_upload(job_id: str, uploads: list[UploadFile]) -> list[Path]:
    settings = get_settings()
    paths = []

    for idx, upload in enumerate(uploads):
        extension = ALLOWED_CONTENT_TYPES.get(upload.content_type or "")
        if extension is None:
            continue

        safe_filename = Path(upload.filename).name if upload.filename else f"statement{extension}"
        if not safe_filename.endswith(extension):
            safe_filename += extension
        safe_filename = f"{idx:04d}_{safe_filename}"

        path = original_path(job_id, safe_filename)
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
        
        paths.append(path)

    if not paths:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a PDF, JPG, or PNG bank statement.",
        )

    return paths


def remove_job_files(job_id: str) -> None:
    root = get_settings().storage_root / "jobs" / job_id
    if root.exists():
        shutil.rmtree(root)
