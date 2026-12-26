#!/bin/sh
set -eu

source_root=${1:-/opt/nc34-pinned}
html_root=${2:-/var/www/html}
target_root="$html_root/custom_apps"
override="$html_root/config/zz-genasis-pinned-appstore.config.php"
prior="$html_root/config/zz-genasis-pinned-appstore.prior"

if [ ! -f "$override" ] || [ -L "$override" ] || ! cmp -s "$source_root/appstore-disabled.config.php" "$override"; then
  echo 'Pinned App Store override changed before cleanup' >&2
  exit 1
fi
if [ ! -f "$prior" ] || [ -L "$prior" ]; then
  echo 'Prior App Store state is unavailable' >&2
  exit 1
fi
previous=$(cat "$prior")
case "$previous" in
  unset|true|false) ;;
  *) echo 'Invalid prior App Store state' >&2; exit 1 ;;
esac
for app_id in $(sh "$source_root/selected-apps.sh" "$source_root/manifest.json"); do
  case "$app_id" in
    *[!a-z0-9_]*|'') echo "Invalid pinned app ID: $app_id" >&2; exit 1 ;;
  esac
  source_app="$source_root/apps/$app_id"
  target_app="$target_root/$app_id"
  if [ ! -d "$target_app" ] || [ -L "$target_app" ] || [ -n "$(find "$target_app" -type l -print -quit)" ] || ! diff -qr "$source_app" "$target_app" >/dev/null; then
    echo "Pinned app changed before App Store restoration: $app_id" >&2
    exit 1
  fi
done
if ! occ status --output=json | jq -e '.installed == true and .maintenance == false and .needsDbUpgrade == false and (.versionstring | startswith("34.0.7"))' >/dev/null; then
  echo 'Nextcloud 34.0.7 is not healthy after pinned configuration' >&2
  exit 1
fi
occ config:system:delete appstoreenabled --no-interaction >/dev/null
if [ "$previous" != unset ]; then
  occ config:system:set appstoreenabled --type=boolean --value="$previous" --no-interaction >/dev/null
fi
rm -- "$override"
rm -- "$prior"
