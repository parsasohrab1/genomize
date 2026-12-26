#!/usr/bin/env python3
"""Seed local staging accounts using generated, environment-provided passwords."""

import os
import uuid

from barekat_genomics.core.config import get_settings
from barekat_genomics.services.organization_service import OrganizationService
from barekat_genomics.core.database import SessionLocal
from barekat_genomics.core.security import hash_password
from barekat_genomics.models.user import User

DEMO_USERS = (
    ("admin@barekat.local", "System Administrator", "admin", "GENOMIZE_DEMO_ADMIN_PASSWORD"),
    ("clinician@barekat.local", "Demo Clinician", "clinician", "GENOMIZE_DEMO_CLINICIAN_PASSWORD"),
    ("geneticist@barekat.local", "Demo Geneticist", "geneticist", "GENOMIZE_DEMO_GENETICIST_PASSWORD"),
    ("lab@barekat.local", "Demo Technician", "lab_tech", "GENOMIZE_DEMO_LAB_PASSWORD"),
)


def seed() -> None:
    if get_settings().app_env != "staging":
        raise RuntimeError("Demo staging accounts may only be seeded in staging.")
    passwords = {key: os.environ.get(key) for *_, key in DEMO_USERS}
    if any(not value or len(value) < 24 for value in passwords.values()):
        raise RuntimeError("Prepare generated staging credentials before seeding accounts.")

    with SessionLocal() as db:
        org = OrganizationService(db).ensure_default()
        for email, name, role, key in DEMO_USERS:
            if db.query(User).filter(User.email == email).first():
                print(f"skip: {email} (exists)")
                continue
            db.add(User(
                id=uuid.uuid4(),
                organization_id=org.id,
                email=email,
                hashed_password=hash_password(passwords[key]),
                full_name=name,
                role=role,
                is_active=True,
            ))
            print(f"created: {email} ({role})")
        db.commit()


if __name__ == "__main__":
    seed()
