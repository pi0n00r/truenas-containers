#!/usr/bin/env bash
set -euo pipefail

if (( EUID != 0 )); then
	echo 'Run as root on the Nextcloud Docker host.' >&2
	exit 1
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
patch_file="$script_dir/calendar-6.7.2-widget.patch"
app_dir="${APP_DIR:-/mnt/.ix-apps/app_mounts/nextcloud/html/custom_apps/calendar}"
container="${CONTAINER:-ix-nextcloud-nextcloud-1}"
status_url="${STATUS_URL:?Set STATUS_URL to the target instance status.php URL}"
widget="$app_dir/lib/Dashboard/CalendarWidget.php"
expected_base=64fc6ec16d10bac242702114ee6d83fdc7b32f99e6d00020d7ba582f849253fb
expected_patch=56e41a0da2cafc8b5d20cb5d4e08c7f8c7c075ef3677b51af10da134ebbc78da
expected_result=d4d1097a262855cb36b9ff7f10c8b0fb3e27034fcbeab62c17993e6282480de3

die() { echo "ERROR: $*" >&2; exit 1; }
sha() { sha256sum "$1" | cut -d' ' -f1; }

[[ -f "$patch_file" && -f "$widget" ]] || die 'Patch or live widget missing'
[[ "$(sha "$patch_file")" == "$expected_patch" ]] || die 'Patch checksum mismatch'
version="$(sed -n 's:.*<version>\([^<]*\)</version>.*:\1:p' "$app_dir/appinfo/info.xml" | head -n 1)"
[[ "$version" == 6.7.2 ]] || die "Calendar version is $version, expected 6.7.2"
live_sha="$(sha "$widget")"
if [[ "$live_sha" == "$expected_result" ]]; then
	echo 'Calendar 6.7.2 timezone patch is already installed.'
	exit 0
fi
[[ "$live_sha" == "$expected_base" ]] || die "Unreviewed live widget: $live_sha"
[[ ! -e "$widget.new" ]] || die 'Existing widget.new requires investigation'

tmp="$(mktemp -d /tmp/calendar-6.7.2.XXXXXX)"
installed=0
owner="$(stat -c '%u' "$widget")"
group="$(stat -c '%g' "$widget")"
mode="$(stat -c '%a' "$widget")"
cleanup() {
	rc=$?
	if (( rc != 0 && installed == 1 )); then
		install -o "$owner" -g "$group" -m "$mode" "$tmp/preimage.php" "$widget.new"
		mv -f "$widget.new" "$widget"
		docker restart "$container" >/dev/null || true
		echo 'Original 6.7.2 widget restored after failed verification.' >&2
	fi
	rm -rf -- "$tmp"
	exit "$rc"
}
trap cleanup EXIT

mkdir -p "$tmp/stage/lib/Dashboard"
cp -- "$widget" "$tmp/preimage.php"
cp -- "$widget" "$tmp/stage/lib/Dashboard/CalendarWidget.php"
patch --batch --forward --silent -p1 -d "$tmp/stage" < "$patch_file"
candidate="$tmp/stage/lib/Dashboard/CalendarWidget.php"
[[ "$(sha "$candidate")" == "$expected_result" ]] || die 'Patched widget checksum mismatch'
docker exec -i "$container" php -l < "$candidate" >/dev/null || die 'PHP lint failed'

install -o "$owner" -g "$group" -m "$mode" "$candidate" "$widget.new"
mv -f "$widget.new" "$widget"
installed=1
[[ "$(sha "$widget")" == "$expected_result" ]] || die 'Installed widget checksum mismatch'
docker restart "$container" >/dev/null
for _ in $(seq 1 90); do
	if curl -fsS --max-time 4 "$status_url" 2>/dev/null | grep -q '"needsDbUpgrade":false'; then
		installed=0
		echo "Calendar 6.7.2 timezone patch installed: $expected_result"
		exit 0
	fi
	sleep 2
done
die 'Nextcloud did not recover within three minutes'
