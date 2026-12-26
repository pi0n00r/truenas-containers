#!/usr/bin/env python3

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ElementTree

import yaml


MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
APP_ORDER = ("assistant", "calendar", "calendar_dashboard", "deck", "notify_push", "bridgette")
RUNTIME_OPTIONAL_APP_ORDER = ("previewgenerator", "spreed", "richdocuments", "onlyoffice", "files_antivirus")


def fail(message):
    raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_lock(path):
    with path.open(encoding="utf-8") as source:
        lock = yaml.safe_load(source)
    if not isinstance(lock, dict) or lock.get("schema") != 1:
        fail("Unsupported app package lock")
    if tuple(lock.get("apps", {})) != APP_ORDER + RUNTIME_OPTIONAL_APP_ORDER:
        fail("Unexpected app package set or order")
    if lock.get("bundled_apps") != {"app_api": "34.0.0"}:
        fail("Unexpected bundled app dependency")
    for app_id, entry in lock["apps"].items():
        url = urlparse(entry["url"])
        if url.scheme != "https" or not url.hostname or not url.path.endswith(".tar.gz"):
            fail(f"Invalid archive URL for {app_id}")
        if len(entry["sha256"]) != 64 or any(char not in "0123456789abcdef" for char in entry["sha256"]):
            fail(f"Invalid SHA-256 for {app_id}")
        if not int(entry["nextcloud_min"]) <= 34 <= int(entry["nextcloud_max"]):
            fail(f"Package does not support Nextcloud 34: {app_id}")
    return lock


