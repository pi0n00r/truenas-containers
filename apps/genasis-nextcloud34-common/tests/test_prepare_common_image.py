import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

import yaml


sys.path.insert(0, str(Path(os.environ["NC34_IMAGE_SOURCE_DIR"])))
from prepare_common_image import prepare, verify_staged
from provision_apps import APP_ORDER, RUNTIME_OPTIONAL_APP_ORDER


class PrepareCommonImageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.cache = self.root / "cache"
        self.cache.mkdir()
        self.output = self.root / "prepared"
        self.lock_path = self.root / "lock.yaml"
        self.runtime_scripts = self.root / "runtime"
        self.runtime_scripts.mkdir()
        (self.runtime_scripts / "occ-harp.sh").write_text("install_app app_api\n")
        (self.runtime_scripts / "occ-notify-push.sh").write_text("install_app notify_push\n")
        self.entries = {}
        for app_id in APP_ORDER + RUNTIME_OPTIONAL_APP_ORDER:
            archive_path = self.cache / f"{app_id}.tar.gz"
            with tarfile.open(archive_path, "w:gz") as archive:
                info = tarfile.TarInfo(f"{app_id}/appinfo/info.xml")
                content = (
                    f"<info><id>{app_id}</id><version>1.0</version>"
                    '<dependencies><nextcloud min-version="34" max-version="34"/>'
                    "</dependencies></info>"
                ).encode()
                info.size = len(content)
                info.mode = 0o666
                archive.addfile(info, BytesIO(content))
            self.entries[app_id] = {
                "version": "1.0",
                "url": f"https://example.com/{app_id}.tar.gz",
                "sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
                "nextcloud_min": 34,
                "nextcloud_max": 34,
            }
        self.write_lock()

    def write_lock(self):
        runtime_digest = hashlib.sha256()
        for script in sorted(self.runtime_scripts.glob("occ-*.sh")):
            runtime_digest.update(script.name.encode() + b"\0" + script.read_bytes() + b"\0")
        self.lock_path.write_text(yaml.safe_dump({
            "schema": 1,
            "nextcloud": {"version": "34.0.7", "runtime_scripts_sha256": runtime_digest.hexdigest()},
            "bundled_apps": {"app_api": "34.0.0"},
            "apps": self.entries,
        }, sort_keys=False))

    def test_prepares_offline_pinned_trees_and_manifest(self):
        manifest = prepare(self.lock_path, self.cache, self.output, self.runtime_scripts)
        self.assertEqual(manifest["nextcloud"], "34.0.7")
        self.assertEqual(tuple(manifest["apps"]), APP_ORDER + RUNTIME_OPTIONAL_APP_ORDER)
        self.assertEqual(manifest["runtime_apps"], ["app_api", "notify_push"])
        self.assertEqual(json.loads((self.output / "manifest.json").read_text()), manifest)
        for app_id in APP_ORDER + RUNTIME_OPTIONAL_APP_ORDER:
            info = self.output / "apps" / app_id / "appinfo" / "info.xml"
            self.assertTrue(info.is_file())
            self.assertEqual(info.stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o755)
        self.assertEqual(verify_staged(self.lock_path, self.output, self.runtime_scripts), manifest)

    def test_verifier_rejects_changed_staged_code(self):
        prepare(self.lock_path, self.cache, self.output, self.runtime_scripts)
        info = self.output / "apps" / "deck" / "appinfo" / "info.xml"
        info.write_bytes(info.read_bytes() + b"\n")
        with self.assertRaisesRegex(RuntimeError, "differs from the current lock"):
            verify_staged(self.lock_path, self.output, self.runtime_scripts)

    def test_verifier_rejects_changed_lock(self):
        prepare(self.lock_path, self.cache, self.output, self.runtime_scripts)
        self.lock_path.write_bytes(self.lock_path.read_bytes() + b"\n")
        with self.assertRaisesRegex(RuntimeError, "manifest does not match"):
            verify_staged(self.lock_path, self.output, self.runtime_scripts)

    def test_wrong_archive_hash_leaves_no_payload(self):
        self.entries["deck"]["sha256"] = "0" * 64
        self.write_lock()
        with self.assertRaisesRegex(RuntimeError, "hash mismatch: deck"):
            prepare(self.lock_path, self.cache, self.output, self.runtime_scripts)
        self.assertFalse(self.output.exists())

    def test_unsafe_archive_leaves_no_payload(self):
        archive_path = self.cache / "deck.tar.gz"
        with tarfile.open(archive_path, "w:gz") as archive:
            info = tarfile.TarInfo("deck/appinfo/info.xml")
            content = b'<info><id>deck</id><version>1.0</version><dependencies><nextcloud min-version="34" max-version="34"/></dependencies></info>'
            info.size = len(content)
            archive.addfile(info, BytesIO(content))
            unsafe = tarfile.TarInfo("deck/escape")
            unsafe.type = tarfile.SYMTYPE
            unsafe.linkname = "../../escape"
            archive.addfile(unsafe)
        self.entries["deck"]["sha256"] = hashlib.sha256(archive_path.read_bytes()).hexdigest()
        self.write_lock()
        with self.assertRaisesRegex(RuntimeError, "Unsafe archive member"):
            prepare(self.lock_path, self.cache, self.output, self.runtime_scripts)
        self.assertFalse(self.output.exists())

    def test_existing_destination_is_not_replaced(self):
        self.output.mkdir()
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            prepare(self.lock_path, self.cache, self.output, self.runtime_scripts)

    def test_unpinned_runtime_app_fails_before_staging(self):
        (self.runtime_scripts / "occ-unpinned.sh").write_text("install_app unpinned\n")
        self.write_lock()
        with self.assertRaisesRegex(RuntimeError, "unpinned"):
            prepare(self.lock_path, self.cache, self.output, self.runtime_scripts)
        self.assertFalse(self.output.exists())

    def test_changed_runtime_script_fails_before_staging(self):
        (self.runtime_scripts / "occ-notify-push.sh").write_text("install_app previewgenerator\n")
        with self.assertRaisesRegex(RuntimeError, "differ from the selected source"):
            prepare(self.lock_path, self.cache, self.output, self.runtime_scripts)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
