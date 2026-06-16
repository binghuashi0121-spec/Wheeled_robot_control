from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ColmapAttemptSettings:
    name: str
    matching_method: str | None = None
    camera_type: str | None = None
    sfm_tool: str | None = None
    feature_type: str | None = None
    matcher_type: str | None = None


@dataclass(frozen=True)
class ModeSettings:
    label: str
    description: str
    expected_time: str
    max_num_iterations: int
    matching_method: str = "vocab_tree"
    num_downscales: int | None = None
    resolution_schedule: int | None = None
    cull_alpha_thresh: float | None = None
    densify_grad_thresh: float | None = None
    camera_optimizer_mode: str | None = None
    colmap_attempts: tuple[ColmapAttemptSettings, ...] = ()


@dataclass(frozen=True)
class TrainingStableRetrySettings:
    enabled: bool = True
    cache_images: str = "cpu"
    camera_res_scale_factor: float = 0.5
    num_downscales: int = 2
    resolution_schedule: int = 300
    camera_optimizer_mode: str = "off"


DEFAULT_MODES: dict[str, ModeSettings] = {
    "test": ModeSettings(
        label="测试模式",
        description="最快验证完整链路，只用于确认流程可跑通。",
        expected_time="约 1-3 分钟",
        max_num_iterations=1,
        matching_method="vocab_tree",
    ),
    "standard": ModeSettings(
        label="标准模式",
        description="推荐日常自测，优先稳定，明显优于测试模式。",
        expected_time="约 10-20 分钟",
        max_num_iterations=1500,
        matching_method="sequential",
        num_downscales=1,
        resolution_schedule=500,
        camera_optimizer_mode="SO3xR3",
    ),
    "high": ModeSettings(
        label="高质量模式",
        description="更清晰的主体和轮廓，适合确认最终效果。",
        expected_time="约 30-60 分钟",
        max_num_iterations=5000,
        matching_method="exhaustive",
        num_downscales=1,
        resolution_schedule=1000,
        cull_alpha_thresh=0.05,
        camera_optimizer_mode="SO3xR3",
    ),
    "ultra": ModeSettings(
        label="极致模式",
        description="尽量追求质量，耗时和显存压力最大。",
        expected_time="约 1-3 小时",
        max_num_iterations=15000,
        matching_method="exhaustive",
        num_downscales=0,
        resolution_schedule=1500,
        cull_alpha_thresh=0.02,
        densify_grad_thresh=0.0006,
        camera_optimizer_mode="SO3xR3",
    ),
}


@dataclass(frozen=True)
class ReconstructionSettings:
    root_dir: Path = PROJECT_ROOT
    jobs_dir: Path = PROJECT_ROOT / "data" / "jobs"
    min_valid_images: int = 20
    min_width: int = 32
    min_height: int = 32
    blur_variance_threshold: float = 60.0
    dark_mean_threshold: float = 8.0
    bright_mean_threshold: float = 247.0
    min_pose_ratio: float = 0.7
    min_pose_count: int = 20
    ns_process_data: str = "ns-process-data"
    ns_train: str = "ns-train"
    ns_export: str = "ns-export"
    train_vis: str = "tensorboard"
    process_fallback_matching_methods: tuple[str, ...] = ("sequential", "exhaustive", "vocab_tree")
    training_stable_retry: TrainingStableRetrySettings = TrainingStableRetrySettings()
    modes: dict[str, ModeSettings] | None = None

    def mode_settings(self, mode: str) -> ModeSettings:
        normalized = "test" if mode == "fast" else mode
        all_modes = self.modes or DEFAULT_MODES
        return all_modes.get(normalized, all_modes["standard"])

    @classmethod
    def from_yaml(cls, path: Path | None = None) -> "ReconstructionSettings":
        config_path = path or PROJECT_ROOT / "configs" / "reconstruction.yaml"
        if not config_path.exists():
            return cls()
        data = _read_simple_yaml(config_path)
        root_dir = Path(data.get("root_dir", PROJECT_ROOT)).resolve()
        jobs_dir = Path(data.get("jobs_dir", root_dir / "data" / "jobs")).resolve()
        return cls(
            root_dir=root_dir,
            jobs_dir=jobs_dir,
            min_valid_images=int(data.get("min_valid_images", 20)),
            min_width=int(data.get("min_width", 32)),
            min_height=int(data.get("min_height", 32)),
            blur_variance_threshold=float(data.get("blur_variance_threshold", 60.0)),
            dark_mean_threshold=float(data.get("dark_mean_threshold", 8.0)),
            bright_mean_threshold=float(data.get("bright_mean_threshold", 247.0)),
            min_pose_ratio=float(data.get("min_pose_ratio", 0.7)),
            min_pose_count=int(data.get("min_pose_count", 20)),
            ns_process_data=str(data.get("ns_process_data", "ns-process-data")),
            ns_train=str(data.get("ns_train", "ns-train")),
            ns_export=str(data.get("ns_export", "ns-export")),
            train_vis=str(data.get("train_vis", "tensorboard")),
            process_fallback_matching_methods=_string_tuple(
                data.get("process_fallback_matching_methods", ("sequential", "exhaustive", "vocab_tree"))
            ),
            training_stable_retry=_read_training_stable_retry(data.get("training_stable_retry", {})),
            modes=_read_modes(data.get("modes", {})),
        )


