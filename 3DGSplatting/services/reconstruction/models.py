from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any


class JobStatus(str, Enum):
    CREATED = "CREATED"
    VALIDATING = "VALIDATING"
    PROCESSING = "PROCESSING"
    TRAINING = "TRAINING"
    EXPORTING = "EXPORTING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass
class JobRecord:
    job_id: str
    name: str
    status: str
    stage: str
    input_image_count: int
    valid_image_count: int
    created_at: str
    updated_at: str
    processed_dir: str
    training_dir: str
    export_file: str
    error_code: str | None = None
    error_message: str | None = None
    job_dir: str = ""
    raw_images_dir: str = ""
    exports_dir: str = ""
    log_file: str = ""
    config_file: str = ""
    command: list[str] | None = None
    return_code: int | None = None
    stderr: str | None = None
    pid: int | None = None
    mode: str = ""
    progress_percent: int = 0
    pose_count: int = 0
    pose_ratio: float = 0.0
    warnings: list[str] | None = None
    colmap_attempts: list[dict[str, Any]] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def write(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def read(cls, path: Path) -> "JobRecord":
        return cls(**json.loads(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class InvalidImage:
    path: str
    reason: str


@dataclass(frozen=True)
class ImageValidationResult:
    input_image_count: int
    valid_image_count: int
    invalid_images: list[InvalidImage]
    warnings: list[str]
    copied_images: list[str]


@dataclass(frozen=True)
class CommandResult:
    args: list[str]
    return_code: int
    stdout: str
    stderr: str
    pid: int | None
    cancelled: bool = False
    not_found: bool = False
