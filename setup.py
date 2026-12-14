#!/usr/bin/env python3
"""Cross-platform development setup for CareNote."""

from __future__ import annotations

import argparse
import http.client
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
REQUIREMENTS_FILE = BACKEND_ROOT / "requirements.txt"
REGISTRY_FILE = BACKEND_ROOT / "model_registry.json"
CHUNK_SIZE = 1024 * 1024


class SetupError(RuntimeError):
    """An actionable setup or model installation error."""


def _dotenv_values(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return values
    except OSError as error:
        raise SetupError(f"Could not read configuration file {path}: {error}") from error

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("export "):
            stripped = stripped[7:].lstrip()
        if "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def _resolved_from(base: Path, value: str | Path) -> Path:
    path = Path(os.path.expandvars(str(value))).expanduser()
    return (path if path.is_absolute() else base / path).resolve()


class ModelManager:
    """Install and verify configured model files without model-specific code."""

    def __init__(
        self,
        backend_root: Path = BACKEND_ROOT,
        registry: dict[str, Any] | None = None,
        models_directory: str | Path | None = None,
    ) -> None:
        self.backend_root = Path(backend_root).resolve()
        self.registry = registry if registry is not None else self._load_registry()
        self.dotenv = _dotenv_values(self.backend_root.parent / ".env")
        directory_setting = self.registry.get(
            "models_directory_environment_variable", "CARENTE_MODELS_DIR"
        )
        configured_directory = (
            models_directory
            if models_directory is not None
            else os.environ.get(directory_setting)
            or self.dotenv.get(directory_setting)
            or self.registry.get("default_models_directory", "models")
        )
        self.models_directory = _resolved_from(self.backend_root, configured_directory)

    def _load_registry(self) -> dict[str, Any]:
        try:
            return json.loads((self.backend_root / "model_registry.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise SetupError(
                f"Could not read the model registry at {self.backend_root / 'model_registry.json'}: {error}"
            ) from error

    def _value(self, key: str) -> str | None:
        return os.environ.get(key) or self.dotenv.get(key) or None

    def configured_models(
        self, model_ids: list[str] | None = None, all_models: bool = False
    ) -> list[dict[str, Any]]:
        models = [model for model in self.registry.get("models", []) if model.get("enabled", True)]
        if model_ids:
            by_id = {model["id"]: model for model in models}
            unknown = [model_id for model_id in model_ids if model_id not in by_id]
            if unknown:
                raise SetupError(f"Unknown model ID(s): {', '.join(unknown)}")
            return [by_id[model_id] for model_id in model_ids]
        return models if all_models else [model for model in models if model.get("required", False)]

    def model_path(self, model: dict[str, Any]) -> Path:
        path_env = model.get("model_path_environment_variable")
        configured_path = self._value(path_env) if path_env else None
        if configured_path:
            return _resolved_from(self.backend_root, configured_path)
        return (
            self.models_directory
            / model.get("install_subdirectory", model["id"])
            / model["filename"]
        ).resolve()

    @staticmethod
    def verify_file(path: Path, model: dict[str, Any]) -> tuple[bool, str]:
        try:
            if not path.is_file():
                return False, "not installed"
            expected_size = int(model["size_bytes"])
            if path.stat().st_size != expected_size:
                return False, f"size mismatch (expected {expected_size:,} bytes)"
            digest = hashlib.sha256()
            with path.open("rb") as model_file:
                while chunk := model_file.read(CHUNK_SIZE):
                    digest.update(chunk)
            expected_hash = model["sha256"].lower()
            if digest.hexdigest() != expected_hash:
                return False, "SHA-256 mismatch"
            return True, "verified"
        except (OSError, KeyError, TypeError, ValueError) as error:
            return False, f"could not verify file ({error})"

    def install_model(self, model: dict[str, Any]) -> Path:
        model_id = model.get("id", "unknown")
        if not model.get("filename") or not model.get("url"):
            raise SetupError(f"Model '{model_id}' must configure filename and url.")
        try:
            expected_size = int(model["size_bytes"])
            expected_hash = model["sha256"].lower()
        except (KeyError, AttributeError, TypeError, ValueError) as error:
            raise SetupError(
                f"Model '{model_id}' must configure size_bytes and sha256 for verification."
            ) from error
        if expected_size <= 0 or len(expected_hash) != 64:
            raise SetupError(f"Model '{model_id}' has invalid size or SHA-256 metadata.")

        target = self.model_path(model)
        valid, reason = self.verify_file(target, model)
        if valid:
            print(f"[model] {model.get('name', model_id)} is already installed and verified: {target}")
            return target
        if target.exists():
            print(f"[model] Existing {model_id} file is not valid ({reason}); downloading a replacement.")

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            available = shutil.disk_usage(target.parent).free
        except OSError as error:
            raise SetupError(f"Cannot prepare model directory {target.parent}: {error}") from error
        reserve = int(self.registry.get("disk_space_reserve_bytes", 10 * 1024 * 1024))
        required_space = expected_size + reserve
        if available < required_space:
            raise SetupError(
                f"Not enough disk space for {model_id}: need about {required_space:,} free bytes, "
                f"but only {available:,} are available at {target.parent}."
            )

        temporary_path: Path | None = None
        digest = hashlib.sha256()
        downloaded = 0
        try:
            with tempfile.NamedTemporaryFile(
                prefix=f".{target.name}.", suffix=".download", dir=target.parent, delete=False
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                request = urllib.request.Request(
                    model["url"],
                    headers={"User-Agent": "CareNote-Setup/1.0"},
                )
                with urllib.request.urlopen(request, timeout=60) as response:
                    while chunk := response.read(CHUNK_SIZE):
                        downloaded += len(chunk)
                        if downloaded > expected_size:
                            raise SetupError(
                                f"Download for {model_id} exceeds its configured size; "
                                "the file was not installed."
                            )
                        digest.update(chunk)
                        temporary_file.write(chunk)
                        if downloaded == len(chunk) or downloaded % (5 * CHUNK_SIZE) < len(chunk):
                            print(
                                f"[model] Downloaded {downloaded:,} / {expected_size:,} bytes "
                                f"for {model.get('name', model_id)}."
                            )
            if downloaded != expected_size:
                raise SetupError(
                    f"Download for {model_id} is incomplete: expected {expected_size:,} bytes, "
                    f"received {downloaded:,}. Rerun setup when the connection is stable."
                )
            if digest.hexdigest() != expected_hash:
                raise SetupError(
                    f"SHA-256 verification failed for {model_id}; the downloaded file was not installed."
                )
            os.replace(temporary_path, target)
            temporary_path = None
            print(f"[model] Installed and verified {model.get('name', model_id)}: {target}")
            return target
        except urllib.error.HTTPError as error:
            raise SetupError(
                f"Download for {model_id} failed with HTTP {error.code}. Check the model URL or retry later."
            ) from error
        except (
            urllib.error.URLError,
            http.client.HTTPException,
            TimeoutError,
            ConnectionError,
            OSError,
            ValueError,
        ) as error:
            raise SetupError(
                f"Could not download {model_id} from the internet: {error}. "
                "Check your connection and rerun setup."
            ) from error
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError as error:
                    print(f"[warning] Could not remove partial download {temporary_path}: {error}")

    def install_models(
        self, model_ids: list[str] | None = None, all_models: bool = False
    ) -> tuple[list[Path], list[str]]:
        installed: list[Path] = []
        failures: list[str] = []
        for model in self.configured_models(model_ids, all_models):
            try:
                installed.append(self.install_model(model))
            except SetupError as error:
                failures.append(str(error))
                print(f"[error] {error}")
        if not installed and not failures:
            print("[model] No enabled models are selected for installation.")
        return installed, failures


def _platform_key() -> str:
    return {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), "linux")


def _find_system_executable(dependency: dict[str, Any], manager: ModelManager) -> str | None:
    override = dependency.get("environment_override")
    configured = manager._value(override) if override else None
    if configured:
        executable = _resolved_from(manager.backend_root, configured)
        if executable.is_dir():
            executable /= "ffmpeg.exe" if os.name == "nt" else dependency["executable"]
        return str(executable.resolve()) if executable.is_file() else None

    executable = shutil.which(dependency["executable"])
    if executable:
        return executable
    if dependency.get("id") == "ffmpeg" and os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            packages = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
            candidates = packages.glob("Gyan.FFmpeg_*/**/bin/ffmpeg.exe")
            matches = [candidate for candidate in candidates if candidate.is_file()]
            if matches:
                return str(max(matches, key=lambda path: path.stat().st_mtime).resolve())
    return None


def check_system_dependencies(
    manager: ModelManager, models: list[dict[str, Any]]
) -> list[str]:
    selected_ids = {model["id"] for model in models}
    failures: list[str] = []
    for dependency in manager.registry.get("system_dependencies", []):
        if not selected_ids.intersection(dependency.get("required_by_models", [])):
            continue
        executable = _find_system_executable(dependency, manager)
        if not executable:
            instruction = dependency.get("install_instructions", {}).get(
                _platform_key(), "Install it with your operating system's package manager."
            )
            message = f"{dependency['name']} is required but was not found. {instruction}"
            print(f"[warning] {message}")
            failures.append(message)
            continue
        try:
            result = subprocess.run(
                [executable, *dependency.get("version_arguments", [])],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            result = None
            detail = str(error)
        else:
            detail = (result.stderr or result.stdout or "").strip().splitlines()
            detail = detail[0] if detail else ""
        if result is None or result.returncode != 0:
            message = f"{dependency['name']} was found but could not be run: {detail}"
            print(f"[warning] {message}")
            failures.append(message)
        else:
            print(f"[system] {dependency['name']} is available: {detail}")
    return failures


def install_python_dependencies() -> bool:
    if not REQUIREMENTS_FILE.is_file():
        print(f"[error] Python requirements file is missing: {REQUIREMENTS_FILE}")
        return False
    command = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "-r",
        str(REQUIREMENTS_FILE),
    ]
    print(f"[python] Installing dependencies from {REQUIREMENTS_FILE} with {sys.executable}.")
    try:
        subprocess.run(command, cwd=PROJECT_ROOT, check=True)
        return True
    except subprocess.CalledProcessError as error:
        print(
            "[error] Python dependency installation failed. Check internet access and "
            f"the pip output above, then rerun setup. Exit code: {error.returncode}"
        )
    except OSError as error:
        print(f"[error] Could not start pip: {error}")
    return False


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-python-dependencies",
        action="store_true",
        help="Do not run pip; useful when dependencies are already installed.",
    )
    parser.add_argument(
        "--skip-models", action="store_true", help="Do not install or verify models."
    )
    parser.add_argument(
        "--models-dir",
        help="Override the configured models directory for this setup run. Relative paths use backend/.",
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--model", action="append", dest="model_ids", help="Install a configured model ID; may be repeated.")
    selection.add_argument("--all-models", action="store_true", help="Install every enabled model in the registry.")
    return parser.parse_args()


def main() -> int:
    args = parse_arguments()
    if sys.version_info < (3, 10):
        print("[error] CareNote setup requires Python 3.10 or newer.")
        return 1
    print(
        f"CareNote setup | OS: {platform.system()} {platform.release()} | "
        f"Architecture: {platform.machine()} | Python: {platform.python_version()}"
    )
    try:
        manager = ModelManager(models_directory=args.models_dir)
    except SetupError as error:
        print(f"[error] {error}")
        return 1

    failures: list[str] = []
    if not args.skip_python_dependencies and not install_python_dependencies():
        failures.append("Python dependencies could not be installed.")

    try:
        selected_models = (
            []
            if args.skip_models
            else manager.configured_models(args.model_ids, args.all_models)
        )
        if args.skip_models:
            print("[model] Model installation and verification skipped by request.")
        system_failures = check_system_dependencies(manager, selected_models)
        failures.extend(system_failures)
        if not args.skip_models:
            _, model_failures = manager.install_models(args.model_ids, args.all_models)
            failures.extend(model_failures)
    except SetupError as error:
        failures.append(str(error))
        print(f"[error] {error}")

    if failures:
        print("\nSetup finished with issues:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("\nSetup completed successfully. Models were verified and will not be downloaded at application startup.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
