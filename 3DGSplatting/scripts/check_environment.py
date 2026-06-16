from __future__ import annotations

import importlib.util
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from services.reconstruction.environment import build_reconstruction_env, find_vcvars64, wrap_with_windows_dev_shell


def run_command(args: list[str], timeout: int = 10) -> dict[str, Any]:
    env = build_reconstruction_env()
    executable = shutil.which(args[0], path=env.get("PATH"))
    if executable is None:
        return {"available": False, "path": "", "return_code": None, "stdout": "", "stderr": "not found"}
    command = wrap_with_windows_dev_shell(args, executable, env)
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
        return {
            "available": True,
            "path": executable,
            "return_code": completed.returncode,
            "stdout": completed.stdout.strip(),
            "stderr": completed.stderr.strip(),
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "available": True,
            "path": executable,
            "return_code": None,
            "stdout": (exc.stdout or "").strip() if isinstance(exc.stdout, str) else "",
            "stderr": f"timed out after {timeout} seconds",
        }
    except Exception as exc:
        return {"available": True, "path": executable, "return_code": None, "stdout": "", "stderr": str(exc)}


def module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def torch_info() -> dict[str, Any]:
    if not module_available("torch"):
        return {"installed": False, "version": "", "cuda_available": False, "torch_cuda": "", "gpu_name": ""}
    try:
        import torch  # type: ignore

        cuda_available = bool(torch.cuda.is_available())
        return {
            "installed": True,
            "version": str(torch.__version__),
            "cuda_available": cuda_available,
            "torch_cuda": str(getattr(torch.version, "cuda", "") or ""),
            "gpu_name": torch.cuda.get_device_name(0) if cuda_available else "",
        }
    except Exception as exc:
        return {"installed": True, "error": str(exc), "cuda_available": False, "gpu_name": ""}


def nvidia_info() -> dict[str, Any]:
    result = run_command(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,driver_version", "--format=csv,noheader"], timeout=10)
    if not result["available"] or result["return_code"] != 0:
        return result
    lines = [line.strip() for line in result["stdout"].splitlines() if line.strip()]
    result["gpus"] = lines
    return result


def cuda_toolkit_info() -> dict[str, Any]:
    result = run_command(["nvcc", "--version"], timeout=30)
    result["cuda_home"] = build_reconstruction_env().get("CUDA_HOME", "")
    result["vcvars64"] = str(find_vcvars64() or "")
    result["cl"] = run_command(["cl"], timeout=10)
    return result


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    checks: dict[str, Any] = {
        "os": platform.platform(),
        "python_version": sys.version.replace("\n", " "),
        "python_executable": sys.executable,
        "project_dir": str(Path(__file__).resolve().parents[1]),
        "torch": torch_info(),
        "nvidia_smi": nvidia_info(),
        "opencv_installed": module_available("cv2"),
        "gradio_installed": module_available("gradio"),
        "pillow_installed": module_available("PIL"),
        "pyyaml_installed": module_available("yaml"),
        "pytest_installed": module_available("pytest"),
        "colmap": run_command(["colmap", "-h"], timeout=30),
        "ffmpeg": run_command(["ffmpeg", "-version"], timeout=10),
        "ns_process_data": run_command(["ns-process-data", "--help"], timeout=30),
        "ns_train": run_command(["ns-train", "--help"], timeout=30),
        "ns_export": run_command(["ns-export", "--help"], timeout=30),
        "cuda_toolkit": cuda_toolkit_info(),
    }

    missing: list[str] = []
    if not checks["torch"].get("installed"):
        missing.append("PyTorch")
    elif not checks["torch"].get("cuda_available"):
        missing.append("PyTorch CUDA support")
    if not checks["nvidia_smi"].get("available"):
        missing.append("nvidia-smi")
    if not checks["cuda_toolkit"].get("available") or checks["cuda_toolkit"].get("return_code") != 0:
        missing.append("CUDA Toolkit nvcc")
    if not checks["cuda_toolkit"].get("vcvars64"):
        missing.append("Visual Studio vcvars64.bat")
    for key, label in [
        ("opencv_installed", "OpenCV"),
        ("gradio_installed", "Gradio"),
        ("pillow_installed", "Pillow"),
        ("pyyaml_installed", "PyYAML"),
        ("pytest_installed", "pytest"),
    ]:
        if not checks[key]:
            missing.append(label)
    for key, label in [
        ("colmap", "COLMAP"),
        ("ffmpeg", "FFmpeg"),
        ("ns_process_data", "ns-process-data"),
        ("ns_train", "ns-train"),
        ("ns_export", "ns-export"),
    ]:
        if not checks[key].get("available") or checks[key].get("return_code") != 0:
            missing.append(label)

    checks["missing"] = missing
    checks["status"] = "READY" if not missing else "NOT READY"
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    print(checks["status"])
    if missing:
        print("Missing:")
        for item in missing:
            print(f"- {item}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
