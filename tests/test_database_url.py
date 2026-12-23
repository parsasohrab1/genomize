"""Regression checks for explicit database dialect selection."""

import configparser
import unittest

from barekat_genomics.core.database_url import alembic_database_url, normalize_database_url


class DatabaseUrlTest(unittest.TestCase):
    def test_driverless_postgresql_uses_installed_driver(self):
        self.assertEqual(
            normalize_database_url("postgresql://db.example.test/demo"),
            "postgresql+psycopg2://db.example.test/demo",
        )

    def test_legacy_postgres_alias(self):
        self.assertEqual(
            normalize_database_url("postgres://db.example.test/demo"),
            "postgresql+psycopg2://db.example.test/demo",
        )

    def test_explicit_driver_and_sqlite_are_preserved(self):
        for url in (
            "postgresql+psycopg://db.example.test/demo",
            "postgresql+psycopg2://db.example.test/demo",
            "sqlite://",
            "sqlite:///local.db",
        ):
            with self.subTest(url=url):
                self.assertEqual(normalize_database_url(url), url)

    def test_alembic_roundtrips_percent_encoded_query(self):
        url = "postgresql://db.example.test/demo?application_name=demo%20app"
        parser = configparser.ConfigParser()
        parser["alembic"] = {"sqlalchemy.url": alembic_database_url(url)}
        self.assertEqual(parser.get("alembic", "sqlalchemy.url"), normalize_database_url(url))


if __name__ == "__main__":
    unittest.main()
