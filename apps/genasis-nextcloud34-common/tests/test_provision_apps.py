import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(os.environ["NC34_PROVISION_SCRIPT"])
SPEC = importlib.util.spec_from_file_location("provision_apps", SCRIPT)
PROVISION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROVISION)
LOCK_PATH = Path(os.environ["NC34_APP_LOCK"])
ARCHIVE_DIR = Path(os.environ["NC34_ARCHIVE_DIR"])


class ProvisionAppsTests(unittest.TestCase):
    def setUp(self):
        self.lock = PROVISION.load_lock(LOCK_PATH)

    def test_every_locked_archive_matches_identity(self):
        for app_id, entry in self.lock["apps"].items():
            with self.subTest(app_id=app_id):
                archive_path = ARCHIVE_DIR / Path(entry["url"]).name
                self.assertEqual(PROVISION.sha256_file(archive_path), entry["sha256"])
                with tarfile.open(archive_path, "r:gz") as archive:
                    PROVISION.validate_archive(archive, app_id, entry["version"])

    def test_archive_rejects_path_escape(self):
        content = io.BytesIO()
        with tarfile.open(fileobj=content, mode="w:gz") as archive:
            member = tarfile.TarInfo("bridgette/../../escape")
            member.size = 1
            archive.addfile(member, io.BytesIO(b"x"))
        content.seek(0)
        with tarfile.open(fileobj=content, mode="r:gz") as archive:
            with self.assertRaisesRegex(RuntimeError, "Unsafe archive member"):
                PROVISION.validate_archive(archive, "bridgette", "0.5.3")

    def test_corrupt_cache_fails_without_download(self):
        entry = self.lock["apps"]["bridgette"]
        with tempfile.TemporaryDirectory() as temporary_name:
            cache = Path(temporary_name)
            PROVISION.archive_path(cache, entry).write_bytes(b"corrupt")
            with self.assertRaisesRegex(RuntimeError, "Cached archive hash mismatch"):
                PROVISION.fetch_archive(cache, "bridgette", entry)

    def test_missing_app_installs_exact_archive(self):
        entry = self.lock["apps"]["bridgette"]
        with tempfile.TemporaryDirectory() as temporary_name:
            root = Path(temporary_name)
            app_dir = root / "custom_apps"
            cache = root / "cache"
            app_dir.mkdir()
            cache.mkdir()
            shutil.copy2(ARCHIVE_DIR / Path(entry["url"]).name, PROVISION.archive_path(cache, entry))
            with patch.object(PROVISION, "run_occ", return_value="") as occ, patch.object(PROVISION.os, "chown"):
                result = PROVISION.install_missing(app_dir, cache, "test-nextcloud", "bridgette", entry)
            self.assertEqual(result, "installed")
            self.assertEqual(PROVISION.installed_version(app_dir / "bridgette"), "0.5.3")
            occ.assert_called_once_with("test-nextcloud", "app:enable", "bridgette")

    def test_existing_wrong_version_is_not_replaced(self):
        entry = self.lock["apps"]["bridgette"]
        with tempfile.TemporaryDirectory() as temporary_name:
            root = Path(temporary_name)
            app = root / "bridgette" / "appinfo"
            app.mkdir(parents=True)
            (app / "info.xml").write_text("<info><id>bridgette</id><version>0.5.2</version></info>")
            with patch.object(PROVISION, "run_occ") as occ:
                with self.assertRaisesRegex(RuntimeError, "refusing implicit replacement"):
                    PROVISION.install_missing(root, root / "cache", "test-nextcloud", "bridgette", entry)
            self.assertEqual(PROVISION.installed_version(root / "bridgette"), "0.5.2")
            occ.assert_not_called()

    def test_existing_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary_name:
            root = Path(temporary_name)
            (root / "bridgette").symlink_to(root, target_is_directory=True)
            with self.assertRaisesRegex(RuntimeError, "not a regular directory"):
                PROVISION.installed_version(root / "bridgette")

    def test_status_requires_healthy_34_0_7(self):
        healthy = {"installed": True, "maintenance": False, "needsDbUpgrade": False, "versionstring": "34.0.7"}
        with patch.object(PROVISION, "run_occ", return_value=json.dumps(healthy)):
            PROVISION.require_nextcloud_34("test-nextcloud")
        healthy["needsDbUpgrade"] = True
        with patch.object(PROVISION, "run_occ", return_value=json.dumps(healthy)):
            with self.assertRaisesRegex(RuntimeError, "must be installed"):
                PROVISION.require_nextcloud_34("test-nextcloud")

    def test_bundled_app_requires_locked_version(self):
        listing = {"enabled": {"app_api": "34.0.0"}, "disabled": {}}
        with patch.object(PROVISION, "run_occ", return_value=json.dumps(listing)) as occ:
            PROVISION.require_bundled_app("test-nextcloud", "app_api", "34.0.0", False)
            occ.assert_called_once_with("test-nextcloud", "app:list", "--output=json")
        listing["enabled"]["app_api"] = "35.0.0"
        with patch.object(PROVISION, "run_occ", return_value=json.dumps(listing)):
            with self.assertRaisesRegex(RuntimeError, "unexpected version"):
                PROVISION.require_bundled_app("test-nextcloud", "app_api", "34.0.0", True)

    def test_bundled_app_enable_requires_readback(self):
        before = {"enabled": {}, "disabled": {"app_api": "34.0.0"}}
        after = {"enabled": {"app_api": "34.0.0"}, "disabled": {}}
        with patch.object(PROVISION, "run_occ", side_effect=[json.dumps(before), "", json.dumps(after)]) as occ:
            PROVISION.require_bundled_app("test-nextcloud", "app_api", "34.0.0", True)
            self.assertEqual(occ.call_args_list[1].args, ("test-nextcloud", "app:enable", "app_api"))


if __name__ == "__main__":
    unittest.main()
