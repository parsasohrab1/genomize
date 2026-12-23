"""Database connection."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from barekat_genomics.core.config import get_settings
from barekat_genomics.core.database_url import normalize_database_url

settings = get_settings()
database_url = normalize_database_url(settings.database_url)

engine_options = {
    "pool_pre_ping": True,
    "echo": settings.debug,
}
# QueuePool sizing options are not accepted by SQLite's in-memory
# SingletonThreadPool. Keep production pool settings for server databases.
if not database_url.startswith("sqlite"):
    engine_options.update(pool_size=10, max_overflow=20)

engine = create_engine(database_url, **engine_options)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
