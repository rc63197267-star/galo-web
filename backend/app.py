#!/usr/bin/env python3
"""Backend mínimo local/remoto de Agente IA Galo.

Es una base de FASE 3/7, no un servidor de producción. Integra el Codex CLI
oficial mediante device code de ChatGPT y expone operaciones de autenticación,
proyectos, archivos, tareas y ejecución controlada.
"""

from __future__ import annotations

import argparse
import json
import secrets
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from executor import ExecutionError, execute
from codex_cli import CodexCliError, CodexCliManager

ROOT = Path(__file__).resolve().parent
DATA_ROOT = ROOT / "data"
STATE_FILE = DATA_ROOT / "state.json"
MAX_BODY = 2 * 1024 * 1024
MAX_FILE = 512 * 1024

LOCK = threading.RLock()
USERS: dict[str, dict[str, str]] = {}
TOKENS: dict[str, str] = {}
PROJECTS: dict[str, dict[str, Any]] = {}
TASKS: dict[str, dict[str, Any]] = {}
CODEX = CodexCliManager(DATA_ROOT / "codex")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_name(value: str) -> str:
    clean = "".join(ch for ch in value.strip() if ch.isalnum() or ch in "-_ ")
    return clean[:80].strip() or "Proyecto"


def project_path(project: dict[str, Any], relative: str = "") -> Path:
    root = Path(project["root"]).resolve()
    candidate = (root / relative).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError("La ruta sale del proyecto.")
    return candidate


def event(task: dict[str, Any], event_name: str, **values: Any) -> dict[str, Any]:
    task["sequence"] += 1
    item = {
        "event": event_name,
        "task_id": task["id"],
        "project_id": task["project_id"],
        "sequence": task["sequence"],
        "at": now(),
        **values,
    }
    task["events"].append(item)
    return item


def save_state() -> None:
    """Guarda metadatos; los tokens se mantienen solo en memoria."""
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    state = {
        "users": USERS,
        "projects": PROJECTS,
        "tasks": TASKS,
    }
    temporary = STATE_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    temporary.replace(STATE_FILE)


def load_state() -> None:
    if not STATE_FILE.is_file():
        return
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        USERS.update(state.get("users", {}))
        PROJECTS.update(state.get("projects", {}))
        TASKS.update(state.get("tasks", {}))
        for task in TASKS.values():
            if task.get("status") in {"planning", "executing", "testing", "fixing"}:
                task["status"] = "failed"
                event(task, "task.failed", phase="failed", message="La tarea fue interrumpida por un reinicio del backend.")
    except (OSError, TypeError, ValueError, json.JSONDecodeError):
        # Un estado corrupto no debe impedir que el servicio de salud arranque.
        print("[galo-api] estado persistido no válido; se inicia sin restaurarlo")


def run_approved_task(task_id: str) -> None:
    """Worker deliberadamente no destructivo mientras no exista sandbox."""
    with LOCK:
        task = TASKS.get(task_id)
        if not task or task["status"] != "queued":
            return
        task["status"] = "executing"
        event(task, "task.phase", phase="executing", message="Worker seguro iniciado; no se ejecutan comandos en esta fase.")
        event(task, "tool.finished", phase="testing", tool="safe_noop", output="Sin cambios: terminal, Git y Codex requieren sus workers aislados.")
        task["status"] = "completed"
        event(task, "task.completed", phase="completed", message="Tarea completada sin modificar archivos.")
        save_state()


def queue_task(task_id: str) -> None:
    threading.Thread(target=run_approved_task, args=(task_id,), daemon=True).start()


