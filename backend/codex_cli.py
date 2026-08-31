"""Adaptador del Codex CLI oficial con autenticación de cuenta ChatGPT."""

from __future__ import annotations

import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Any

DEVICE_URL = "https://auth.openai.com/codex/device"
CODE_PATTERN = re.compile(r"\b([A-Z0-9]{4,6}-[A-Z0-9]{4,8})\b")


class CodexCliError(RuntimeError):
    pass


class CodexCliManager:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._logins: dict[str, dict[str, Any]] = {}

    def home(self, user_id: str) -> Path:
        home = (self.root / user_id).resolve()
        if home.parent != self.root.resolve():
            raise CodexCliError("Usuario inválido.")
        home.mkdir(parents=True, exist_ok=True)
        return home

    def start_device_login(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            current = self._logins.get(user_id)
            if current and current["process"].poll() is None:
                return self._login_status(user_id, current)
            process = subprocess.Popen(
                ["codex", "login", "--device-auth"],
                cwd=self.home(user_id),
                env=self._env(user_id),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            login = {"process": process, "output": "", "url": DEVICE_URL, "code": None}
            self._logins[user_id] = login
            threading.Thread(target=self._read_login_output, args=(user_id, login), daemon=True).start()
            return self._login_status(user_id, login)

    def status(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            login = self._logins.get(user_id)
            if login:
                return self._login_status(user_id, login)
            auth_file = self.home(user_id) / "auth.json"
            return {"status": "connected" if auth_file.is_file() else "not_connected", "url": None, "code": None}

    def logout(self, user_id: str) -> dict[str, str]:
        with self._lock:
            login = self._logins.pop(user_id, None)
            if login and login["process"].poll() is None:
                login["process"].terminate()
            auth_file = self.home(user_id) / "auth.json"
            if auth_file.is_file():
                try:
                    auth_file.unlink()
                except OSError as exc:
                    raise CodexCliError("No se pudo cerrar la sesión de Codex.") from exc
            return {"status": "not_connected"}

    def execute(self, user_id: str, workspace: Path, instruction: str) -> dict[str, Any]:
        if self.status(user_id)["status"] != "connected":
            raise CodexCliError("Conecta primero tu cuenta ChatGPT con el botón de conexión.")
        if not instruction.strip() or len(instruction) > 20_000:
            raise CodexCliError("La instrucción es obligatoria y no puede superar 20000 caracteres.")
        process = subprocess.run(
            ["codex", "exec", "--json", "--sandbox", "workspace-write", "--ask-for-approval", "on-request", instruction],
            cwd=workspace.resolve(),
            env=self._env(user_id),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        return {"returncode": process.returncode, "stdout": process.stdout[-200_000:], "stderr": process.stderr[-50_000:]}

    def _env(self, user_id: str) -> dict[str, str]:
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.home(user_id)), "CODEX_HOME": str(self.home(user_id))}
        return env

    def _read_login_output(self, user_id: str, login: dict[str, Any]) -> None:
        process = login["process"]
        assert process.stdout is not None
        for line in process.stdout:
            with self._lock:
                login["output"] += line
                match = CODE_PATTERN.search(line)
                if match and match.group(1) != "OPENAI-CODEX":
                    login["code"] = match.group(1)

    def _login_status(self, user_id: str, login: dict[str, Any]) -> dict[str, Any]:
        process = login["process"]
        auth_file = self.home(user_id) / "auth.json"
        if auth_file.is_file():
            return {"status": "connected", "url": None, "code": None}
        if process.poll() is not None:
            return {"status": "failed", "url": login["url"], "code": login["code"], "exit_code": process.returncode}
        return {"status": "awaiting_device_login", "url": login["url"], "code": login["code"]}