def run_occ(container, *arguments):
    result = subprocess.run(
        ["docker", "exec", "-i", container, "occ", *arguments],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        fail(f"occ {' '.join(arguments)} failed: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def require_nextcloud_34(container):
    status = json.loads(run_occ(container, "status", "--output=json"))
    if (
        status.get("installed") is not True
        or status.get("maintenance") is not False
        or status.get("needsDbUpgrade") is not False
        or not str(status.get("versionstring", "")).startswith("34.0.7")
    ):
        fail("Nextcloud must be installed, upgraded, online, and at 34.0.7 before app provisioning")


def require_bundled_app(container, app_id, version, enable):
    listing = json.loads(run_occ(container, "app:list", "--output=json"))
    installed = listing.get("enabled", {}).get(app_id)
    disabled = listing.get("disabled", {}).get(app_id)
    if installed != version and disabled != version:
        fail(f"Bundled app {app_id} is absent or has an unexpected version")
    if installed == version:
        return
    if not enable:
        fail(f"Bundled app {app_id} is disabled")
    run_occ(container, "app:enable", app_id)
    readback = json.loads(run_occ(container, "app:list", "--output=json"))
    if readback.get("enabled", {}).get(app_id) != version:
        fail(f"Bundled app {app_id} did not enable at the locked version")


def archive_path(cache_dir, entry):
    return cache_dir / Path(urlparse(entry["url"]).path).name


def fetch_archive(cache_dir, app_id, entry):
    cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    destination = archive_path(cache_dir, entry)
    if destination.exists():
        if not destination.is_file() or sha256_file(destination) != entry["sha256"]:
            fail(f"Cached archive hash mismatch: {app_id}")
        return destination

    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{app_id}.", dir=cache_dir)
    temporary = Path(temporary_name)
    try:
        request = Request(entry["url"], headers={"User-Agent": "genasis-nc34-installer/1"})
        with os.fdopen(descriptor, "wb") as output, urlopen(request, timeout=60) as response:
            if urlparse(response.url).scheme != "https":
                fail(f"Insecure archive redirect: {app_id}")
            total = 0
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_ARCHIVE_BYTES:
                    fail(f"Archive exceeds size limit: {app_id}")
                output.write(chunk)
        if sha256_file(temporary) != entry["sha256"]:
            fail(f"Downloaded archive hash mismatch: {app_id}")
        os.replace(temporary, destination)
        return destination
    finally:
        temporary.unlink(missing_ok=True)


def validate_archive(archive, app_id, version):
    members = archive.getmembers()
    if not members:
        fail(f"Empty app archive: {app_id}")
    for member in members:
        path = PurePosixPath(member.name)
        if (
            member.name.startswith("/")
            or "\\" in member.name
            or ".." in path.parts
            or not path.parts
            or path.parts[0] != app_id
            or not (member.isfile() or member.isdir())
            or member.mode & 0o7000
        ):
            fail(f"Unsafe archive member in {app_id}: {member.name}")
    info_name = f"{app_id}/appinfo/info.xml"
    try:
        info_member = archive.getmember(info_name)
    except KeyError:
        fail(f"Missing appinfo/info.xml: {app_id}")
    info = ElementTree.fromstring(archive.extractfile(info_member).read())
    if info.findtext("id") != app_id or info.findtext("version") != version:
        fail(f"App archive identity mismatch: {app_id}")
    dependency = info.find("dependencies/nextcloud")
    if dependency is None or not int(dependency.attrib["min-version"]) <= 34 <= int(dependency.attrib["max-version"]):
        fail(f"App archive is not compatible with Nextcloud 34: {app_id}")


def installed_version(app_path):
    if app_path.is_symlink() or not app_path.is_dir():
        fail(f"Existing app path is not a regular directory: {app_path.name}")
    info_path = app_path / "appinfo" / "info.xml"
    if not info_path.is_file():
        fail(f"Existing app has no info.xml: {app_path.name}")
    info = ElementTree.parse(info_path).getroot()
    if info.findtext("id") != app_path.name:
        fail(f"Existing app identity mismatch: {app_path.name}")
    return info.findtext("version")


def install_missing(app_dir, cache_dir, container, app_id, entry):
    destination = app_dir / app_id
    if destination.exists() or destination.is_symlink():
        found = installed_version(destination)
        if found != entry["version"]:
            fail(f"{app_id} is {found}, expected {entry['version']}; refusing implicit replacement")
        run_occ(container, "app:enable", app_id)
        return "existing"

    archive_pathname = fetch_archive(cache_dir, app_id, entry)
    with tarfile.open(archive_pathname, "r:gz") as archive:
        validate_archive(archive, app_id, entry["version"])
        with tempfile.TemporaryDirectory(prefix=f".{app_id}.", dir=app_dir) as temporary_name:
            temporary = Path(temporary_name)
            archive.extractall(temporary, filter="data")
            staged = temporary / app_id
            if not staged.is_dir() or staged.is_symlink():
                fail(f"Archive did not create an app directory: {app_id}")
            owner = app_dir.stat()
            for path in (staged, *staged.rglob("*")):
                os.chown(path, owner.st_uid, owner.st_gid, follow_symlinks=False)
            os.replace(staged, destination)

    run_occ(container, "app:enable", app_id)
    if installed_version(destination) != entry["version"]:
        fail(f"Installed app version changed unexpectedly: {app_id}")
    return "installed"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--app-dir", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--container", required=True)
    parser.add_argument("--install-missing", action="store_true")
    args = parser.parse_args()

    lock = load_lock(args.lock)
    if not args.app_dir.is_dir() or args.app_dir.is_symlink():
        fail("App directory must exist and must not be a symlink")
    require_nextcloud_34(args.container)
    if args.install_missing and os.geteuid() != 0:
        fail("Installing app files requires root on the Docker host")
    for app_id, version in lock["bundled_apps"].items():
        require_bundled_app(args.container, app_id, version, args.install_missing)

    problems = []
    for app_id in APP_ORDER:
        entry = lock["apps"][app_id]
        destination = args.app_dir / app_id
        if not args.install_missing:
            if destination.exists() or destination.is_symlink():
                version = installed_version(destination)
                print(f"{app_id}: {version} ({'match' if version == entry['version'] else 'mismatch'})")
                if version != entry["version"]:
                    problems.append(app_id)
            else:
                print(f"{app_id}: missing")
                problems.append(app_id)
            continue
        print(f"{app_id}: {install_missing(args.app_dir, args.cache_dir, args.container, app_id, entry)}")
    if problems:
        fail("Missing or mismatched apps: " + ", ".join(problems))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, ElementTree.ParseError, tarfile.TarError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
