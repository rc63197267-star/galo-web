import json
import threading
import tempfile
import time
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import app
from codex_cli import DEVICE_URL, CodexCliManager


class BackendApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.GaloHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=2)

    def request(self, method, path, body=None, token=None):
        connection = HTTPConnection("127.0.0.1", self.base)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        connection.request(method, path, json.dumps(body or {}), headers)
        response = connection.getresponse()
        data = json.loads(response.read())
        connection.close()
        return response.status, data

    def test_health_register_project_file_and_approval_flow(self):
        status, health = self.request("GET", "/api/v1/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")

        status, login = self.request("POST", "/api/v1/auth/register", {"email": "test@example.com"})
        self.assertEqual(status, 201)
        token = login["token"]

        status, project = self.request("POST", "/api/v1/projects", {"name": "Demo"}, token)
        self.assertEqual(status, 201)
        project_id = project["id"]

        status, saved = self.request("PUT", f"/api/v1/projects/{project_id}/files/src/main.py", {"content": "print('ok')"}, token)
        self.assertEqual(status, 200)
        self.assertTrue(saved["saved"])

        status, file_data = self.request("GET", f"/api/v1/projects/{project_id}/files/src/main.py", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(file_data["content"], "print('ok')")

        status, task = self.request("POST", f"/api/v1/projects/{project_id}/tasks", {"instruction": "Analiza el proyecto", "mode": "plan"}, token)
        self.assertEqual(status, 202)
        self.assertEqual(task["status"], "awaiting_approval")
        task_id = task["id"]

        status, approved = self.request("POST", f"/api/v1/tasks/{task_id}/approve", {}, token)
        self.assertEqual(status, 202)
        self.assertIn(approved["status"], {"queued", "executing", "completed"})
        for _ in range(20):
            status, current = self.request("GET", f"/api/v1/tasks/{task_id}", token=token)
            if current["status"] == "completed":
                break
            time.sleep(0.01)
        self.assertEqual(status, 200)
        self.assertEqual(current["status"], "completed")
        self.assertEqual(current["events"][-1]["event"], "task.completed")

    def test_project_isolation(self):
        _, first = self.request("POST", "/api/v1/auth/register", {"email": "a@example.com"})
        _, second = self.request("POST", "/api/v1/auth/register", {"email": "b@example.com"})
        _, project = self.request("POST", "/api/v1/projects", {"name": "Privado"}, first["token"])
        status, _ = self.request("GET", f"/api/v1/projects/{project['id']}/tree", token=second["token"])
        self.assertEqual(status, 404)

    def test_workspace_rejects_parent_traversal(self):
        _, login = self.request("POST", "/api/v1/auth/register", {"email": "paths@example.com"})
        _, project = self.request("POST", "/api/v1/projects", {"name": "Rutas"}, login["token"])
        project_id = project["id"]
        status, _ = self.request("PUT", f"/api/v1/projects/{project_id}/files/..%2Foutside.txt", {"content": "no"}, login["token"])
        self.assertEqual(status, 400)

    def test_terminal_executes_allowed_code_and_blocks_shell(self):
        _, login = self.request("POST", "/api/v1/auth/register", {"email": "terminal@example.com"})
        _, project = self.request("POST", "/api/v1/projects", {"name": "Ejecución"}, login["token"])
        project_id = project["id"]
        self.request("PUT", f"/api/v1/projects/{project_id}/files/check.py", {"content": "print('ejecutado')"}, login["token"])
        status, result = self.request("POST", f"/api/v1/projects/{project_id}/terminal", {"command": "python3 check.py"}, login["token"])
        self.assertEqual(status, 200)
        self.assertEqual(result["returncode"], 0)
        self.assertIn("ejecutado", result["stdout"])
        status, rejected = self.request("POST", f"/api/v1/projects/{project_id}/terminal", {"command": "python3 check.py; rm -rf ."}, login["token"])
        self.assertEqual(status, 400)
        self.assertEqual(rejected["code"], "command_rejected")

    def test_chat_reports_missing_server_configuration(self):
        _, login = self.request("POST", "/api/v1/auth/register", {"email": "chat@example.com"})
        _, project = self.request("POST", "/api/v1/projects", {"name": "Chat"}, login["token"])
        status, response = self.request("POST", f"/api/v1/projects/{project['id']}/chat", {"instruction": "Crea una función"}, login["token"])
        self.assertEqual(status, 503)
        self.assertEqual(response["code"], "codex_unavailable")

    def test_state_round_trip_does_not_restore_tokens(self):
        app.DATA_ROOT.mkdir(parents=True, exist_ok=True)
        app.save_state()
        original_tokens = dict(app.TOKENS)
        app.TOKENS.clear()
        app.USERS.clear()
        app.PROJECTS.clear()
        app.TASKS.clear()
        app.load_state()
        self.assertEqual(app.TOKENS, {})
        self.assertEqual(app.USERS.get(login_user_email("test@example.com")), {"email": "test@example.com"})
        app.TOKENS.update(original_tokens)

    def test_codex_home_isolated_per_user(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = CodexCliManager(__import__("pathlib").Path(directory))
            first = manager.home("user-a")
            second = manager.home("user-b")
            self.assertNotEqual(first, second)
            self.assertEqual(manager.status("user-a")["status"], "not_connected")
            self.assertEqual(DEVICE_URL, "https://auth.openai.com/codex/device")

    def test_anonymous_session_does_not_require_email(self):
        status, result = self.request("POST", "/api/v1/auth/anonymous")
        self.assertEqual(status, 201)
        self.assertTrue(result["token"])
        self.assertIsNone(result["user"]["email"])


def login_user_email(email):
    return next(user_id for user_id, user in app.USERS.items() if user["email"] == email)


if __name__ == "__main__":
    unittest.main()