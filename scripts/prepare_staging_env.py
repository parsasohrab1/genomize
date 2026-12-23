#!/usr/bin/env python3
"""Create an ignored local staging environment with unique demo credentials."""

from __future__ import annotations

import os
import re
import secrets
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    "STAGING_POSTGRES_PASSWORD", "DATABASE_URL", "S3_ACCESS_KEY", "S3_SECRET_KEY",
    "SECRET_KEY", "ENCRYPTION_KEY", "GENOMIZE_DEMO_ADMIN_PASSWORD",
    "GENOMIZE_DEMO_CLINICIAN_PASSWORD", "GENOMIZE_DEMO_GENETICIST_PASSWORD",
    "GENOMIZE_DEMO_LAB_PASSWORD",
}
PLACEHOLDER = re.compile(r"__[A-Z_]+__")


def values_from(text: str) -> dict[str, str]:
    return dict(
        line.split("=", 1) for line in text.splitlines()
        if line and not line.startswith("#") and "=" in line
    )


def validate(text: str) -> None:
    values = values_from(text)
    if any(not values.get(key) or PLACEHOLDER.search(values[key]) for key in REQUIRED):
        raise ValueError("Staging environment is incomplete; see the operator guide for migration.")
    if unquote(urlsplit(values["DATABASE_URL"]).password or "") != values["STAGING_POSTGRES_PASSWORD"]:
        raise ValueError("The staging database URL and container password must match.")
    if values.get("APP_ENV") != "staging":
        raise ValueError("The staging environment must set APP_ENV=staging.")


def render(template: str) -> str:
    replacements = {key: secrets.token_hex(24) for key in set(PLACEHOLDER.findall(template))}
    for key, value in replacements.items():
        template = template.replace(key, value)
    validate(template)
    return template


def prepare(root: Path = ROOT) -> bool:
    template = (root / ".env.staging.example").read_text(encoding="utf-8")
    target = root / ".env.staging"
    if target.exists():
        # Existing credentials and database volumes must not be silently changed.
        validate(target.read_text(encoding="utf-8"))
        return False

    text = render(template)
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(text)
    return True


def main() -> int:
    try:
        created = prepare()
    except (OSError, ValueError) as exc:
        print(f"Cannot prepare staging environment: {exc}")
        return 1
    print("Created local staging environment." if created else "Using existing staging environment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
