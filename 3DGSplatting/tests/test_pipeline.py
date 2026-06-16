from __future__ import annotations

from pathlib import Path

from PIL import Image

from services.reconstruction.config import ColmapAttemptSettings, ModeSettings, ReconstructionSettings
from services.reconstruction.models import CommandResult
from services.reconstruction.pipeline import ReconstructionPipeline


def make_checker_image(path: Path, size: int = 64) -> None:
    image = Image.new("RGB", (size, size), "white")
    pixels = image.load()
    for y in range(size):
        for x in range(size):
            pixels[x, y] = (10, 10, 10) if (x + y) % 2 == 0 else (240, 240, 240)
    image.save(path)


def make_settings(tmp_path: Path) -> ReconstructionSettings:
    return ReconstructionSettings(
        root_dir=tmp_path,
        jobs_dir=tmp_path / "jobs",
        min_valid_images=1,
        min_pose_count=1,
        blur_variance_threshold=1.0,
        process_fallback_matching_methods=(),
    )


class FakeRunner:
    def __init__(self, *, fail_stage: str | None = None, make_config: bool = True, make_ply: bool = True, stderr: str = "") -> None:
        self.fail_stage = fail_stage
        self.make_config = make_config
        self.make_ply = make_ply
        self.stderr = stderr
        self.calls: list[list[str]] = []

    def run(self, args, log_file, *, cancel_event=None, on_pid=None):
        command = list(args)
        self.calls.append(command)
        if on_pid:
            on_pid(321)
        stage = command[0]
        if self.fail_stage == stage:
            return CommandResult(command, 2, "", self.stderr or "mock failure", 321)
        output_dir = Path(command[command.index("--output-dir") + 1])
        output_dir.mkdir(parents=True, exist_ok=True)
        if stage == "ns-process-data":
            frames = [{"file_path": "images/frame_001.jpg"}]
            (output_dir / "transforms.json").write_text('{"frames": ' + repr(frames).replace("'", '"') + "}", encoding="utf-8")
        if stage == "ns-train" and self.make_config:
            run_dir = output_dir / "mock_run"
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "config.yml").write_text("mock: true\n", encoding="utf-8")
        if stage == "ns-export" and self.make_ply:
            (output_dir / "gaussian_splat.ply").write_text("ply\nmock\n", encoding="utf-8")
        with Path(log_file).open("a", encoding="utf-8") as handle:
            handle.write(f"fake run: {' '.join(command)}\n")
        return CommandResult(command, 0, "ok", "", 321)


class RetryProcessRunner(FakeRunner):
    def run(self, args, log_file, *, cancel_event=None, on_pid=None):
        command = list(args)
        if command[0] == "ns-process-data" and "--matching-method" in command:
            method = command[command.index("--matching-method") + 1]
            if method == "exhaustive":
                self.calls.append(command)
                with Path(log_file).open("a", encoding="utf-8") as handle:
                    handle.write("fake exhaustive COLMAP failure\n")
                return CommandResult(command, 1, "COLMAP failed during global bundle adjustment", "", 321)
        return super().run(args, log_file, cancel_event=cancel_event, on_pid=on_pid)


class PoseCountRunner(FakeRunner):
    def __init__(self, pose_count: int) -> None:
        super().__init__()
        self.pose_count = pose_count

    def run(self, args, log_file, *, cancel_event=None, on_pid=None):
        result = super().run(args, log_file, cancel_event=cancel_event, on_pid=on_pid)
        command = list(args)
        if command[0] == "ns-process-data" and result.return_code == 0:
            output_dir = Path(command[command.index("--output-dir") + 1])
            frames = [{"file_path": f"images/frame_{index:03d}.jpg"} for index in range(self.pose_count)]
            (output_dir / "transforms.json").write_text('{"frames": ' + repr(frames).replace("'", '"') + "}", encoding="utf-8")
        return result


class MultiPoseCountRunner(FakeRunner):
    def __init__(self, pose_counts: dict[tuple[str | None, str | None], int]) -> None:
        super().__init__()
        self.pose_counts = pose_counts

    def run(self, args, log_file, *, cancel_event=None, on_pid=None):
        result = super().run(args, log_file, cancel_event=cancel_event, on_pid=on_pid)
        command = list(args)
        if command[0] == "ns-process-data" and result.return_code == 0:
            method = command[command.index("--matching-method") + 1] if "--matching-method" in command else None
            camera_type = command[command.index("--camera-type") + 1] if "--camera-type" in command else None
            pose_count = self.pose_counts.get((method, camera_type), 1)
            output_dir = Path(command[command.index("--output-dir") + 1])
            frames = [{"file_path": f"images/frame_{index:03d}.jpg"} for index in range(pose_count)]
            (output_dir / "transforms.json").write_text('{"frames": ' + repr(frames).replace("'", '"') + "}", encoding="utf-8")
        return result


