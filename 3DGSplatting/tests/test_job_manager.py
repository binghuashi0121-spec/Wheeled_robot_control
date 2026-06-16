from __future__ import annotations

from datetime import datetime
from pathlib import Path

from services.reconstruction.job_manager import create_job_record, create_unique_job_id, prepare_job_dirs, update_job
from services.reconstruction.models import JobRecord


def test_job_id_generation_sanitizes_name(tmp_path: Path) -> None:
    job_id = create_unique_job_id("测试 Scene 01!", tmp_path, datetime(2026, 6, 12, 18, 30, 0))
    assert job_id == "scene_01_20260612_183000"


def test_job_directory_does_not_overwrite_existing(tmp_path: Path) -> None:
    first = "test_scene_20260612_183000"
    (tmp_path / first).mkdir()
    job_id = create_unique_job_id("test scene", tmp_path, datetime(2026, 6, 12, 18, 30, 0))
    assert job_id == "test_scene_20260612_183000_2"


def test_job_json_status_update(tmp_path: Path) -> None:
    job = create_job_record("status", tmp_path, datetime(2026, 6, 12, 18, 30, 0))
    prepare_job_dirs(job)
    job.write(Path(job.job_dir) / "job.json")

    update_job(job, status="VALIDATING", stage="VALIDATING", valid_image_count=5)
    loaded = JobRecord.read(Path(job.job_dir) / "job.json")

    assert loaded.status == "VALIDATING"
    assert loaded.stage == "VALIDATING"
    assert loaded.valid_image_count == 5

