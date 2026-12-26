import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SOURCE_DIR = Path(os.environ["NC34_IMAGE_SOURCE_DIR"])
STAGE_SCRIPT = SOURCE_DIR / "image" / "stage-pinned-apps.sh"
RESTORE_SCRIPT = SOURCE_DIR / "image" / "hooks" / "after-configure.sh"


class ImageHookTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.html = self.root / "html"
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.occ = self.bin_dir / "occ"
        self.occ.write_text('#!/bin/sh\ncase "$1" in status) echo \'{"installed":true,"maintenance":false,"needsDbUpgrade":false,"versionstring":"34.0.7"}\';; config:system:*) echo "$*" >> "$NC34_TEST_OCC_LOG";; esac\n')
        self.occ.chmod(0o755)
        self.php = self.bin_dir / "php"
        self.php.write_text('#!/bin/sh\nfor argument do :; done\ncat "$argument"\n')
        self.php.chmod(0o755)
        self.occ_log = self.root / "occ.log"
        (self.source / "apps").mkdir(parents=True)
        (self.html / "custom_apps").mkdir(parents=True)
        (self.html / "config").mkdir()
        (self.source / "appstore-disabled.config.php").write_text("<?php $CONFIG = ['appstoreenabled' => false];\n")
        (self.source / "selected-apps.sh").write_bytes((SOURCE_DIR / "image" / "selected-apps.sh").read_bytes())
        for app_id in ("alpha", "beta"):
            appinfo = self.source / "apps" / app_id / "appinfo"
            appinfo.mkdir(parents=True)
            (appinfo / "info.xml").write_text(f"<info><id>{app_id}</id></info>")
        (self.source / "manifest.json").write_text(json.dumps({"apps": {"alpha": {}, "beta": {}}}))

    def run_hook(self, script, extra_environment=None):
        environment = dict(os.environ, PATH=f"{self.bin_dir}:{os.environ['PATH']}", NC34_TEST_OCC_LOG=str(self.occ_log))
        environment.update(extra_environment or {})
        return subprocess.run(["sh", str(script), str(self.source), str(self.html)], capture_output=True, text=True, env=environment)

    def test_fresh_staging_is_idempotent_and_restore_removes_only_override(self):
        for _ in range(2):
            result = self.run_hook(STAGE_SCRIPT)
            self.assertEqual(result.returncode, 0, result.stderr)
        for app_id in ("alpha", "beta"):
            self.assertEqual(
                (self.html / "custom_apps" / app_id / "appinfo" / "info.xml").read_bytes(),
                (self.source / "apps" / app_id / "appinfo" / "info.xml").read_bytes(),
            )
        override = self.html / "config" / "zz-genasis-pinned-appstore.config.php"
        self.assertTrue(override.exists())
        result = self.run_hook(RESTORE_SCRIPT)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(override.exists())
        self.assertFalse((self.html / "config" / "zz-genasis-pinned-appstore.prior").exists())
        self.assertEqual(self.occ_log.read_text(), "config:system:delete appstoreenabled --no-interaction\n")

    def test_prior_appstore_setting_is_restored(self):
        (self.html / "config" / "config.php").write_text("false\n")
        self.assertEqual(self.run_hook(STAGE_SCRIPT).returncode, 0)
        self.assertEqual((self.html / "config" / "zz-genasis-pinned-appstore.prior").read_text(), "false\n")
        self.assertEqual(self.run_hook(RESTORE_SCRIPT).returncode, 0)
        self.assertEqual(
            self.occ_log.read_text(),
            "config:system:delete appstoreenabled --no-interaction\n"
            "config:system:set appstoreenabled --type=boolean --value=false --no-interaction\n",
        )

    def test_mismatched_existing_app_prevents_other_staging(self):
        existing = self.html / "custom_apps" / "alpha" / "appinfo"
        existing.mkdir(parents=True)
        (existing / "info.xml").write_text("other code")
        result = self.run_hook(STAGE_SCRIPT)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Existing app differs", result.stderr)
        self.assertFalse((self.html / "custom_apps" / "beta").exists())
        self.assertFalse((self.html / "config" / "zz-genasis-pinned-appstore.config.php").exists())

    def test_foreign_override_is_not_replaced(self):
        override = self.html / "config" / "zz-genasis-pinned-appstore.config.php"
        override.write_text("foreign content")
        result = self.run_hook(STAGE_SCRIPT)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(override.read_text(), "foreign content")
        self.assertFalse((self.html / "custom_apps" / "alpha").exists())

    def test_failed_second_move_restores_original_state(self):
        move = self.bin_dir / "mv"
        move.write_text('#!/bin/sh\ncase "$1" in */beta) exit 1 ;; esac\nexec /usr/bin/mv "$@"\n')
        move.chmod(0o755)
        result = self.run_hook(STAGE_SCRIPT)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.html / "custom_apps" / "alpha").exists())
        self.assertFalse((self.html / "custom_apps" / "beta").exists())
        self.assertFalse((self.html / "config" / "zz-genasis-pinned-appstore.config.php").exists())
        self.assertFalse(list((self.html / "custom_apps").glob(".nc34-stage.*")))

    def test_changed_app_blocks_override_removal(self):
        self.assertEqual(self.run_hook(STAGE_SCRIPT).returncode, 0)
        (self.html / "custom_apps" / "alpha" / "appinfo" / "info.xml").write_text("changed")
        result = self.run_hook(RESTORE_SCRIPT)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Pinned app changed", result.stderr)
        self.assertTrue((self.html / "config" / "zz-genasis-pinned-appstore.config.php").exists())

    def test_unhealthy_nextcloud_keeps_appstore_disabled(self):
        self.assertEqual(self.run_hook(STAGE_SCRIPT).returncode, 0)
        self.occ.write_text('#!/bin/sh\necho \'{"installed":true,"maintenance":true,"needsDbUpgrade":false,"versionstring":"34.0.7"}\'\n')
        result = self.run_hook(RESTORE_SCRIPT)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not healthy", result.stderr)
        self.assertTrue((self.html / "config" / "zz-genasis-pinned-appstore.config.php").exists())

    def test_optional_talk_code_is_staged_only_when_enabled(self):
        talk_info = self.source / "apps" / "spreed" / "appinfo"
        talk_info.mkdir(parents=True)
        (talk_info / "info.xml").write_text("<info><id>spreed</id></info>")
        manifest = json.loads((self.source / "manifest.json").read_text())
        manifest["apps"]["spreed"] = {}
        (self.source / "manifest.json").write_text(json.dumps(manifest))
        self.assertEqual(self.run_hook(STAGE_SCRIPT).returncode, 0)
        self.assertFalse((self.html / "custom_apps" / "spreed").exists())
        self.assertEqual(self.run_hook(RESTORE_SCRIPT).returncode, 0)
        self.assertEqual(self.run_hook(STAGE_SCRIPT, {"IX_TALK": "true"}).returncode, 0)
        self.assertTrue((self.html / "custom_apps" / "spreed").exists())
        self.assertEqual(self.run_hook(RESTORE_SCRIPT, {"IX_TALK": "true"}).returncode, 0)

    def test_preview_generator_follows_preview_or_imaginary_flag(self):
        preview_info = self.source / "apps" / "previewgenerator" / "appinfo"
        preview_info.mkdir(parents=True)
        (preview_info / "info.xml").write_text("<info><id>previewgenerator</id></info>")
        manifest = json.loads((self.source / "manifest.json").read_text())
        manifest["apps"]["previewgenerator"] = {}
        (self.source / "manifest.json").write_text(json.dumps(manifest))
        disabled = {"IX_IMAGINARY": "false", "IX_PREVIEWS": "false"}
        self.assertEqual(self.run_hook(STAGE_SCRIPT, disabled).returncode, 0)
        self.assertFalse((self.html / "custom_apps" / "previewgenerator").exists())
        self.assertEqual(self.run_hook(RESTORE_SCRIPT, disabled).returncode, 0)
        enabled = {"IX_IMAGINARY": "true", "IX_PREVIEWS": "false"}
        self.assertEqual(self.run_hook(STAGE_SCRIPT, enabled).returncode, 0)
        self.assertTrue((self.html / "custom_apps" / "previewgenerator").exists())


if __name__ == "__main__":
    unittest.main()
