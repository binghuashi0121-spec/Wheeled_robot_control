from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Sequence
import shutil

from .environment import build_reconstruction_env, wrap_with_windows_dev_shell
from .models import CommandResult


class CommandRunner:
    """Run external commands while streaming stdout/stderr into the job log."""

    def run(
        self,
        args: Sequence[str],
        log_file: Path,
        *,
        cancel_event: threading.Event | None = None,
        on_pid: Callable[[int], None] | None = None,
    ) -> CommandResult:
        command = [str(part) for part in args]
        stdout_lines: list[str] = []
        stderr_lines: list[str] = []
        log_file.parent.mkdir(parents=True, exist_ok=True)
        env = build_reconstruction_env()
        executable = shutil.which(command[0], path=env.get("PATH"))
        if executable is None:
            message = f"not found: {command[0]}"
            self._append_log(log_file, f"[ERROR] Command not found: {command[0]}\n{message}")
            return CommandResult(command, -1, "", message, None, not_found=True)
        popen_args = wrap_with_windows_dev_shell(command, executable, env)
        wrapper_script = self._wrapper_script_path(popen_args)

        try:
            process = subprocess.Popen(
                popen_args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                shell=False,
                env=env,
            )
        except FileNotFoundError as exc:
            message = str(exc)
            self._append_log(log_file, f"[ERROR] Command not found: {command[0]}\n{message}")
            return CommandResult(command, -1, "", message, None, not_found=True)

        if on_pid:
            on_pid(process.pid)
        self._append_log(log_file, f"[COMMAND] {' '.join(command)}\n[PID] {process.pid}")
        if popen_args != command:
            self._append_log(log_file, f"[COMMAND_WRAPPED] {' '.join(popen_args[:4])} ...")

        threads = [
            threading.Thread(
                target=self._read_stream,
                args=(process.stdout, "STDOUT", log_file, stdout_lines),
                daemon=True,
            ),
            threading.Thread(
                target=self._read_stream,
                args=(process.stderr, "STDERR", log_file, stderr_lines),
                daemon=True,
            ),
        ]
        for thread in threads:
            thread.start()

        cancelled = False
        while process.poll() is None:
            if cancel_event and cancel_event.is_set():
                cancelled = True
                self._append_log(log_file, "[INFO] Cancellation requested. Terminating process.")
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self._append_log(log_file, "[WARN] Process did not terminate. Killing process.")
                    process.kill()
                break
            time.sleep(0.2)

        return_code = process.wait()
        for thread in threads:
            thread.join(timeout=5)

        self._append_log(log_file, f"[EXIT] return_code={return_code}")
        if wrapper_script:
            try:
                wrapper_script.unlink(missing_ok=True)
            except OSError as exc:
                self._append_log(log_file, f"[WARN] Failed to remove temporary runner script: {exc}")
        return CommandResult(
            command,
            return_code,
            "".join(stdout_lines),
            "".join(stderr_lines),
            process.pid,
            cancelled=cancelled,
        )

    @staticmethod
    def _read_stream(stream: object, label: str, log_file: Path, sink: list[str]) -> None:
        if stream is None:
            return
        for line in stream:  # type: ignore[operator]
            text = str(line)
            sink.append(text)
            CommandRunner._append_log(log_file, f"[{label}] {text.rstrip()}")

    @staticmethod
    def _append_log(log_file: Path, line: str) -> None:
        with log_file.open("a", encoding="utf-8", errors="replace") as handle:
            handle.write(line.rstrip("\n") + "\n")

    @staticmethod
    def _wrapper_script_path(popen_args: Sequence[str]) -> Path | None:
        if len(popen_args) < 4:
            return None
        if Path(popen_args[0]).name.lower() != "cmd.exe":
            return None
        candidate = Path(popen_args[3])
        if candidate.name.startswith("3dgs_runner_") and candidate.suffix.lower() == ".cmd":
            return candidate
        return None
