#!/bin/sh

manifest=${1:?pinned app manifest is required}
for app_id in $(jq -r '.apps | keys[]' "$manifest"); do
  case "$app_id" in
    notify_push) [ "${IX_NOTIFY_PUSH:-true}" = true ] || continue ;;
    previewgenerator)
      if [ "${IX_IMAGINARY:-true}" != true ] && [ "${IX_PREVIEWS:-true}" != true ]; then
        continue
      fi
      ;;
    spreed) [ "${IX_TALK:-false}" = true ] || continue ;;
    richdocuments) [ "${IX_COLLABORA:-false}" = true ] || continue ;;
    onlyoffice) [ "${IX_ONLYOFFICE:-false}" = true ] || continue ;;
    files_antivirus) [ "${IX_CLAMAV:-false}" = true ] || continue ;;
  esac
  printf '%s\n' "$app_id"
done
