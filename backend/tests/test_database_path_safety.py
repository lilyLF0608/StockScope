import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app.services.intel_store import DEFAULT_DB_PATH, IntelStore


class DatabasePathSafetyTests(unittest.TestCase):
    def test_railway_without_volume_fails_before_creating_directory(self):
        with patch.dict(os.environ, {"RAILWAY_ENVIRONMENT": "production"}), \
             patch("app.services.intel_store.Path.is_mount", return_value=False), \
             patch("app.services.intel_store.Path.mkdir") as mkdir:
            with self.assertRaisesRegex(RuntimeError, "persistent volume"):
                IntelStore(DEFAULT_DB_PATH)

        mkdir.assert_not_called()

    def test_local_database_path_is_not_subject_to_railway_mount_check(self):
        with patch.dict(os.environ, {}, clear=True), \
             patch("app.services.intel_store._require_railway_volume") as volume_check:
            with TemporaryDirectory() as directory, patch.object(IntelStore, "_initialize"):
                db_path = Path(directory) / "stock_intel.db"
                store = IntelStore(db_path)

        volume_check.assert_not_called()
        self.assertEqual(store.db_path, db_path)

if __name__ == "__main__":
    unittest.main()
