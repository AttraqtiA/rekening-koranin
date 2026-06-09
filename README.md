# Rekening Koranin

Production web platform for serving the trained YOLOv12 + PaddleOCR bank statement extraction pipeline.

This repository is for inference and deployment only. It does not add training pipelines or notebook-based model development.

## Runtime Model Mapping

The trained model folder was inspected and the app now uses these weights:

- Stage 1 table detector: `trained_model/models/table_detector_stage1/weights/best.pt`
- Stage 2 structure detector: `trained_model/models/structure_detector/weights/best.pt`

Stable runtime links were created:

```text
models/stage1_table_detector.pt
models/stage2_structure_detector.pt
```

## Architecture

- Frontend: Next.js
- Backend: FastAPI
- Database: PostgreSQL
- Queue: Redis + Celery
- OCR: PaddleOCR, local only
- Storage: local filesystem under `storage/jobs/{job_id}`
- Exports: CSV and XLSX

## Local Run

Validate model paths:

```bash
python scripts/check_models.py
```

Start the stack:

```bash
docker compose up --build
```

Open:

- Frontend: `http://localhost:3000`
- API health: `http://localhost:8000/health`

## API

Create a processing job:

```bash
curl -F "file=@statement.pdf" http://localhost:8000/api/jobs
```

Check status:

```bash
curl http://localhost:8000/api/jobs/{job_id}
```

Download exports:

```bash
curl -OJ "http://localhost:8000/api/jobs/{job_id}/download?format=csv"
curl -OJ "http://localhost:8000/api/jobs/{job_id}/download?format=xlsx"
```

## VPS Notes

Install Docker, Docker Compose, and Nginx on the Ubuntu VPS. Put HTTPS termination in front of Nginx using Certbot or the VPS provider's certificate tooling.

The included `nginx/rekening-koranin.conf` proxies:

- `/` to Next.js on port `3000`
- `/api/` and `/health` to FastAPI on port `8000`

Uploaded bank statements are isolated per job and never sent to third-party OCR services.

