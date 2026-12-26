#!/usr/bin/env python3
"""Create default users for each RBAC role."""

import sys
from barekat_genomics.core.config import get_settings
import uuid

from barekat_genomics.services.organization_service import OrganizationService
from barekat_genomics.core.database import SessionLocal
from barekat_genomics.core.security import hash_password
from barekat_genomics.models.user import User

DEFAULT_USERS = [
    {
        "email": "clinician@barekat.local",
        "password": "clinician123",
        "full_name": "Dr. Ahmadi",
        "role": "clinician",
    },
    {
        "email": "geneticist@barekat.local",
        "password": "geneticist123",
        "full_name": "Dr. Rezaei",
        "role": "geneticist",
    },
    {
        "email": "lab@barekat.local",
        "password": "labtech123",
        "full_name": "Technician Karimi",
        "role": "lab_tech",
    },
    {
        "email": "admin@barekat.local",
        "password": "admin123",
        "full_name": "System Administrator",
        "role": "admin",
    },
]


def seed() -> None:
    if get_settings().app_env != "development":
        raise RuntimeError("Default accounts are limited to development")
    db = SessionLocal()
    try:
        org = OrganizationService(db).ensure_default()
        created = 0
        for spec in DEFAULT_USERS:
            existing = db.query(User).filter(User.email == spec["email"]).first()
            if existing:
                print(f"skip: {spec['email']} (exists)")
                continue
            user = User(
                id=uuid.uuid4(),
                organization_id=org.id,
                email=spec["email"],
                hashed_password=hash_password(spec["password"]),
                full_name=spec["full_name"],
                role=spec["role"],
                is_active=True,
            )
            db.add(user)
            created += 1
            print(f"created: {spec['email']} ({spec['role']})")
        db.commit()
        print(f"\nDone. {created} user(s) created.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
    sys.exit(0)
