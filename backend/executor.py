"""Ejecución controlada de herramientas de desarrollo dentro de un proyecto."""

from __future__ import annotations

import os
import resource
import shlex
import subprocess
from pathlib import Path

MAX_SECONDS = 30
MAX_OUTPUT = 128 * 1024
ALLOWED_EXECUTABLES = {"python", "python3", "node", "dart", "flutter", "pytest", "git"}
BLOCKED_ARGUMENTS = {
    "rm", "sudo", "su", "shutdown", "reboot", "mkfs", "dd", "docker", "podman",
    "git push", "git reset --hard", "git clean", ">", "<", "|", ";", "&&", "||",
}


class ExecutionError(ValueError):
    pass


def _limits() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (MAX_SECONDS, MAX_SECONDS + 1))
    resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024 * 1024, 2 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NPROC, (32, 32))


def validate_command(command: str) -> list[str]:
    if not isinstance(command, str) or not command.strip() or len(command) > 2000:
        raise ExecutionError("La orden es obligatoria y no puede superar 2000 caracteres.")
    lowered = command.lower()
    if any(pattern in lowered for pattern in BLOCKED_ARGUMENTS):
        raise ExecutionError("La orden contiene una operación no permitida.")
    try:
        argv = shlex.split(command, posix=True)
    except ValueError as exc:
        raise ExecutionError(f"Orden inválida: {exc}") from exc
    if not argv or Path(argv[0]).name not in ALLOWED_EXECUTABLES:
        raise ExecutionError("Ejecutable no permitido. Usa python3, node, dart, flutter, pytest o git de lectura.")
    if any(arg.startswith("/") or ".." in Path(arg).parts for arg in argv[1:]):
        raise ExecutionError("Los argumentos no pueden acceder fuera del proyecto.")
    if argv[0] == "git" and (len(argv) < 2 or argv[1] not in {"status", "diff", "log"}):
        raise ExecutionError("Git solo permite status, diff y log en esta fase.")
    return argv


def execute(command: str, workspace: Path) -> dict[str, object]:
    argv = validate_command(command)
    root = workspace.resolve()
    if not root.is_dir():
        raise ExecutionError("El workspace no existe.")
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(root),
        "PYTHONNOUSERSITE": "1",
        "PYTHONUNBUFFERED": "1",
    }
    try:
        process = subprocess.Popen(
            argv,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            shell=False,
            preexec_fn=_limits,
        )
        stdout, stderr = process.communicate(timeout=MAX_SECONDS)
        return {
            "command": argv,
            "returncode": process.returncode,
            "stdout": stdout[-MAX_OUTPUT:],
            "stderr": stderr[-MAX_OUTPUT:],
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        process.kill()
        remaining_stdout, remaining_stderr = process.communicate()
        return {
            "command": argv,
            "returncode": None,
            "stdout": (remaining_stdout or exc.stdout or "")[-MAX_OUTPUT:] if isinstance(remaining_stdout or exc.stdout or "", str) else "",
            "stderr": (remaining_stderr or exc.stderr or "")[-MAX_OUTPUT:] if isinstance(remaining_stderr or exc.stderr or "", str) else "",
            "timed_out": True,
        }