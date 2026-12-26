#!/bin/sh
set -eu
umask 0022
source_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
runtime_scripts="$source_dir/../nextcloud-fpm/configure-scripts"
cache_dir="$source_dir/image/cache"
staged_dir="$source_dir/image/staged"

if [ -e "$staged_dir" ] || [ -L "$staged_dir" ]; then
  echo 'Refusing to replace an existing image stage' >&2
  exit 1
fi

python3 - "$source_dir" "$cache_dir" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from provision_apps import fetch_archive, load_lock
source = Path(sys.argv[1])
cache = Path(sys.argv[2])
lock = load_lock(source / "app-packages.lock.yaml")
if lock.get("status") != "candidate" or lock["nextcloud"]["version"] != "34.0.7":
    raise SystemExit("Unexpected NC34 candidate lock")
for app_id, entry in lock["apps"].items():
    path = fetch_archive(cache, app_id, entry)
    print(f"{app_id} {entry['sha256']} {path.name}")
PY

python3 "$source_dir/prepare_common_image.py" \
  --lock "$source_dir/app-packages.lock.yaml" \
  --cache-dir "$cache_dir" \
  --output-dir "$staged_dir" \
  --runtime-scripts-dir "$runtime_scripts" >/dev/null
python3 "$source_dir/prepare_common_image.py" \
  --lock "$source_dir/app-packages.lock.yaml" \
  --cache-dir "$cache_dir" \
  --output-dir "$staged_dir" \
  --runtime-scripts-dir "$runtime_scripts" \
  --verify-only >/dev/null
sha256sum "$source_dir/app-packages.lock.yaml"
