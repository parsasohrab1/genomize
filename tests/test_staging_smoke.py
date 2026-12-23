"""Dependency-free checks for the staging smoke-test client."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from scripts.smoke_staging import SmokeFailure, smoke_check


class FakeStaging(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def respond(self, content_type, body):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.end_headers()
        self.wfile.write(body)

    def json_response(self, value):
        self.respond("application/json", json.dumps(value).encode())

    def do_GET(self):
        if self.path == "/api/v1/health/live":
            self.json_response({"status": "alive"})
        elif self.path in {"/api/v1/health", "/api/v1/health/ready"}:
            self.json_response({
                "status": self.server.health,
                "services": dict.fromkeys(("database", "redis", "storage", "celery"), "up"),
            })
        elif self.path == "/":
            self.respond("text/html", b'<div id="root"></div><script src="/assets/app.js"></script>')
        elif self.path == "/assets/app.js":
            self.respond(self.server.asset_type, b"console.log('demo')")
        elif self.path == "/api/v1/auth/me":
            if self.headers.get("Authorization") == "Bearer mock-token":
                self.json_response({"email": "demo@example.test"})
            else:
                self.send_error(401)
        else:
            self.send_error(404)

    def do_POST(self):
        form = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        if self.path == "/api/v1/auth/login" and form == {
            "username": ["demo@example.test"],
            "password": ["demo-password"],
        }:
            self.json_response({"access_token": "mock-token", "token_type": "bearer"})
        else:
            self.send_error(401)


class StagingSmokeTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeStaging)
        self.server.health = "healthy"
        self.server.asset_type = "text/javascript"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_healthy_stack(self):
        smoke_check(self.url)

    def test_degraded_dependencies_fail(self):
        self.server.health = "degraded"
        with self.assertRaisesRegex(SmokeFailure, "dependencies"):
            smoke_check(self.url)

    def test_html_fallback_is_not_a_javascript_asset(self):
        self.server.asset_type = "text/html"
        with self.assertRaisesRegex(SmokeFailure, "JavaScript"):
            smoke_check(self.url)

    def test_optional_login_and_me(self):
        smoke_check(self.url, email="demo@example.test", password="demo-password")

    def test_incomplete_login_configuration_fails(self):
        with self.assertRaisesRegex(SmokeFailure, "both"):
            smoke_check(self.url, email="demo@example.test")


if __name__ == "__main__":
    unittest.main()
