"""Test local credential generation without creating any real deployment."""

import tempfile
import unittest
from pathlib import Path

from scripts.prepare_staging_env import prepare, render, validate, values_from


TEMPLATE = (Path(__file__).resolve().parents[1] / ".env.staging.example").read_text(encoding="utf-8")


class PrepareStagingTest(unittest.TestCase):
    def test_rendered_environment_is_complete_and_unique(self):
        first = render(TEMPLATE)
        second = render(TEMPLATE)
        validate(first)
        self.assertNotEqual(first, second)
        values = values_from(first)
        self.assertEqual(len({values[key] for key in values if key.startswith("GENOMIZE_DEMO_")}), 4)

    def test_prepare_preserves_existing_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env.staging.example").write_text(TEMPLATE)
            self.assertTrue(prepare(root))
            env = root / ".env.staging"
            first = env.read_text()
            self.assertFalse(prepare(root))
            self.assertEqual(first, env.read_text())

    def test_incomplete_legacy_environment_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env.staging.example").write_text(TEMPLATE)
            env = root / ".env.staging"
            env.write_text("APP_ENV=staging\n")
            with self.assertRaises(ValueError):
                prepare(root)
            self.assertEqual("APP_ENV=staging\n", env.read_text())
