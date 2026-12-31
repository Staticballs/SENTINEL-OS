#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID -ne 0 ]] || { echo 'Use a regular account in the VM.';exit 1; }
grep -qx 'VERSION_CODENAME=trixie' /etc/os-release || { echo 'Use a fresh Debian 13 VM.'; exit 1; }
sudo apt-get update
sudo apt-get --no-remove install sudo git unzip python3 ca-certificates systemd systemd-sysv \
 coreutils quilt parted debootstrap zerofree zip dosfstools e2fsprogs libcap2-bin \
 grep rsync xz-utils file curl bc gpg pigz xxd arch-test kmod util-linux udev fdisk \
 gcc make bmap-tools zstd gnupg python3-cairo bash-completion
if [[ $(uname -m) == x86_64 ]]; then
 sudo apt-get --no-remove install qemu-user qemu-user-binfmt
 sudo systemctl restart systemd-binfmt
fi
sudo modprobe loop
sudo losetup -f
arch-test arm64 || { echo 'ARM64 emulation unavailable. Check qemu-user-binfmt.';exit 1; }
echo 'VM prerequisites ready. Run bash scripts/build.sh next.'
