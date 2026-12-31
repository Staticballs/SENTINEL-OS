#!/bin/bash
# Run in a dedicated VM, never on a live installation.
set -euo pipefail
cd "$(dirname "$0")/.."
base=$(pwd -P)
[[ $EUID -ne 0 && $base =~ ^/[A-Za-z0-9_./-]+$ ]] || { echo 'Use an ordinary user and a Linux path without spaces.'; exit 1; }
bash scripts/test.sh
[[ ${1:-} != --check ]] || exit 0
[[ $# -eq 0 ]] || { echo 'Usage: bash scripts/build.sh [--check]'; exit 1; }
[[ -b /dev/loop0 || -c /dev/loop-control ]] || { echo 'Linux loop devices required. See README.';exit 1; }
for t in git sudo arch-test python3 losetup sfdisk mount mountpoint parted xz rsync debootstrap mkfs.vfat sha256sum zerofree; do
 command -v "$t" >/dev/null || { echo "Install missing dependency: $t"; exit 1; }
done
[[ $(df -Pk "$base" | awk 'END{print $4}') -ge 36700160 ]] || { echo 'Need 35 GiB free on a Linux filesystem. Allow 45+ for desktop.';exit 1; }
arch-test arm64 || { echo 'Fix ARM64 emulation before continuing.'; exit 1; }
umask 022
mkdir -p builds
run=$(mktemp -d "$base/builds/clean.XXXXXXXX")
src="$run/pi-gen"
printf 'Fresh build directory: %s\n' "$run"
git clone --depth 1 --single-branch --branch arm64 https://github.com/RPi-Distro/pi-gen.git "$src"
cd "$src"
git rev-parse --verify HEAD |tee "$run/upstream.commit"
for required in stage0/prerun.sh stage2/EXPORT_IMAGE stage4/EXPORT_IMAGE stage4/prerun.sh export-image/01-user-rename/01-run.sh export-image/05-finalise/01-run.sh;do
 [[ -f "$required" ]] || { echo "Unexpected pi-gen layout: $required missing."; exit 1; }
done
grep -q 'arm64' build.sh
grep -q 'trixie' build.sh
grep -q 'DISABLE_FIRST_BOOT_USER_RENAME' export-image/01-user-rename/01-run.sh
test ! -e config && test ! -e stage4/99-sentinel || exit 1
touch stage2/SKIP_IMAGES
# No cloud seed files or alternate account provisioning.
if [[ -d stage2/04-cloud-init ]];then touch stage2/04-cloud-init/SKIP;fi
install -m644 "$base/config/pi-gen.conf" config
mkdir -p stage4/99-sentinel/files/web
while read -r sum name; do
 case "$name" in
    stage4/99-sentinel/*) install -D -m 0644 "$base/$name" "$name" ;;
 esac
done < "$base/INPUTS.sha256"
chmod 0755 stage4/99-sentinel/*-run*.sh
grep -E '  (stage4/|config/)' "$base/INPUTS.sha256" | sed 's@  config/pi-gen.conf$@  config@' > "$run/stage.sha256"
sha256sum -c "$run/stage.sha256"
[[ ! -e stage4/SKIP_IMAGES && ! -e stage4/SKIP && ! -e deploy && ! -e work ]] || exit 1
echo 'Review upstream build.sh, stage0–4, export-image and the overlay before granting sudo in this isolated VM.'
read -r -p 'Type BUILD for a new, unbooted image: ' reply
[[ "$reply" == BUILD ]] || exit 1
sha256sum -c "$run/stage.sha256"
git diff --quiet HEAD -- || exit 1
sudo /usr/bin/env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C.UTF-8 USER=root LOGNAME=root GIT_HASH="$(cat "$run/upstream.commit")" ./build.sh
shopt -s nullglob
imgs=(deploy/*.img)
[[ ${#imgs[@]} == 1 && -f "${imgs[0]}" && ! -L "${imgs[0]}" ]] || { echo 'Expected one uncompressed image. No output approved.';exit 1; }
img=$(realpath -e "${imgs[0]}")
[[ "$img" == "$src"/deploy/*.img ]] || exit 1
echo 'Checking the unbooted image. Never distribute deploy/, work/ or the VM.'
sudo /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C.UTF-8 /bin/bash "$base/scripts/inspect.sh" "$img"
mkdir -m 0700 "$run/candidate"
cd "$run/candidate"
raw=sentinel-os-0.3.0-tester-arm64.img
rawhash=$(sha256sum "$img" | cut -d' ' -f1)
xz -3 -T2 -c -- "$img" > "$raw.xz.part"
[[ "$(xz -dc "$raw.xz.part" | sha256sum | cut -d' ' -f1)" == "$rawhash" ]] || { echo 'Compression mismatch.';exit 1; }
mv "$raw.xz.part" "$raw.xz"
sha256sum "$raw.xz" > SHA256SUMS
sha256sum -c SHA256SUMS
cp "$base/TESTERS.txt" .
printf 'Inspection passed. Hardware test required.\nCandidate: %s\n' "$PWD"
cat SHA256SUMS