def _read_simple_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml  # type: ignore

        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return dict(loaded)
    except ModuleNotFoundError:
        data: dict[str, Any] = {}
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line or ":" not in line:
                continue
            key, value = line.split(":", 1)
            data[key.strip()] = value.strip().strip("'\"")
        return data


def _read_modes(raw_modes: object) -> dict[str, ModeSettings]:
    modes = dict(DEFAULT_MODES)
    if not isinstance(raw_modes, dict):
        return modes
    for name, raw in raw_modes.items():
        if not isinstance(raw, dict):
            continue
        default = modes.get(str(name), DEFAULT_MODES["standard"])
        modes[str(name)] = ModeSettings(
            label=str(raw.get("label", default.label)),
            description=str(raw.get("description", default.description)),
            expected_time=str(raw.get("expected_time", default.expected_time)),
            max_num_iterations=int(raw.get("max_num_iterations", default.max_num_iterations)),
            matching_method=str(raw.get("matching_method", default.matching_method)),
            num_downscales=_optional_int(raw.get("num_downscales", default.num_downscales)),
            resolution_schedule=_optional_int(raw.get("resolution_schedule", default.resolution_schedule)),
            cull_alpha_thresh=_optional_float(raw.get("cull_alpha_thresh", default.cull_alpha_thresh)),
            densify_grad_thresh=_optional_float(raw.get("densify_grad_thresh", default.densify_grad_thresh)),
            camera_optimizer_mode=_optional_str(raw.get("camera_optimizer_mode", default.camera_optimizer_mode)),
            colmap_attempts=_read_colmap_attempts(raw.get("colmap_attempts", default.colmap_attempts)),
        )
    return modes


def _read_colmap_attempts(raw_attempts: object) -> tuple[ColmapAttemptSettings, ...]:
    if not isinstance(raw_attempts, (list, tuple)):
        return ()
    attempts: list[ColmapAttemptSettings] = []
    for index, raw in enumerate(raw_attempts, start=1):
        if not isinstance(raw, dict):
            continue
        matching_method = _optional_str(raw.get("matching_method"))
        camera_type = _optional_str(raw.get("camera_type"))
        name = str(raw.get("name") or "_".join(part for part in (matching_method, camera_type) if part) or f"attempt_{index}")
        attempts.append(
            ColmapAttemptSettings(
                name=name,
                matching_method=matching_method,
                camera_type=camera_type,
                sfm_tool=_optional_str(raw.get("sfm_tool")),
                feature_type=_optional_str(raw.get("feature_type")),
                matcher_type=_optional_str(raw.get("matcher_type")),
            )
        )
    return tuple(attempts)


def _read_training_stable_retry(raw: object) -> TrainingStableRetrySettings:
    if not isinstance(raw, dict):
        return TrainingStableRetrySettings()
    default = TrainingStableRetrySettings()
    return TrainingStableRetrySettings(
        enabled=_optional_bool(raw.get("enabled", default.enabled)),
        cache_images=str(raw.get("cache_images", default.cache_images)),
        camera_res_scale_factor=float(raw.get("camera_res_scale_factor", default.camera_res_scale_factor)),
        num_downscales=int(raw.get("num_downscales", default.num_downscales)),
        resolution_schedule=int(raw.get("resolution_schedule", default.resolution_schedule)),
        camera_optimizer_mode=_mode_string(raw.get("camera_optimizer_mode", default.camera_optimizer_mode)),
    )


def _string_tuple(value: object) -> tuple[str, ...]:
    if isinstance(value, (list, tuple)):
        return tuple(str(item) for item in value if str(item))
    if isinstance(value, str):
        return tuple(part.strip() for part in value.split(",") if part.strip())
    return ()


def _optional_int(value: object) -> int | None:
    return None if value in (None, "") else int(value)


def _optional_float(value: object) -> float | None:
    return None if value in (None, "") else float(value)


def _optional_str(value: object) -> str | None:
    if value is False:
        return "off"
    return None if value in (None, "") else str(value)


def _optional_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() not in {"", "0", "false", "no", "off"}


def _mode_string(value: object) -> str:
    if value is False:
        return "off"
    return str(value)
