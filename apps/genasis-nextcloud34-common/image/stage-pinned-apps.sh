#!/bin/sh
set -eu

source_root=${1:?pinned source root is required}
html_root=${2:?Nextcloud root is required}
manifest="$source_root/manifest.json"
source_apps="$source_root/apps"
target_apps="$html_root/custom_apps"
config_dir="$html_root/config"
override="$config_dir/zz-genasis-pinned-appstore.config.php"
prior="$config_dir/zz-genasis-pinned-appstore.prior"
override_source="$source_root/appstore-disabled.config.php"
selection_source="$source_root/selected-apps.sh"

for directory in "$source_root" "$source_apps" "$target_apps" "$config_dir"; do
  if [ ! -d "$directory" ] || [ -L "$directory" ]; then
    echo "Invalid pinned-app staging directory: $directory" >&2
    exit 1
  fi
done
if [ ! -f "$manifest" ] || [ -L "$manifest" ] || [ ! -f "$override_source" ] || [ -L "$override_source" ] || [ ! -f "$selection_source" ] || [ -L "$selection_source" ]; then
  echo 'Pinned-app manifest or App Store override is unavailable' >&2
  exit 1
fi
if [ -e "$override" ] || [ -L "$override" ]; then
  if [ ! -f "$override" ] || [ -L "$override" ] || ! cmp -s "$override_source" "$override"; then
    echo 'Existing App Store override is not the pinned candidate' >&2
    exit 1
  fi
fi
if [ -e "$prior" ] || [ -L "$prior" ]; then
  if [ ! -f "$prior" ] || [ -L "$prior" ]; then
    echo 'Invalid prior App Store state' >&2
    exit 1
  fi
  case "$(cat "$prior")" in
    unset|true|false) ;;
    *) echo 'Invalid prior App Store state' >&2; exit 1 ;;
  esac
elif [ -e "$override" ]; then
  echo 'Pinned App Store override has no prior state' >&2
  exit 1
fi

app_ids=$(sh "$selection_source" "$manifest")
if [ -z "$app_ids" ]; then
  echo 'Pinned-app manifest has no apps' >&2
  exit 1
fi
for app_id in $app_ids; do
  case "$app_id" in
    *[!a-z0-9_]*|'') echo "Invalid pinned app ID: $app_id" >&2; exit 1 ;;
  esac
  source_app="$source_apps/$app_id"
  target_app="$target_apps/$app_id"
  if [ ! -d "$source_app" ] || [ -L "$source_app" ] || [ ! -f "$source_app/appinfo/info.xml" ]; then
    echo "Pinned app source is incomplete: $app_id" >&2
    exit 1
  fi
  if [ -e "$target_app" ] || [ -L "$target_app" ]; then
    if [ ! -d "$target_app" ] || [ -L "$target_app" ] || [ -n "$(find "$target_app" -type l -print -quit)" ] || ! diff -qr "$source_app" "$target_app" >/dev/null; then
      echo "Existing app differs from pinned source: $app_id" >&2
      exit 1
    fi
  fi
done

staging=$(mktemp -d "$target_apps/.nc34-stage.XXXXXX")
created_apps=''
created_override=false
created_prior=false
cleanup() {
  status=$?
  trap - EXIT HUP INT TERM
  if [ "$status" -ne 0 ]; then
    for created_app in $created_apps; do
      rm -rf -- "${target_apps:?}/${created_app:?}"
    done
    if [ "$created_override" = true ]; then
      rm -f -- "$override"
    fi
    if [ "$created_prior" = true ]; then
      rm -f -- "$prior"
    fi
  fi
  rm -rf -- "$staging"
  exit "$status"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
for app_id in $app_ids; do
  target_app="$target_apps/$app_id"
  if [ -e "$target_app" ] || [ -L "$target_app" ]; then
    continue
  fi
  cp -a "$source_apps/$app_id" "$staging/$app_id"
done
if [ ! -e "$prior" ]; then
  previous='unset'
  if [ -f "$config_dir/config.php" ] && [ ! -L "$config_dir/config.php" ]; then
    previous=$(php -r "\$CONFIG = []; require \$argv[1]; echo array_key_exists('appstoreenabled', \$CONFIG) ? (\$CONFIG['appstoreenabled'] ? 'true' : 'false') : 'unset';" "$config_dir/config.php")
  fi
  case "$previous" in
    unset|true|false) ;;
    *) echo 'Invalid prior App Store state' >&2; exit 1 ;;
  esac
  temporary_prior=$(mktemp "$config_dir/.nc34-appstore-prior.XXXXXX")
  chmod 0600 "$temporary_prior"
  printf '%s\n' "$previous" > "$temporary_prior"
  mv -- "$temporary_prior" "$prior"
  created_prior=true
fi
if [ ! -e "$override" ] && [ ! -L "$override" ]; then
  created_override=true
  cp "$override_source" "$override"
  chmod 0644 "$override"
fi
for app_id in $app_ids; do
  if [ ! -d "$staging/$app_id" ]; then
    continue
  fi
  target_app="$target_apps/$app_id"
  mv "$staging/$app_id" "$target_app"
  created_apps="$created_apps $app_id"
done