class AccessViolationTrainingRunner(FakeRunner):
    def __init__(self, *, retry_succeeds: bool = True) -> None:
        super().__init__()
        self.retry_succeeds = retry_succeeds
        self.train_attempts = 0

    def run(self, args, log_file, *, cancel_event=None, on_pid=None):
        command = list(args)
        if command[0] == "ns-train":
            self.calls.append(command)
            self.train_attempts += 1
            if self.train_attempts == 1 or not self.retry_succeeds:
                with Path(log_file).open("a", encoding="utf-8") as handle:
                    handle.write("fake Windows access violation\n")
                return CommandResult(command, 3221225477, "", "", 321)
            output_dir = Path(command[command.index("--output-dir") + 1])
            run_dir = output_dir / "mock_run"
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "config.yml").write_text("mock: true\n", encoding="utf-8")
            return CommandResult(command, 0, "ok", "", 321)
        return super().run(args, log_file, cancel_event=cancel_event, on_pid=on_pid)


def make_input_dir(tmp_path: Path) -> Path:
    source = tmp_path / "input"
    source.mkdir()
    make_checker_image(source / "image_001.jpg")
    return source


def test_mock_end_to_end_pipeline_completes_only_when_ply_exists(tmp_path: Path) -> None:
    runner = FakeRunner()
    pipeline = ReconstructionPipeline(make_settings(tmp_path), command_runner=runner)

    record = pipeline.run(name="mock scene", input_dir=make_input_dir(tmp_path))

    assert record.status == "COMPLETED"
    assert Path(record.export_file).name == "gaussian_splat.ply"
    assert [call[0] for call in runner.calls] == ["ns-process-data", "ns-train", "ns-export"]


def test_nonzero_command_marks_job_failed(tmp_path: Path) -> None:
    runner = FakeRunner(fail_stage="ns-process-data", stderr="COLMAP failed")
    pipeline = ReconstructionPipeline(make_settings(tmp_path), command_runner=runner)

    record = pipeline.run(name="fail process", input_dir=make_input_dir(tmp_path))

    assert record.status == "FAILED"
    assert record.error_code.startswith("E102")
    assert record.return_code == 2


def test_cuda_oom_is_reported_separately(tmp_path: Path) -> None:
    runner = FakeRunner(fail_stage="ns-train", stderr="RuntimeError: CUDA out of memory")
    pipeline = ReconstructionPipeline(make_settings(tmp_path), command_runner=runner)

    record = pipeline.run(name="oom", input_dir=make_input_dir(tmp_path))

    assert record.status == "FAILED"
    assert record.error_code.startswith("E203")


def test_missing_config_fails_before_export(tmp_path: Path) -> None:
    runner = FakeRunner(make_config=False)
    pipeline = ReconstructionPipeline(make_settings(tmp_path), command_runner=runner)

    record = pipeline.run(name="no config", input_dir=make_input_dir(tmp_path))

    assert record.status == "FAILED"
    assert record.error_code.startswith("E301")
    assert [call[0] for call in runner.calls] == ["ns-process-data", "ns-train"]


def test_missing_ply_does_not_mark_completed(tmp_path: Path) -> None:
    runner = FakeRunner(make_ply=False)
    pipeline = ReconstructionPipeline(make_settings(tmp_path), command_runner=runner)

    record = pipeline.run(name="no ply", input_dir=make_input_dir(tmp_path))

    assert record.status == "FAILED"
    assert record.error_code.startswith("E303")


def test_standard_mode_adds_quality_arguments(tmp_path: Path) -> None:
    runner = FakeRunner()
    pipeline = ReconstructionPipeline(make_settings(tmp_path), command_runner=runner)

    record = pipeline.run(name="standard", input_dir=make_input_dir(tmp_path), mode="standard")

    process_args = runner.calls[0]
    train_args = runner.calls[1]
    assert record.status == "COMPLETED"
    assert process_args[process_args.index("--matching-method") + 1] == "sequential"
    assert train_args[train_args.index("--max-num-iterations") + 1] == "1500"
    assert train_args[train_args.index("--pipeline.model.num-downscales") + 1] == "1"
    assert train_args[train_args.index("--pipeline.model.camera-optimizer.mode") + 1] == "SO3xR3"


