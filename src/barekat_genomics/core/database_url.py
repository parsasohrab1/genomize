"""Database URL handling shared by the API and Alembic."""

def normalize_database_url(url: str) -> str:
    """Select the installed PostgreSQL driver for legacy, driverless URLs.

    SQLAlchemy releases can change the default selected by the bare
    PostgreSQL scheme. The application installs psycopg2-binary explicitly.
    Preserve deliberate driver choices and non-PostgreSQL URLs.
    """
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg2://" + url[len(prefix):]
    return url


def alembic_database_url(url: str) -> str:
    """Escape percent signs for Alembic's ConfigParser interpolation."""
    return normalize_database_url(url).replace("%", "%%")
