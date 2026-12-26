#!/bin/sh
set -eu

umask 0022
source_dir=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
runtime_scripts=${NC34_RUNTIME_SCRIPTS_DIR:?Set NC34_RUNTIME_SCRIPTS_DIR to the selected containers source configure-scripts}
image_tag=${NC34_IMAGE_TAG:?Set NC34_IMAGE_TAG to a candidate image tag}
case "$image_tag" in
  *:34.0.7-candidate-*) ;;
  *) echo 'NC34_IMAGE_TAG must use a 34.0.7-candidate-* tag' >&2; exit 1 ;;
esac

python3 "$source_dir/prepare_common_image.py" \
  --lock "$source_dir/app-packages.lock.yaml" \
  --cache-dir "$source_dir/image" \
  --output-dir "$source_dir/image/staged" \
  --runtime-scripts-dir "$runtime_scripts" \
  --verify-only >/dev/null

lock_sha256=$(sha256sum "$source_dir/app-packages.lock.yaml" | cut -d ' ' -f 1)
if [ "${NC34_BUILD_VERIFY_ONLY:-false}" = true ]; then
  printf 'Verified NC34 image input lock %s\n' "$lock_sha256"
  exit 0
fi
docker build \
  --build-arg "LOCK_SHA256=$lock_sha256" \
  --file "$source_dir/image/Dockerfile" \
  --tag "$image_tag" \
  "$source_dir"
