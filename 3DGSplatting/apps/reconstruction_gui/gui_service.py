from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from services.reconstruction.config import ReconstructionSettings
from services.reconstruction.exceptions import user_message
from services.reconstruction.models import JobRecord
from services.reconstruction.pipeline import ReconstructionPipeline


class GuiReconstructionService:
    """Single-job service used by the Gradio GUI."""

    def __init__(self) -> None:
        self.pipeline = ReconstructionPipeline(ReconstructionSettings.from_yaml())
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.lock = threading.Lock()
        self.current_future: Future[JobRecord] | None = None
        self.current_job_id: str | None = None
        self.cancel_event: threading.Event | None = None

    def start(self, *, name: str, input_dir: str | None, zip_path: str | None, mode: str) -> dict[str, Any]:
        with self.lock:
            if self.current_future and not self.current_future.done():
                return {
                    "accepted": False,
                    "error_code": "E401 TASK_ALREADY_RUNNING",
                    "error_message": user_message("E401"),
                    "job_id": self.current_job_id or "",
                }
            self.cancel_event = threading.Event()
            future = self.executor.submit(
                self.pipeline.run,
                name=name or "reconstruction",
                input_dir=Path(input_dir).expanduser() if input_dir else None,
                zip_file=Path(zip_path) if zip_path else None,
                mode=mode,
                cancel_event=self.cancel_event,
            )
            self.current_future = future
            self.current_job_id = None
            return {"accepted": True, "error_code": "", "error_message": "", "job_id": ""}

    def cancel(self) -> str:
        with self.lock:
            if self.cancel_event and self.current_future and not self.current_future.done():
                self.cancel_event.set()
                return "已请求取消当前任务。"
        return "当前没有正在运行的任务。"

    def latest_record(self) -> JobRecord | None:
        jobs_dir = self.pipeline.settings.jobs_dir
        if not jobs_dir.exists():
            return None
        job_json_files = sorted(jobs_dir.glob("*/job.json"), key=lambda path: path.stat().st_mtime, reverse=True)
        if not job_json_files:
            return None
        record = JobRecord.read(job_json_files[0])
        with self.lock:
            if self.current_future and self.current_future.done():
                self.current_job_id = record.job_id
        return record

    @staticmethod
    def read_log(record: JobRecord | None, limit_chars: int = 12000) -> str:
        if not record or not record.log_file:
            return ""
        log_path = Path(record.log_file)
        if not log_path.exists():
            return ""
        text = log_path.read_text(encoding="utf-8", errors="replace")
        return text[-limit_chars:]

    def is_running(self) -> bool:
        with self.lock:
            return bool(self.current_future and not self.current_future.done())


SERVICE = GuiReconstructionService()