def test_exhaustive_process_data_failure_retries_sequential(tmp_path: Path) -> None:
    runner = RetryProcessRunner()
    settings = ReconstructionSettings(
        root_dir=tmp_path,
        jobs_dir=tmp_path / "jobs",
        min_valid_images=1,
        min_pose_count=1,
        blur_variance_threshold=1.0,
        process_fallback_matching_methods=("sequential",),
        modes={
            "standard": ModeSettings(
                label="standard",
                description="standard",
                expected_time="standard",
                max_num_iterations=1500,
                matching_method="exhaustive",
            )
        },
    )
    pipeline = ReconstructionPipeline(settings, command_runner=runner)

    record = pipeline.run(name="retry colmap", input_dir=make_input_dir(tmp_path), mode="standard")

    assert record.status == "COMPLETED"
    assert [call[0] for call in runner.calls] == ["ns-process-data", "ns-process-data", "ns-train", "ns-export"]
    assert runner.calls[0][runner.calls[0].index("--matching-method") + 1] == "exhaustive"
    assert runner.calls[1][runner.calls[1].index("--matching-method") + 1] == "sequential"
    log_text = Path(record.log_file).read_text(encoding="utf-8")
    assert "Retrying COLMAP processing with sequential" in log_text


def test_process_data_selects_best_colmap_attempt(tmp_path: Path) -> None:
    settings = ReconstructionSettings(
        root_dir=tmp_path,
        jobs_dir=tmp_path / "jobs",
        min_valid_images=1,
        min_pose_count=1,
        min_pose_ratio=0.7,
        blur_variance_threshold=1.0,
        modes={
            "standard": ModeSettings(
                label="standard",
                description="standard",
                expected_time="standard",
                max_num_iterations=1500,
                colmap_attempts=(
                    ColmapAttemptSettings(
                        name="exhaustive_perspective",
                        matching_method="exhaustive",
                        camera_type="perspective",
                    ),
                    ColmapAttemptSettings(
                        name="exhaustive_pinhole",
                        matching_method="exhaustive",
                        camera_type="pinhole",
                    ),
                ),
            )
        },
    )
    runner = MultiPoseCountRunner(
        {
            ("exhaustive", "perspective"): 1,
            ("exhaustive", "pinhole"): 3,
        }
    )
    pipeline = ReconstructionPipeline(settings, command_runner=runner)

    record = pipeline.run(name="best colmap", input_dir=make_input_dir(tmp_path), mode="standard")

    assert record.status == "COMPLETED"
    assert record.pose_count == 3
    assert record.colmap_attempts is not None
    selected = [attempt for attempt in record.colmap_attempts if attempt["selected"]]
    assert len(selected) == 1
    assert selected[0]["name"] == "exhaustive_pinhole"


def test_low_pose_count_fails_with_e104(tmp_path: Path) -> None:
    settings = ReconstructionSettings(
        root_dir=tmp_path,
        jobs_dir=tmp_path / "jobs",
        min_valid_images=1,
        min_pose_count=2,
        min_pose_ratio=0.7,
        blur_variance_threshold=1.0,
    )
    runner = PoseCountRunner(pose_count=1)
    pipeline = ReconstructionPipeline(settings, command_runner=runner)

    record = pipeline.run(name="low poses", input_dir=make_input_dir(tmp_path), mode="standard")

    assert record.status == "FAILED"
    assert record.error_code.startswith("E104")
    assert record.pose_count == 1


def test_windows_access_violation_retries_with_stable_training_profile(tmp_path: Path) -> None:
    runner = AccessViolationTrainingRunner(retry_succeeds=True)
    pipeline = ReconstructionPipeline(make_settings(tmp_path), command_runner=runner)

    record = pipeline.run(name="stable retry", input_dir=make_input_dir(tmp_path), mode="standard")

    train_calls = [call for call in runner.calls if call[0] == "ns-train"]
    assert record.status == "COMPLETED"
    assert len(train_calls) == 2
    assert "--pipeline.datamanager.cache-images" in train_calls[1]
    assert train_calls[1][train_calls[1].index("--pipeline.model.camera-optimizer.mode") + 1] == "off"
    log_text = Path(record.log_file).read_text(encoding="utf-8")
    assert "Retrying with stable training profile" in log_text


def test_windows_access_violation_retry_failure_reports_e204(tmp_path: Path) -> None:
    runner = AccessViolationTrainingRunner(retry_succeeds=False)
    pipeline = ReconstructionPipeline(make_settings(tmp_path), command_runner=runner)

    record = pipeline.run(name="stable retry fails", input_dir=make_input_dir(tmp_path), mode="standard")

    train_calls = [call for call in runner.calls if call[0] == "ns-train"]
    assert record.status == "FAILED"
    assert record.error_code.startswith("E204")
    assert len(train_calls) == 2
