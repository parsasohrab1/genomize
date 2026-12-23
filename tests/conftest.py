"""Pytest configuration with an SQLite test database and API coverage."""

import os
import uuid
from pathlib import Path

# before any application import
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("AUTH_ENABLED", "false")
os.environ.setdefault("PIPELINE_MODE", "simulated")
os.environ.setdefault("ANNOTATION_CACHE_ENABLED", "false")
os.environ.setdefault("METRICS_ENABLED", "true")
os.environ.setdefault("AUDIT_LOG_ENABLED", "true")
os.environ.setdefault("MODEL_PATH", str(Path(__file__).resolve().parents[1] / "data" / "models"))
os.environ.setdefault(
    "KNOWLEDGE_DIR",
    str(Path(__file__).resolve().parent / "fixtures" / "knowledge"),
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import barekat_genomics.models.annotation_cache
import barekat_genomics.models.api_key
import barekat_genomics.models.audit
import barekat_genomics.models.billing
import barekat_genomics.models.cohort
import barekat_genomics.models.knowledge_asset

# register the models for metadata
import barekat_genomics.models.organization
import barekat_genomics.models.patient
import barekat_genomics.models.pipeline
import barekat_genomics.models.report
import barekat_genomics.models.result_cache
import barekat_genomics.models.sample
import barekat_genomics.models.user
import barekat_genomics.models.variant  # noqa: F401
from barekat_genomics.api.main import create_app
from barekat_genomics.core.database import Base, get_db
from barekat_genomics.models.user import User

DEV_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


@pytest.fixture()
def db_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def db_session(db_engine):
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)
    session = TestingSessionLocal()
    from barekat_genomics.core.tenant import DEFAULT_ORG_NAME, DEFAULT_ORG_SLUG
    from barekat_genomics.models.organization import Organization, OrganizationMembership

    org = Organization(
        slug=DEFAULT_ORG_SLUG,
        name=DEFAULT_ORG_NAME,
        name_fa="Default organization",
        deployment_mode="saas",
        is_active=True,
    )
    session.add(org)
    session.flush()
    session.add(
        User(
            id=DEV_USER_ID,
            email="dev@barekat.local",
            hashed_password="unused",
            full_name="Dev Admin",
            role="admin",
            organization_id=org.id,
            is_active=True,
        )
    )
    session.flush()
    session.add(
        OrganizationMembership(
            organization_id=org.id,
            user_id=DEV_USER_ID,
            org_role="owner",
        )
    )
    session.commit()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_engine, db_session):
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()