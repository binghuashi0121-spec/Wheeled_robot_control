from __future__ import annotations

import json
import shutil
import threading
import zipfile
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageEnhance, ImageOps

from .command_runner import CommandRunner
from .config import ColmapAttemptSettings, ReconstructionSettings
from .exceptions import ReconstructionError, detect_command_error
from .image_validator import validate_and_copy_images
from .job_manager import create_job_record, prepare_job_dirs, update_job
from .models import JobRecord, JobStatus


class ReconstructionPipeline:
    """End-to-end 3DGS job pipeline around Nerfstudio commands."""

    def __init__(
        self,
        settings: ReconstructionSettings | None = None,
        command_runner: CommandRunner | None = None,
    ) -> None:
        self.settings = settings or ReconstructionSettings.from_yaml()
        self.command_runner = command_runner or CommandRunner()

    def run(
        self,
        *,
        name: str,
        input_dir: Path | None = None,
        zip_file: Path | None = None,
        mode: str = "fast",
        cancel_event: threading.Event | None = None,
    ) -> JobRecord:
        job = create_job_record(name, self.settings.jobs_dir)
        prepare_job_dirs(job)
        job.write(Path(job.job_dir) / "job.json")
        update_job(job, mode="test" if mode == "fast" else mode, progress_percent=1)

        try:
            self._log(job, f"[INFO] Job created: {job.job_id}")
            source_dir = self._prepare_input_source(job, input_dir=input_dir, zip_file=zip_file)
            self._ensure_not_cancelled(cancel_event)
            update_job(job, status=JobStatus.VALIDATING.value, stage=JobStatus.VALIDATING.value, progress_percent=5)
            result = validate_and_copy_images(
                source_dir,
                Path(job.raw_images_dir),
                self.settings,
                log=lambda message: self._log(job, message),
            )
            update_job(
                job,
                input_image_count=result.input_image_count,
                valid_image_count=result.valid_image_count,
            )

            self._run_process_data(job, mode, cancel_event)
            self._run_training(job, mode, cancel_event)
            config_file = self.find_latest_config(Path(job.training_dir))
            self._log(job, f"[INFO] Selected config.yml: {config_file}")
            update_job(job, config_file=str(config_file))
            self._run_export(job, config_file, cancel_event)
            ply_file = self.find_valid_ply(Path(job.exports_dir))
            update_job(
                job,
                status=JobStatus.COMPLETED.value,
                stage=JobStatus.COMPLETED.value,
                export_file=str(ply_file),
                pid=None,
                progress_percent=100,
            )
            self._log(job, f"[INFO] Reconstruction completed. PLY: {ply_file}")
        except ReconstructionError as exc:
            status = JobStatus.CANCELLED.value if exc.code == "E499" else JobStatus.FAILED.value
            update_job(
                job,
                status=status,
                stage=exc.stage or job.stage,
                error_code=f"{exc.code} {exc.name}",
                error_message=exc.user_message,
                command=exc.command,
                return_code=exc.return_code,
                stderr=exc.stderr,
                pid=None,
            )
            self._log(job, f"[ERROR] {exc.code} {exc.name}: {exc.user_message}")
            if exc.stderr:
                self._log(job, f"[ERROR] stderr: {exc.stderr}")
        except Exception as exc:
            update_job(
                job,
                status=JobStatus.FAILED.value,
                stage=job.stage,
                error_code="E999 UNKNOWN",
                error_message=str(exc),
                pid=None,
            )
            self._log(job, f"[ERROR] Unexpected failure: {exc}")
        return JobRecord.read(Path(job.job_dir) / "job.json")

    def _prepare_input_source(self, job: JobRecord, *, input_dir: Path | None, zip_file: Path | None) -> Path:
        if zip_file:
            if not zip_file.exists() or not zipfile.is_zipfile(zip_file):
                raise ReconstructionError("E004", str(zip_file), stage=JobStatus.VALIDATING.value)
            extract_dir = Path(job.job_dir) / "raw" / "uploaded_zip"
            extract_dir.mkdir(parents=True, exist_ok=True)
            try:
                self._safe_extract_zip(zip_file, extract_dir)
            except (OSError, zipfile.BadZipFile) as exc:
                raise ReconstructionError("E004", str(exc), stage=JobStatus.VALIDATING.value) from exc
            self._log(job, f"[INFO] ZIP extracted to: {extract_dir}")
            return extract_dir
        if input_dir is None:
            raise ReconstructionError("E001", "No input directory or ZIP file provided.", stage=JobStatus.VALIDATING.value)
        if not input_dir.exists() or not input_dir.is_dir():
            raise ReconstructionError("E001", str(input_dir), stage=JobStatus.VALIDATING.value)
        return input_dir

    @staticmethod
    def _safe_extract_zip(zip_file: Path, target_dir: Path) -> None:
        target_root = target_dir.resolve()
        with zipfile.ZipFile(zip_file) as archive:
            for member in archive.infolist():
                destination = (target_dir / member.filename).resolve()
                if target_root not in destination.parents and destination != target_root:
                    raise zipfile.BadZipFile(f"Unsafe ZIP path: {member.filename}")
            archive.extractall(target_dir)

    def _run_process_data(self, job: JobRecord, mode: str, cancel_event: threading.Event | None) -> None:
        mode_settings = self.settings.mode_settings(mode)
        attempts = self._process_attempts(mode_settings)
        colmap_images_dir = self._prepare_colmap_images(job)
        attempts_dir = Path(job.job_dir) / "processed_attempts"
        attempts_dir.mkdir(parents=True, exist_ok=True)
        total_images = max(1, int(job.valid_image_count or job.input_image_count or 1))
        attempt_records: list[dict[str, object]] = []
        best_attempt: dict[str, object] | None = None
        best_output_dir: Path | None = None
        last_error: ReconstructionError | None = None

        for index, attempt in enumerate(attempts, start=1):
            attempt_dir = attempts_dir / self._attempt_dir_name(attempt, index)
            shutil.rmtree(attempt_dir, ignore_errors=True)
            if index > 0:
                self._log(job, f"[WARN] Retrying COLMAP processing with {attempt.name}.")
            args = self._process_data_args(colmap_images_dir, attempt_dir, attempt)
            try:
                self._run_stage(job, JobStatus.PROCESSING, args, cancel_event, missing_code="E101")
                pose_count, pose_ratio = self._read_pose_quality(attempt_dir, total_images)
                record = self._attempt_record(attempt, "SUCCESS", pose_count, pose_ratio, attempt_dir)
                attempt_records.append(record)
                self._log(job, f"[INFO] COLMAP attempt {attempt.name}: {pose_count}/{total_images} images ({pose_ratio:.1%}).")
                if best_attempt is None or pose_count > int(best_attempt.get("pose_count", -1)):
                    best_attempt = record
                    best_output_dir = attempt_dir
            except ReconstructionError as exc:
                if exc.code == "E101" or exc.code == "E499":
                    raise
                if exc.code not in {"E102", "E104"}:
                    raise
                last_error = exc
                attempt_records.append(self._attempt_record(attempt, "FAILED", 0, 0.0, attempt_dir, exc))

        update_job(job, colmap_attempts=attempt_records)
        if best_attempt is None or best_output_dir is None:
            if last_error:
                raise last_error
            raise ReconstructionError("E102", "All COLMAP attempts failed.", stage=JobStatus.PROCESSING.value)

        for record in attempt_records:
            record["selected"] = record.get("name") == best_attempt.get("name")
        shutil.rmtree(job.processed_dir, ignore_errors=True)
        shutil.copytree(best_output_dir, job.processed_dir)
        pose_count = int(best_attempt["pose_count"])
        pose_ratio = float(best_attempt["pose_ratio"])
        update_job(
            job,
            pose_count=pose_count,
            pose_ratio=round(pose_ratio, 4),
            colmap_attempts=attempt_records,
        )
        self._log(
            job,
            f"[INFO] Selected COLMAP attempt {best_attempt['name']}: {pose_count}/{total_images} images ({pose_ratio:.1%}).",
        )
        self._validate_pose_quality(job)

    def _process_data_args(self, data_dir: Path, output_dir: Path, attempt: ColmapAttemptSettings) -> list[str]:
        args = [
            self.settings.ns_process_data,
            "images",
            "--data",
            str(data_dir),
            "--output-dir",
            str(output_dir),
        ]
        if attempt.matching_method:
            args.extend(["--matching-method", attempt.matching_method])
        if attempt.camera_type:
            args.extend(["--camera-type", attempt.camera_type])
        if attempt.sfm_tool:
            args.extend(["--sfm-tool", attempt.sfm_tool])
        if attempt.feature_type:
            args.extend(["--feature-type", attempt.feature_type])
        if attempt.matcher_type:
            args.extend(["--matcher-type", attempt.matcher_type])
        return args

    def _process_attempts(self, mode_settings) -> list[ColmapAttemptSettings]:
        if mode_settings.colmap_attempts:
            return list(mode_settings.colmap_attempts)
        methods: list[str | None] = []
        if mode_settings.matching_method:
            methods.append(mode_settings.matching_method)
        for method in self.settings.process_fallback_matching_methods:
            if method not in methods:
                methods.append(method)
        return [
            ColmapAttemptSettings(name=method or f"attempt_{index}", matching_method=method)
            for index, method in enumerate(methods or [None], start=1)
        ]

    def _prepare_colmap_images(self, job: JobRecord) -> Path:
        source_dir = Path(job.raw_images_dir)
        target_dir = Path(job.job_dir) / "raw" / "colmap_images"
        shutil.rmtree(target_dir, ignore_errors=True)
        target_dir.mkdir(parents=True, exist_ok=True)
        image_paths = sorted(
            path for path in source_dir.iterdir() if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}
        )
        for index, source in enumerate(image_paths, start=1):
            target = target_dir / f"frame_{index:05d}.jpg"
            try:
                with Image.open(source) as image:
                    image = ImageOps.exif_transpose(image).convert("RGB")
                    image = ImageOps.autocontrast(image, cutoff=0.5)
                    image = ImageEnhance.Sharpness(image).enhance(1.12)
                    image.save(target, format="JPEG", quality=96, optimize=True)
            except Exception as exc:
                shutil.copy2(source, target)
                self._log(job, f"[WARN] COLMAP image preprocessing failed for {source}: {exc}; copied original bytes.")
        self._log(job, f"[INFO] Prepared COLMAP image copies: {target_dir}")
        return target_dir

    @staticmethod
    def _attempt_dir_name(attempt: ColmapAttemptSettings, index: int) -> str:
        raw = attempt.name or f"attempt_{index}"
        safe = "".join(char if char.isalnum() or char in {"_", "-"} else "_" for char in raw.lower())
        return f"{index:02d}_{safe}"

    @staticmethod
    def _attempt_record(
        attempt: ColmapAttemptSettings,
        status: str,
        pose_count: int,
        pose_ratio: float,
        output_dir: Path,
        error: ReconstructionError | None = None,
    ) -> dict[str, object]:
        return {
            "name": attempt.name,
            "status": status,
            "matching_method": attempt.matching_method,
            "camera_type": attempt.camera_type,
            "sfm_tool": attempt.sfm_tool,
            "feature_type": attempt.feature_type,
            "matcher_type": attempt.matcher_type,
            "pose_count": pose_count,
            "pose_ratio": round(pose_ratio, 4),
            "output_dir": str(output_dir),
            "selected": False,
            "error_code": f"{error.code} {error.name}" if error else None,
            "return_code": error.return_code if error else None,
        }

    @staticmethod
    def _read_pose_quality(processed_dir: Path, total_images: int) -> tuple[int, float]:
        transforms_path = processed_dir / "transforms.json"
        if not transforms_path.exists():
            raise ReconstructionError("E102", "transforms.json was not found.", stage=JobStatus.PROCESSING.value)
        try:
            transforms = json.loads(transforms_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ReconstructionError("E102", f"Invalid transforms.json: {exc}", stage=JobStatus.PROCESSING.value) from exc
        frames = transforms.get("frames", [])
        pose_count = len(frames) if isinstance(frames, list) else 0
        return pose_count, pose_count / max(1, total_images)

    def _validate_pose_quality(self, job: JobRecord) -> None:
        transforms_path = Path(job.processed_dir) / "transforms.json"
        if not transforms_path.exists():
            self._log(job, "[WARN] transforms.json was not found after ns-process-data; skipping pose quality check.")
            return
        try:
            transforms = json.loads(transforms_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ReconstructionError("E102", f"Invalid transforms.json: {exc}", stage=JobStatus.PROCESSING.value) from exc

        frames = transforms.get("frames", [])
        pose_count = len(frames) if isinstance(frames, list) else 0
        total_images = max(1, int(job.valid_image_count or job.input_image_count or 1))
        pose_ratio = pose_count / total_images
        warnings = list(job.warnings or [])
        update_job(job, pose_count=pose_count, pose_ratio=round(pose_ratio, 4), warnings=warnings)
        self._log(job, f"[INFO] COLMAP pose quality: {pose_count}/{total_images} images ({pose_ratio:.1%}).")

        if pose_count < self.settings.min_pose_count:
            detail = f"Only {pose_count}/{total_images} images have valid poses; minimum is {self.settings.min_pose_count}."
            raise ReconstructionError("E104", detail, stage=JobStatus.PROCESSING.value)
        if pose_ratio < self.settings.min_pose_ratio:
            warning = (
                f"COLMAP pose ratio is low: {pose_count}/{total_images} ({pose_ratio:.1%}); "
                "training may be incomplete or unstable."
            )
            if warning not in warnings:
                warnings.append(warning)
            update_job(job, warnings=warnings)
            self._log(job, f"[WARN] {warning}")

    def _run_training(self, job: JobRecord, mode: str, cancel_event: threading.Event | None) -> None:
        mode_settings = self.settings.mode_settings(mode)
        args = self._training_args(job, mode_settings)
        self._log(job, f"[INFO] Reconstruction mode: {mode} ({mode_settings.label}, {mode_settings.max_num_iterations} iterations)")
        try:
            self._run_stage(job, JobStatus.TRAINING, args, cancel_event, missing_code="E201")
        except ReconstructionError as exc:
            if exc.code != "E204" or not self.settings.training_stable_retry.enabled:
                raise
            self._log(job, "[WARN] Splatfacto crashed with Windows access violation. Retrying with stable training profile.")
            shutil.rmtree(job.training_dir, ignore_errors=True)
            stable_args = self._training_args(job, mode_settings, stable=True)
            try:
                self._run_stage(job, JobStatus.TRAINING, stable_args, cancel_event, missing_code="E201")
            except ReconstructionError as retry_exc:
                raise ReconstructionError(
                    "E204",
                    "Stable training retry also failed.",
                    stage=JobStatus.TRAINING.value,
                    command=retry_exc.command,
                    return_code=retry_exc.return_code,
                    stderr=retry_exc.stderr,
                ) from retry_exc

    def _training_args(self, job: JobRecord, mode_settings, *, stable: bool = False) -> list[str]:
        args = [
            self.settings.ns_train,
            "splatfacto",
            "--vis",
            self.settings.train_vis,
            "--max-num-iterations",
            str(mode_settings.max_num_iterations),
            "--viewer.quit-on-train-completion",
            "True",
            "--data",
            job.processed_dir,
            "--output-dir",
            job.training_dir,
        ]
        num_downscales = mode_settings.num_downscales
        resolution_schedule = mode_settings.resolution_schedule
        camera_optimizer_mode = mode_settings.camera_optimizer_mode
        if stable:
            stable_settings = self.settings.training_stable_retry
            args.extend(["--pipeline.datamanager.cache-images", stable_settings.cache_images])
            args.extend(["--pipeline.datamanager.camera-res-scale-factor", str(stable_settings.camera_res_scale_factor)])
            num_downscales = stable_settings.num_downscales
            resolution_schedule = stable_settings.resolution_schedule
            camera_optimizer_mode = stable_settings.camera_optimizer_mode
        if num_downscales is not None:
            args.extend(["--pipeline.model.num-downscales", str(num_downscales)])
        if resolution_schedule is not None:
            args.extend(["--pipeline.model.resolution-schedule", str(resolution_schedule)])
        if mode_settings.cull_alpha_thresh is not None:
            args.extend(["--pipeline.model.cull-alpha-thresh", str(mode_settings.cull_alpha_thresh)])
        if mode_settings.densify_grad_thresh is not None:
            args.extend(["--pipeline.model.densify-grad-thresh", str(mode_settings.densify_grad_thresh)])
        if camera_optimizer_mode is not None:
            args.extend(["--pipeline.model.camera-optimizer.mode", camera_optimizer_mode])
        return args

    def _run_export(self, job: JobRecord, config_file: Path, cancel_event: threading.Event | None) -> None:
        args = [
            self.settings.ns_export,
            "gaussian-splat",
            "--load-config",
            str(config_file),
            "--output-dir",
            job.exports_dir,
        ]
        self._run_stage(job, JobStatus.EXPORTING, args, cancel_event, missing_code="E302")

    def _run_stage(
        self,
        job: JobRecord,
        status: JobStatus,
        args: Sequence[str],
        cancel_event: threading.Event | None,
        *,
        missing_code: str,
    ) -> None:
        self._ensure_not_cancelled(cancel_event)
        stage_progress = {
            JobStatus.PROCESSING: 15,
            JobStatus.TRAINING: 35,
            JobStatus.EXPORTING: 90,
        }.get(status, job.progress_percent)
        update_job(job, status=status.value, stage=status.value, command=list(args), pid=None, progress_percent=stage_progress)
        result = self.command_runner.run(
            args,
            Path(job.log_file),
            cancel_event=cancel_event,
            on_pid=lambda pid: update_job(job, pid=pid),
        )
        update_job(job, pid=None, return_code=result.return_code, stderr=result.stderr)
        if result.cancelled:
            raise ReconstructionError("E499", stage=status.value, command=args, return_code=result.return_code, stderr=result.stderr)
        if result.not_found:
            raise ReconstructionError(missing_code, args[0], stage=status.value, command=args, return_code=result.return_code, stderr=result.stderr)
        if result.return_code != 0:
            raise detect_command_error(status.value, args, result.return_code, result.stderr)

    @staticmethod
    def find_latest_config(training_dir: Path) -> Path:
        configs = [path for path in training_dir.rglob("config.yml") if path.is_file()]
        if not configs:
            raise ReconstructionError("E301", str(training_dir), stage=JobStatus.TRAINING.value)
        return max(configs, key=lambda path: path.stat().st_mtime)

    @staticmethod
    def find_valid_ply(exports_dir: Path) -> Path:
        files = [path for path in exports_dir.rglob("*.ply") if path.is_file() and path.stat().st_size > 0]
        if not files:
            raise ReconstructionError("E303", str(exports_dir), stage=JobStatus.EXPORTING.value)
        return max(files, key=lambda path: path.stat().st_mtime)

    @staticmethod
    def _ensure_not_cancelled(cancel_event: threading.Event | None) -> None:
        if cancel_event and cancel_event.is_set():
            raise ReconstructionError("E499", stage=JobStatus.CANCELLED.value)

    @staticmethod
    def _log(job: JobRecord, message: str) -> None:
        log_file = Path(job.log_file)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with log_file.open("a", encoding="utf-8", errors="replace") as handle:
            handle.write(message.rstrip("\n") + "\n")
