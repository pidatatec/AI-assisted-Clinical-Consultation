import hashlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import URLError


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SETUP_SPEC = importlib.util.spec_from_file_location(
    "carenote_setup", PROJECT_ROOT / "setup.py"
)
SETUP = importlib.util.module_from_spec(SETUP_SPEC)
SETUP_SPEC.loader.exec_module(SETUP)


class ModelManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.backend_root = Path(self.temp_directory.name) / "backend"
        self.backend_root.mkdir()
        self.payload = b"valid-model-content"
        self.model = {
            "id": "example-asr",
            "name": "Example ASR",
            "enabled": True,
            "required": True,
            "install_subdirectory": "asr/example",
            "filename": "weights.bin",
            "url": "https://models.example/weights.bin",
            "size_bytes": len(self.payload),
            "sha256": hashlib.sha256(self.payload).hexdigest(),
        }
        self.registry = {
            "default_models_directory": "models",
            "disk_space_reserve_bytes": 0,
            "models": [self.model],
        }

    def tearDown(self):
        self.temp_directory.cleanup()

    def manager(self, models_directory="models"):
        return SETUP.ModelManager(
            backend_root=self.backend_root,
            registry=self.registry,
            models_directory=models_directory,
        )

    def test_verified_existing_model_is_reused_without_network_access(self):
        manager = self.manager("shared-models")
        target = manager.model_path(self.model)
        target.parent.mkdir(parents=True)
        target.write_bytes(self.payload)

        with patch.object(SETUP.urllib.request, "urlopen") as download:
            installed = manager.install_model(self.model)

        self.assertEqual(installed, target)
        download.assert_not_called()

    def test_download_is_verified_and_stored_relative_to_backend(self):
        manager = self.manager("shared-models")
        response = io.BytesIO(self.payload)
        with patch.object(SETUP.urllib.request, "urlopen", return_value=response):
            installed = manager.install_model(self.model)

        self.assertEqual(installed, self.backend_root / "shared-models/asr/example/weights.bin")
        self.assertEqual(installed.read_bytes(), self.payload)
        self.assertEqual(manager.verify_file(installed, self.model), (True, "verified"))
        self.assertEqual(list(installed.parent.glob("*.download")), [])

    def test_network_failure_is_actionable_and_cleans_temporary_download(self):
        manager = self.manager()
        with patch.object(
            SETUP.urllib.request, "urlopen", side_effect=URLError("offline")
        ):
            with self.assertRaisesRegex(SETUP.SetupError, "Check your connection"):
                manager.install_model(self.model)

        target = manager.model_path(self.model)
        self.assertFalse(target.exists())
        self.assertEqual(list(target.parent.glob("*.download")), [])

    def test_insufficient_disk_space_prevents_network_download(self):
        manager = self.manager()
        with patch.object(
            SETUP.shutil, "disk_usage", return_value=SimpleNamespace(free=1)
        ):
            with patch.object(SETUP.urllib.request, "urlopen") as download:
                with self.assertRaisesRegex(SETUP.SetupError, "Not enough disk space"):
                    manager.install_model(self.model)
        download.assert_not_called()


if __name__ == "__main__":
    unittest.main()
