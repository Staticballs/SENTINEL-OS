#!/bin/bash
set -euo pipefail
[[ $EUID == 0 && $# == 1 && -f "$1" && ! -L "$1" && "$1" == /*/pi-gen/deploy/*.img ]] || exit 1
h=$(cd "$(dirname "$0")/.." && pwd -P)
tmp=$(mktemp -d); loop=''
finish() {
  if mountpoint -q "$tmp/root";then umount "$tmp/root" || return 1;fi
  if mountpoint -q "$tmp/boot";then umount "$tmp/boot" || return 1;fi
  if [[ -n "$loop" ]];then losetup -d "$loop";fi
  rmdir "$tmp/root" "$tmp/boot" "$tmp"
}
trap finish EXIT
mkdir "$tmp/root" "$tmp/boot"
loop=$(losetup --read-only --partscan --show --find "$1")
udevadm settle
[[ $(lsblk -nr -o TYPE "$loop"|grep -cx part) == 2 ]]
mount -t vfat -o ro,nosuid,nodev,noexec "${loop}p1" "$tmp/boot"
mount -t ext4 -o ro,noload,nosuid,nodev,noexec "${loop}p2" "$tmp/root"
python3 -IB "$h/scripts/audit.py" "$tmp/root" "$tmp/boot"