class GaloHandler(BaseHTTPRequestHandler):
    server_version = "AgenteIAGalo/0.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        # Evita imprimir tokens o cuerpos de solicitudes.
        print(f"[galo-api] {self.address_string()} - {fmt % args}")

    def send_json(self, status: int, value: Any) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            # El cliente puede cancelar una respuesta de error después de
            # recibir sus cabeceras; no debe generar ruido en el worker.
            pass

    def error(self, status: int, code: str, message: str) -> None:
        self.send_json(status, {"request_id": self.headers.get("X-Request-ID", str(uuid.uuid4())), "code": code, "message": message})

    def read_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_BODY:
            raise ValueError("El cuerpo de la solicitud es demasiado grande.")
        raw = self.rfile.read(length) if length else b"{}"
        value = json.loads(raw.decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("Se esperaba un objeto JSON.")
        return value

    def user_id(self) -> str | None:
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        with LOCK:
            return TOKENS.get(header[7:].strip())

    def require_user(self) -> str | None:
        user = self.user_id()
        if not user:
            self.error(401, "unauthorized", "Sesión inválida o ausente.")
        return user

    def project_for_user(self, project_id: str, user: str) -> dict[str, Any] | None:
        project = PROJECTS.get(project_id)
        if not project or project["user_id"] != user:
            self.error(404, "project_not_found", "Proyecto no encontrado.")
            return None
        return project

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-Request-ID")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path == "/api/v1/health":
            return self.send_json(200, {"status": "ok", "service": "agente-ia-galo", "version": "v1", "codex": "not_configured"})
        if path == "/api/v1/me":
            user = self.require_user()
            if user:
                return self.send_json(200, {"id": user, "email": USERS[user]["email"]})
            return
        user = self.require_user()
        if not user:
            return
        if path == "/api/v1/projects":
            return self.send_json(200, [{k: p[k] for k in ("id", "name", "created_at")} for p in PROJECTS.values() if p["user_id"] == user])
        if path == "/api/v1/codex/status":
            status = CODEX.status(user)
            return self.send_json(200, status | {"model": "codex-cli"})
        parts = path.split("/")
        if len(parts) >= 6 and parts[3] == "projects" and parts[5] == "tree":
            project = self.project_for_user(parts[4], user)
            if project:
                return self.send_json(200, {"project_id": project["id"], "tree": self.tree(project_path(project))})
        if len(parts) >= 7 and parts[3] == "projects" and parts[5] == "files":
            project = self.project_for_user(parts[4], user)
            if project:
                relative = unquote("/".join(parts[6:]))
                try:
                    target = project_path(project, relative)
                    if not target.is_file() or target.stat().st_size > MAX_FILE:
                        return self.error(404, "file_not_found", "Archivo no encontrado o demasiado grande.")
                    return self.send_json(200, {"path": relative, "content": target.read_text(encoding="utf-8", errors="replace")})
                except (OSError, ValueError) as exc:
                    return self.error(400, "invalid_path", str(exc))
        if len(parts) == 4 and parts[3] == "tasks":
            return self.send_json(200, [self.task_summary(t) for t in TASKS.values() if t["user_id"] == user])
        if len(parts) == 5 and parts[3] == "tasks":
            task = TASKS.get(parts[4])
            if not task or task["user_id"] != user:
                return self.error(404, "task_not_found", "Tarea no encontrada.")
            return self.send_json(200, self.task_summary(task) | {"events": task["events"]})
        if len(parts) == 6 and parts[3] == "tasks" and parts[5] == "events":
            task = TASKS.get(parts[4])
            if not task or task["user_id"] != user:
                return self.error(404, "task_not_found", "Tarea no encontrada.")
            try:
                after = int(dict(item.split("=", 1) for item in parsed.query.split("&") if "=" in item).get("after", "0"))
            except ValueError:
                after = 0
            return self.send_json(200, [e for e in task["events"] if e["sequence"] > after])
        if len(parts) == 6 and parts[3] == "projects" and parts[5] == "terminal":
            project = self.project_for_user(parts[4], user)
            if project:
                return self.send_json(405, {"request_id": str(uuid.uuid4()), "code": "method_not_allowed", "message": "La terminal requiere POST."})
        self.error(404, "not_found", "Ruta no encontrada.")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            body = self.read_body()
        except (ValueError, json.JSONDecodeError) as exc:
            return self.error(400, "invalid_json", str(exc))
        if path == "/api/v1/auth/register":
            email = str(body.get("email", "")).strip().lower()
            if "@" not in email or len(email) > 200:
                return self.error(400, "invalid_email", "Introduce un correo válido.")
            with LOCK:
                user = next((uid for uid, item in USERS.items() if item["email"] == email), None)
                if not user:
                    user = str(uuid.uuid4())
                    USERS[user] = {"email": email}
                token = secrets.token_urlsafe(32)
                TOKENS[token] = user
            return self.send_json(201, {"token": token, "user": {"id": user, "email": email}})
        if path == "/api/v1/auth/anonymous":
            with LOCK:
                user = str(uuid.uuid4())
                USERS[user] = {"email": ""}
                token = secrets.token_urlsafe(32)
                TOKENS[token] = user
                save_state()
            return self.send_json(201, {"token": token, "user": {"id": user, "email": None}})
        user = self.require_user()
        if not user:
            return
        if path == "/api/v1/projects":
            name = safe_name(str(body.get("name", "")))
            project_id = str(uuid.uuid4())
            root = DATA_ROOT / "users" / user / "projects" / project_id
            root.mkdir(parents=True, exist_ok=False)
            project = {"id": project_id, "user_id": user, "name": name, "root": str(root), "created_at": now()}
            with LOCK:
                PROJECTS[project_id] = project
                save_state()
            return self.send_json(201, {k: project[k] for k in ("id", "name", "created_at")})
        parts = path.split("/")
        if len(parts) == 6 and parts[3] == "projects" and parts[5] == "tasks":
            project = self.project_for_user(parts[4], user)
            if not project:
                return
            instruction = str(body.get("instruction", "")).strip()
            if not instruction or len(instruction) > 10000:
                return self.error(400, "invalid_instruction", "La instrucción es obligatoria y tiene un límite de 10000 caracteres.")
            task_id = str(uuid.uuid4())
            task = {"id": task_id, "project_id": project["id"], "user_id": user, "instruction": instruction, "status": "planning", "sequence": 0, "events": [], "created_at": now()}
            with LOCK:
                TASKS[task_id] = task
                event(task, "task.created", phase="planning", message="Tarea recibida.")
                event(task, "task.plan", phase="awaiting_approval", message="El plan detallado se generará al conectar el orquestador.")
                task["status"] = "awaiting_approval"
                event(task, "task.approval_required", phase="awaiting_approval", message="La tarea requiere aprobación antes de ejecutar cambios.", approval_id=task_id)
                save_state()
            return self.send_json(202, self.task_summary(task) | {"events": task["events"]})
        if len(parts) == 6 and parts[3] == "tasks" and parts[5] == "approve":
            task = TASKS.get(parts[4])
            if not task or task["user_id"] != user:
                return self.error(404, "task_not_found", "Tarea no encontrada.")
            if task["status"] != "awaiting_approval":
                return self.error(409, "invalid_task_state", "La tarea no está esperando aprobación.")
            task["status"] = "queued"
            event(task, "task.phase", phase="queued", message="Aprobación recibida; esperando worker seguro.")
            save_state()
            queue_task(task["id"])
            return self.send_json(202, self.task_summary(task))
        if len(parts) == 6 and parts[3] == "projects" and parts[5] == "terminal":
            project = self.project_for_user(parts[4], user)
            if not project:
                return
            command = body.get("command")
            try:
                result = execute(command, project_path(project))
            except ExecutionError as exc:
                return self.error(400, "command_rejected", str(exc))
            return self.send_json(200, result)
        if len(parts) == 6 and parts[3] == "projects" and parts[5] == "chat":
            project = self.project_for_user(parts[4], user)
            if not project:
                return
            instruction = body.get("instruction")
            if not isinstance(instruction, str) or not instruction.strip():
                return self.error(400, "invalid_instruction", "La instrucción es obligatoria.")
            try:
                context = "\n".join(item["path"] for item in self.tree(project_path(project))[:200])
                result = CODEX.execute(user, project_path(project), f"Contexto de archivos (no ejecutes comandos fuera del workspace):\n{context}\n\n{instruction.strip()}")
                return self.send_json(200, {"model": "codex-cli", "output": result["stdout"], "returncode": result["returncode"], "stderr": result["stderr"]})
            except CodexCliError as exc:
                return self.error(503, "codex_unavailable", str(exc))
        if path == "/api/v1/codex/connect":
            try:
                return self.send_json(202, CODEX.start_device_login(user))
            except CodexCliError as exc:
                return self.error(503, "codex_unavailable", str(exc))
        if path == "/api/v1/codex/disconnect":
            try:
                return self.send_json(200, CODEX.logout(user))
            except CodexCliError as exc:
                return self.error(500, "codex_logout_failed", str(exc))
        self.error(404, "not_found", "Ruta no encontrada.")

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        user = self.require_user()
        if not user:
            return
        try:
            body = self.read_body()
        except (ValueError, json.JSONDecodeError) as exc:
            return self.error(400, "invalid_json", str(exc))
        parts = path.split("/")
        if len(parts) >= 7 and parts[3] == "projects" and parts[5] == "files":
            project = self.project_for_user(parts[4], user)
            if not project:
                return
            relative = unquote("/".join(parts[6:]))
            content = body.get("content")
            if not isinstance(content, str) or len(content.encode("utf-8")) > MAX_FILE:
                return self.error(400, "invalid_content", "El contenido debe ser texto y no superar 512 KiB.")
            try:
                target = project_path(project, relative)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                return self.send_json(200, {"path": relative, "saved": True, "bytes": len(content.encode("utf-8"))})
            except (OSError, ValueError) as exc:
                return self.error(400, "invalid_path", str(exc))
        self.error(404, "not_found", "Ruta no encontrada.")

    @staticmethod
    def tree(root: Path) -> list[dict[str, Any]]:
        result = []
        for path in sorted(root.rglob("*")):
            if ".git" in path.parts:
                continue
            relative = path.relative_to(root).as_posix()
            result.append({"path": relative, "type": "directory" if path.is_dir() else "file"})
        return result

    @staticmethod
    def task_summary(task: dict[str, Any]) -> dict[str, Any]:
        return {k: task[k] for k in ("id", "project_id", "instruction", "status", "sequence", "created_at")}


def main() -> None:
    parser = argparse.ArgumentParser(description="Backend mínimo de Agente IA Galo")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    load_state()
    print(f"Agente IA Galo API en http://{args.host}:{args.port}/api/v1/health")
    ThreadingHTTPServer((args.host, args.port), GaloHandler).serve_forever()


if __name__ == "__main__":
    main()