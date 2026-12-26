#!/usr/bin/env python3

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

from provision_apps import archive_path, fail, installed_version, load_lock, sha256_file, validate_archive


MAX_UNPACKED_ARCHIVE_BYTES = 512 * 1024 * 1024
INSTALL_APP_PATTERN = re.compile(r"\binstall_app\s+([a-z][a-z0-9_]*)\b")


def tree_sha256(root):
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            fail(f"Unexpected link in staged app: {relative}")
        if path.is_dir():
            continue
        if not path.is_file():
            fail(f"Unexpected staged app member: {relative}")
        digest.update(relative.encode("utf-8") + b"\0")
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        digest.update(b"\0")
    return digest.hexdigest()


def normalize_modes(root):
    root.chmod(0o755)
    for path in root.rglob("*"):
        if path.is_symlink():
            fail(f"Unexpected link in staged app: {path.name}")
        if path.is_dir():
            path.chmod(0o755)
        elif path.is_file():
            path.chmod(0o755 if path.stat().st_mode & 0o111 else 0o644)
        else:
            fail(f"Unexpected staged app member: {path.name}")


def apply_calendar_widget_patch(lock, lock_path, apps_dir):
    backport = lock.get("calendar_widget_backport")
    if backport is None:
        return None
    if backport.get("version") != lock["apps"]["calendar"]["version"]:
        fail("Calendar backport version does not match the pinned archive")
    patch_path = lock_path.parent / "extras" / "calendar" / backport["version"] / "calendar-6.7.2-widget.patch"
    widget = apps_dir / "calendar" / "lib" / "Dashboard" / "CalendarWidget.php"
    if sha256_file(patch_path) != backport["widget_patch_sha256"]:
        fail("Calendar widget patch hash mismatch")
    if sha256_file(widget) != backport["official_widget_sha256"]:
        fail("Calendar widget does not match the reviewed preimage")
    result = subprocess.run(
        ["patch", "--batch", "--forward", "--silent", "-p1", "-d", str(apps_dir / "calendar")],
        input=patch_path.read_bytes(),
        capture_output=True,
        check=False,
    )
    if result.returncode or sha256_file(widget) != backport["patched_widget_sha256"]:
        fail("Calendar widget backport failed verification")
    return backport["patched_widget_sha256"]


def require_runtime_app_coverage(lock, runtime_scripts_dir):
    if not runtime_scripts_dir.is_dir() or runtime_scripts_dir.is_symlink():
        fail("Runtime configuration scripts are unavailable")
    required = set()
    digest = hashlib.sha256()
    for script in runtime_scripts_dir.glob("occ-*.sh"):
        if script.is_symlink() or not script.is_file():
            fail(f"Unexpected runtime configuration script: {script.name}")
    for script in sorted(runtime_scripts_dir.glob("occ-*.sh")):
        contents = script.read_bytes()
        digest.update(script.name.encode("utf-8") + b"\0" + contents + b"\0")
        required.update(INSTALL_APP_PATTERN.findall(contents.decode("utf-8")))
    if not required:
        fail("No runtime app-install calls found")
    if digest.hexdigest() != lock["nextcloud"]["runtime_scripts_sha256"]:
        fail("Runtime configuration scripts differ from the selected source")
    missing = required - set(lock["apps"]) - set(lock["bundled_apps"])
    if missing:
        fail("Runtime app install calls lack pinned archives: " + ", ".join(sorted(missing)))
    return sorted(required)


