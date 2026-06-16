from __future__ import annotations

import os
import platform
import sys
import tempfile
from pathlib import Path
from typing import Mapping, Sequence


def conda_env_root() -> Path:
    """Return the active Python environment root."""
    return Path(sys.prefix).resolve()


def find_vcvars64() -> Path | None:
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"),
        Path(r"C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def build_reconstruction_env(base: Mapping[str, str] | None = None) -> dict[str, str]:
    env = dict(base or os.environ)
    env_root = conda_env_root()
    path_entries = [
        env_root,
        env_root / "bin",
        env_root / "Scripts",
        env_root / "Library" / "bin",
        Path.home() / "Tools" / "bin",
        Path.home() / "Tools" / "colmap-3.9.1-cuda" / "bin",
    ]
    existing_path = env.get("PATH", "")
    env["PATH"] = os.pathsep.join(str(path) for path in path_entries if path.exists()) + os.pathsep + existing_path
    env["CUDA_HOME"] = str(env_root)
    env["CUDA_PATH"] = str(env_root)
    env["HOME"] = env.get("HOME") or str(Path.home())
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["TORCH_CUDA_ARCH_LIST"] = env.get("TORCH_CUDA_ARCH_LIST", "8.9")

    include_entries = [
        env_root / "Library" / "include",
        env_root / "Library" / "include" / "targets" / "x64",
    ]
    lib_entries = [
        env_root / "Lib" / "x64",
        env_root / "Library" / "lib",
        env_root / "Library" / "lib" / "x64",
    ]
    env["INCLUDE"] = os.pathsep.join(str(path) for path in include_entries if path.exists()) + os.pathsep + env.get("INCLUDE", "")
    env["LIB"] = os.pathsep.join(str(path) for path in lib_entries if path.exists()) + os.pathsep + env.get("LIB", "")
    nvcc_flags = [
        f"-I{env_root / 'Library' / 'include'}",
        f"-I{env_root / 'Library' / 'include' / 'targets' / 'x64'}",
    ]
    existing_nvcc_flags = env.get("NVCC_PREPEND_FLAGS", "")
    env["NVCC_PREPEND_FLAGS"] = " ".join(nvcc_flags + ([existing_nvcc_flags] if existing_nvcc_flags else []))
    return env


def should_use_windows_dev_shell(command: Sequence[str]) -> bool:
    if platform.system().lower() != "windows":
        return False
    if not command:
        return False
    executable = Path(str(command[0])).name.lower()
    return executable in {"ns-process-data", "ns-process-data.exe", "ns-train", "ns-train.exe", "ns-export", "ns-export.exe"}


def quote_cmd_arg(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def wrap_with_windows_dev_shell(command: Sequence[str], executable: str, env: Mapping[str, str]) -> list[str]:
    vcvars = find_vcvars64()
    if vcvars is None or not should_use_windows_dev_shell(command):
        return [executable, *[str(arg) for arg in command[1:]]]
    env_root = conda_env_root()
    path_prefix = os.pathsep.join(
        str(path)
        for path in [
            env_root,
            env_root / "bin",
            env_root / "Scripts",
            env_root / "Library" / "bin",
            Path.home() / "Tools" / "bin",
            Path.home() / "Tools" / "colmap-3.9.1-cuda" / "bin",
        ]
        if path.exists()
    )
    include_prefix = os.pathsep.join(
        str(path)
        for path in [
            env_root / "Library" / "include",
            env_root / "Library" / "include" / "targets" / "x64",
        ]
        if path.exists()
    )
    lib_prefix = os.pathsep.join(
        str(path)
        for path in [
            env_root / "Lib" / "x64",
            env_root / "Library" / "lib",
            env_root / "Library" / "lib" / "x64",
        ]
        if path.exists()
    )
    quoted_command = " ".join(quote_cmd_arg(part) for part in [executable, *[str(arg) for arg in command[1:]]])
    handle = tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        errors="replace",
        delete=False,
        prefix="3dgs_runner_",
        suffix=".cmd",
    )
    with handle:
        handle.write("@echo off\n")
        handle.write("chcp 65001 >nul\n")
        handle.write(f"call {quote_cmd_arg(str(vcvars))} >nul\n")
        handle.write(f"set {quote_cmd_arg('CUDA_HOME=' + str(env_root))}\n")
        handle.write(f"set {quote_cmd_arg('CUDA_PATH=' + str(env_root))}\n")
        handle.write(f"set {quote_cmd_arg('HOME=' + env.get('HOME', str(Path.home())))}\n")
        handle.write('set "PYTHONIOENCODING=utf-8"\n')
        handle.write('set "PYTHONUTF8=1"\n')
        handle.write(f"set {quote_cmd_arg('TORCH_CUDA_ARCH_LIST=' + env.get('TORCH_CUDA_ARCH_LIST', '8.9'))}\n")
        handle.write(f"set {quote_cmd_arg('NVCC_PREPEND_FLAGS=' + env.get('NVCC_PREPEND_FLAGS', ''))}\n")
        handle.write(f"set {quote_cmd_arg('INCLUDE=' + include_prefix + os.pathsep + '%INCLUDE%')}\n")
        handle.write(f"set {quote_cmd_arg('LIB=' + lib_prefix + os.pathsep + '%LIB%')}\n")
        handle.write(f"set {quote_cmd_arg('PATH=' + path_prefix + os.pathsep + '%PATH%')}\n")
        handle.write(f"{quoted_command}\n")
        handle.write("exit /b %ERRORLEVEL%\n")
    return ["cmd.exe", "/d", "/c", handle.name]
