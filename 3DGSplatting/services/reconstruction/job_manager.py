from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from .models import JobRecord, JobStatus


def sanitize_job_name(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", name.strip()).strip("_").lower()
    return slug or "reconstruction"


def create_unique_job_id(name: str, jobs_dir: Path, now: datetime | None = None) -> str:
    stamp = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    base = f"{sanitize_job_name(name)}_{stamp}"
    candidate = base
    index = 2
    while (jobs_dir / candidate).exists():
        candidate = f"{base}_{index}"
        index += 1
    return candidate


def create_job_record(name: str, jobs_dir: Path, now: datetime | None = None) -> JobRecord:
    created = (now or datetime.now()).isoformat(timespec="seconds")
    job_id = create_unique_job_id(name, jobs_dir)
    job_dir = jobs_dir / job_id
    raw_images_dir = job_dir / "raw" / "images"
    processed_dir = job_dir / "processed"
    training_dir = job_dir / "training"
    exports_dir = job_dir / "exports"
    log_file = job_dir / "logs" / "pipeline.log"
    return JobRecord(
        job_id=job_id,
        name=name,
        status=JobStatus.CREATED.value,
        stage=JobStatus.CREATED.value,
        input_image_count=0,
        valid_image_count=0,
        created_at=created,
        updated_at=created,
        processed_dir=str(processed_dir),
        training_dir=str(training_dir),
        export_file="",
        job_dir=str(job_dir),
        raw_images_dir=str(raw_images_dir),
        exports_dir=str(exports_dir),
        log_file=str(log_file),
    )


def prepare_job_dirs(job: JobRecord) -> None:
    for key in ("raw_images_dir", "processed_dir", "training_dir", "exports_dir"):
        Path(getattr(job, key)).mkdir(parents=True, exist_ok=False)
    Path(job.log_file).parent.mkdir(parents=True, exist_ok=True)
    Path(job.log_file).touch(exist_ok=False)


def update_job(job: JobRecord, **changes: object) -> JobRecord:
    for key, value in changes.items():
        if hasattr(job, key):
            setattr(job, key, value)
    job.updated_at = datetime.now().isoformat(timespec="seconds")
    JobRecord.write(job, Path(job.job_dir) / "job.json")
    return job