def prepare(lock_path, cache_dir, output_dir, runtime_scripts_dir):
    if output_dir.exists() or output_dir.is_symlink():
        fail("Image staging destination already exists")
    if not output_dir.parent.is_dir() or output_dir.parent.is_symlink():
        fail("Image staging parent must be a regular directory")
    lock = load_lock(lock_path)
    runtime_apps = require_runtime_app_coverage(lock, runtime_scripts_dir)
    manifest = {
        "schema": 1,
        "nextcloud": lock["nextcloud"]["version"],
        "lock_sha256": sha256_file(lock_path),
        "apps": {},
        "runtime_apps": runtime_apps,
    }
    with tempfile.TemporaryDirectory(prefix=".nc34-image-", dir=output_dir.parent) as temporary_name:
        temporary = Path(temporary_name)
        apps_dir = temporary / "apps"
        apps_dir.mkdir(mode=0o755)
        for app_id in lock["apps"]:
            entry = lock["apps"][app_id]
            archive_file = archive_path(cache_dir, entry)
            if not archive_file.is_file() or archive_file.is_symlink():
                fail(f"Pinned archive missing from offline cache: {app_id}")
            if sha256_file(archive_file) != entry["sha256"]:
                fail(f"Pinned archive hash mismatch: {app_id}")
            with tarfile.open(archive_file, "r:gz") as archive:
                validate_archive(archive, app_id, entry["version"])
                if sum(member.size for member in archive if member.isfile()) > MAX_UNPACKED_ARCHIVE_BYTES:
                    fail(f"Pinned archive exceeds unpacked size limit: {app_id}")
                archive.extractall(apps_dir, filter="data")
            app_dir = apps_dir / app_id
            if not app_dir.is_dir() or app_dir.is_symlink():
                fail(f"Pinned app did not stage as a regular directory: {app_id}")
            patched_widget = apply_calendar_widget_patch(lock, lock_path, apps_dir) if app_id == "calendar" else None
            normalize_modes(app_dir)
            manifest["apps"][app_id] = {
                "version": entry["version"],
                "archive_sha256": entry["sha256"],
                "tree_sha256": tree_sha256(app_dir),
            }
            if patched_widget:
                manifest["apps"][app_id]["patched_widget_sha256"] = patched_widget
        normalize_modes(apps_dir)
        (temporary / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        (temporary / "manifest.json").chmod(0o644)
        temporary.chmod(0o755)
        os.replace(temporary, output_dir)
    return manifest


def verify_staged(lock_path, output_dir, runtime_scripts_dir):
    lock = load_lock(lock_path)
    require_runtime_app_coverage(lock, runtime_scripts_dir)
    if not output_dir.is_dir() or output_dir.is_symlink():
        fail("Image staging destination is unavailable")
    manifest_path = output_dir / "manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        fail("Image staging manifest is unavailable")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        not isinstance(manifest, dict)
        or not isinstance(manifest.get("apps"), dict)
        or manifest.get("schema") != 1
        or manifest.get("nextcloud") != lock["nextcloud"]["version"]
        or manifest.get("lock_sha256") != sha256_file(lock_path)
        or set(manifest.get("apps", {})) != set(lock["apps"])
    ):
        fail("Image staging manifest does not match the current lock")
    apps_dir = output_dir / "apps"
    if not apps_dir.is_dir() or apps_dir.is_symlink() or {path.name for path in apps_dir.iterdir()} != set(lock["apps"]):
        fail("Image staging app set does not match the current lock")
    for app_id, entry in lock["apps"].items():
        app_dir = apps_dir / app_id
        record = manifest["apps"][app_id]
        if (
            record.get("version") != entry["version"]
            or record.get("archive_sha256") != entry["sha256"]
            or installed_version(app_dir) != entry["version"]
            or tree_sha256(app_dir) != record.get("tree_sha256")
        ):
            fail(f"Image staging app differs from the current lock: {app_id}")
    backport = lock.get("calendar_widget_backport")
    if backport:
        widget = apps_dir / "calendar" / "lib" / "Dashboard" / "CalendarWidget.php"
        if (
            manifest["apps"]["calendar"].get("patched_widget_sha256") != backport["patched_widget_sha256"]
            or sha256_file(widget) != backport["patched_widget_sha256"]
        ):
            fail("Image staging Calendar backport differs from the lock")
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--runtime-scripts-dir", type=Path, required=True)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if args.verify_only:
        manifest = verify_staged(args.lock, args.output_dir, args.runtime_scripts_dir)
    else:
        manifest = prepare(args.lock, args.cache_dir, args.output_dir, args.runtime_scripts_dir)
    print(json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, tarfile.TarError) as error:
        raise SystemExit(f"ERROR: {error}") from error
