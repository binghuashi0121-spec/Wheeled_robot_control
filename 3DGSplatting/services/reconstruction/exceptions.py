from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


WINDOWS_ACCESS_VIOLATION_RETURN_CODE = 3221225477


@dataclass(frozen=True)
class ErrorDefinition:
    code: str
    name: str
    message_zh: str


ERRORS: dict[str, ErrorDefinition] = {
    "E001": ErrorDefinition("E001", "INPUT_PATH_NOT_FOUND", "输入图片目录不存在。"),
    "E002": ErrorDefinition("E002", "NO_IMAGES_FOUND", "没有找到支持的图片文件。"),
    "E003": ErrorDefinition("E003", "INSUFFICIENT_VALID_IMAGES", "有效图片数量不足。"),
    "E004": ErrorDefinition("E004", "INVALID_ZIP_FILE", "ZIP 文件无效或无法解压。"),
    "E101": ErrorDefinition("E101", "NS_PROCESS_DATA_NOT_FOUND", "未找到 ns-process-data 命令。"),
    "E102": ErrorDefinition("E102", "COLMAP_PROCESS_FAILED", "图片处理或 COLMAP 位姿求解失败。"),
    "E104": ErrorDefinition("E104", "INSUFFICIENT_POSES", "COLMAP 位姿成功率不足，可用相机位姿过少。"),
    "E201": ErrorDefinition("E201", "NS_TRAIN_NOT_FOUND", "未找到 ns-train 命令。"),
    "E202": ErrorDefinition("E202", "TRAINING_FAILED", "Splatfacto 训练失败。"),
    "E203": ErrorDefinition("E203", "CUDA_OUT_OF_MEMORY", "CUDA 显存不足。"),
    "E204": ErrorDefinition("E204", "WINDOWS_ACCESS_VIOLATION", "Windows 下 Splatfacto/CUDA/gsplat 训练进程访问冲突。"),
    "E301": ErrorDefinition("E301", "CONFIG_NOT_FOUND", "训练结果中没有找到 config.yml。"),
    "E302": ErrorDefinition("E302", "EXPORT_FAILED", "Gaussian Splat 导出失败。"),
    "E303": ErrorDefinition("E303", "PLY_NOT_FOUND", "没有找到有效的 .ply 结果文件。"),
    "E401": ErrorDefinition("E401", "TASK_ALREADY_RUNNING", "已有重建任务正在运行。"),
    "E499": ErrorDefinition("E499", "TASK_CANCELLED", "任务已取消。"),
}


def error_name(code: str) -> str:
    return ERRORS.get(code, ErrorDefinition(code, "UNKNOWN", "发生未知错误。")).name


def user_message(code: str, detail: str | None = None) -> str:
    base = ERRORS.get(code, ErrorDefinition(code, "UNKNOWN", "发生未知错误。")).message_zh
    return f"{base} {detail}" if detail else base


class ReconstructionError(Exception):
    """Structured pipeline error that can be written to job.json and shown in GUI."""

    def __init__(
        self,
        code: str,
        detail: str | None = None,
        *,
        stage: str | None = None,
        command: Sequence[str] | None = None,
        return_code: int | None = None,
        stderr: str | None = None,
    ) -> None:
        super().__init__(user_message(code, detail))
        self.code = code
        self.name = error_name(code)
        self.detail = detail
        self.stage = stage
        self.command = list(command) if command is not None else None
        self.return_code = return_code
        self.stderr = stderr
        self.user_message = user_message(code, detail)


def detect_command_error(stage: str, args: Sequence[str], return_code: int, stderr: str) -> ReconstructionError:
    lowered = stderr.lower()
    if "out of memory" in lowered or "cuda error: out of memory" in lowered or "cuda out of memory" in lowered:
        return ReconstructionError("E203", stage=stage, command=args, return_code=return_code, stderr=stderr)
    if stage == "PROCESSING":
        return ReconstructionError("E102", stage=stage, command=args, return_code=return_code, stderr=stderr)
    if stage == "TRAINING":
        if return_code == WINDOWS_ACCESS_VIOLATION_RETURN_CODE:
            return ReconstructionError("E204", stage=stage, command=args, return_code=return_code, stderr=stderr)
        return ReconstructionError("E202", stage=stage, command=args, return_code=return_code, stderr=stderr)
    if stage == "EXPORTING":
        return ReconstructionError("E302", stage=stage, command=args, return_code=return_code, stderr=stderr)
    return ReconstructionError("E302", stage=stage, command=args, return_code=return_code, stderr=stderr)
