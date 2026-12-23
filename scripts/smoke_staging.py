#!/usr/bin/env python3
"""Check a local simulated staging deployment without patient data."""

from __future__ import annotations

import argparse
import json
import os
import time
from html.parser import HTMLParser
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class SmokeFailure(RuntimeError):
    """The application did not meet a staging smoke-check expectation."""


class DashboardHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.has_root = False
        self.asset = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id") == "root":
            self.has_root = True
        src = values.get("src")
        if tag == "script" and src and src.startswith("/assets/") and ".." not in src:
            self.asset = src


def fetch(
    base_url: str,
    path: str,
    timeout: float,
    *,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[str, bytes]:
    request = Request(base_url.rstrip("/") + path, data=data, headers=headers or {})
    with urlopen(request, timeout=timeout) as response:
        return response.headers.get_content_type(), response.read()


def get_json(base_url: str, path: str, timeout: float, **kwargs) -> dict:
    content_type, body = fetch(base_url, path, timeout, **kwargs)
    if content_type != "application/json":
        raise SmokeFailure(f"{path} did not return JSON")
    result = json.loads(body)
    if not isinstance(result, dict):
        raise SmokeFailure(f"{path} did not return a JSON object")
    return result


def smoke_check(
    base_url: str,
    timeout: float = 10,
    *,
    email: str | None = None,
    password: str | None = None,
) -> None:
    if (email is None) != (password is None):
        raise SmokeFailure("Set both smoke login environment variables or neither.")

    live = get_json(base_url, "/api/v1/health/live", timeout)
    if live.get("status") != "alive":
        raise SmokeFailure("API liveness check failed")

    ready = get_json(base_url, "/api/v1/health/ready", timeout)
    if ready.get("status") != "healthy":
        raise SmokeFailure("API dependencies are not healthy")
    full = get_json(base_url, "/api/v1/health", timeout)
    services = full.get("services", {})
    if not isinstance(services, dict) or full.get("status") != "healthy" or any(
        services.get(name) != "up" for name in ("database", "redis", "storage", "celery")
    ):
        raise SmokeFailure("Database, Redis, storage or Celery is not healthy")

    content_type, html = fetch(base_url, "/", timeout)
    parser = DashboardHTML()
    parser.feed(html.decode("utf-8"))
    if content_type != "text/html" or not parser.has_root or not parser.asset:
        raise SmokeFailure("The built dashboard is not being served")
    asset_type, asset = fetch(base_url, parser.asset, timeout)
    if not asset or asset_type not in {"application/javascript", "text/javascript", "application/x-javascript"}:
        raise SmokeFailure("The dashboard JavaScript asset is not being served")

    # Optional: CI can verify login on its fresh demo database. Reused local
    # deployments may have changed passwords and do not need this check.
    if email is not None and password is not None:
        auth = get_json(
            base_url,
            "/api/v1/auth/login",
            timeout,
            data=urlencode({"username": email, "password": password}).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        token = auth.get("access_token")
        if not isinstance(token, str) or not token or auth.get("token_type") != "bearer":
            raise SmokeFailure("Demo login did not issue an access token")
        user = get_json(
            base_url,
            "/api/v1/auth/me",
            timeout,
            headers={"Authorization": f"Bearer {token}"},
        )
        if user.get("email") != email:
            raise SmokeFailure("Authenticated user did not match the demo account")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--attempts", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=10)
    parser.add_argument("--demo-login", action="store_true", help="Check the generated admin account on a fresh staging database")
    args = parser.parse_args()
    if args.attempts < 1 or args.timeout <= 0:
        parser.error("attempts and timeout must be positive")

    email = os.getenv("GENOMIZE_SMOKE_EMAIL")
    password = os.getenv("GENOMIZE_SMOKE_PASSWORD")
    if args.demo_login:
        email = "admin@barekat.local"
        password = os.getenv("GENOMIZE_DEMO_ADMIN_PASSWORD")
    for attempt in range(1, args.attempts + 1):
        try:
            smoke_check(args.base_url, args.timeout, email=email, password=password)
        except (SmokeFailure, URLError, TimeoutError, ValueError, UnicodeError) as exc:
            print(f"Smoke check {attempt}/{args.attempts} failed: {exc}")
            if attempt < args.attempts:
                time.sleep(3)
        else:
            print("Staging smoke check passed (no clinical data used).")
            return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
