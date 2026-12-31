# SENTINEL OS 0.3.0 / private tester build kit

Build input, NOT a flashable image. This preview is derived from Raspberry Pi
OS with desktop (Trixie, ARM64). Target for the first test is the Pi 3B+.
No hardware certification, unattended installs or remote support account.
The kit has offline fixture tests. An actual build, mounted-image gate and
two-card first-boot test are required before release.

## Builder: use a dedicated Debian 13 VM

Keep the development Pi and its card untouched. No Pi connection, backup,
old image, old project directory, SD reader, credentials or personal files
are required. Use an ordinary sudo-enabled user, 4+ GB memory, network,
and preferably 50 GiB free in the guest on ext4. Do not run from a shared
Windows mount, cloud drive or FAT partition. No spaces in the Linux path.
Take a VM snapshot first. Keep other users out during the privileged build.
Do not use this as a sanitizer for old images.

Copy the source zip to Downloads inside Debian. In the Debian terminal:

    cd ~
    df -h .
    sudo apt update
    sudo apt install unzip
    unzip -q ~/Downloads/SENTINEL-OS-0.3.0-tester-build.zip
    cd ~/sentinel-tester
    bash scripts/dependencies.sh
    bash scripts/build.sh --check
    bash scripts/build.sh

Review scripts and requested packages first. The dependency step uses APT,
loads loop support and restarts binfmt for ARM emulation on x86-64. It refuses
package removals. Only use sudo when prompted by these steps. Do not run
the wrapper as root. --check runs offline fixtures and hash checks only.
The full build runs these again, then clones Raspberry Pi's current pi-gen
arm64 branch from https://github.com/RPi-Distro/pi-gen into a fresh directory.
Review that code and the overlay before typing BUILD. Any other reply stops.
The upstream commit is recorded in upstream.commit. This uses live packages
and a moving branch; it is NOT a pinned or byte-reproducible build. Private
test only. Review upstream notices, licensing, source obligations and update
policy before redistributing an OS, including to external testers.

A full run builds desktop stages 0–4 only, with one export. The kit copies
only the listed stage files and its own config into the clean checkout;
no previous HOME, personal project, live disk or VM snapshot is imported.
The checksum list catches unintended edits, not a malicious replacement.
Never add personal settings to this overlay. The ordinary builder account
is not the tester account. The upstream name pi is locked without a password
for the stock rename wizard, not a distributed username/password pair.
SSH, Wi-Fi provisioning and cloud-init seed files are off. No fixed LAN IP.
UTC is a build default. The base system may use the network for updates and
normal OS services. Choose a unique hostname on each Pi. Disable desktop
auto-login for password-gated local access; a password alone is not disk
encryption. Each tester controls their own card.

Home is installed system-wide, not copied out of a user profile. Desktop
autostart invokes "sentinel-home session". Setup accepts or defers monitoring.
An accepted profile starts a systemd user service; no forced lingering or
pre-login personal monitoring. Native Home includes system readings, service
status, saved checks, the Lab map and alerts. The local web status page is
separate. No Pi-hole, Unbound, Plex server, DNS lists, DHCP or router changes
are bundled. Optional software must be configured separately on each device.
Scheduled Internet and local Pi-hole probes start off. If enabled, Internet
checks use a TCP connection to 1.1.1.1:443 and a lookup of example.com;
the FTL test queries example.com via loopback. See the dialog before saving.
The Network list starts empty. Manual tests and added endpoints can cause
traffic. Login preferences, device lists and history are kept locally per user.
There is no upload to the image builder.

## Release gate

The build checks the overlay and chroot dependencies, mounts the new image
read-only via a loop device (no input disk argument), inspects boot + root,
and compares decompressed bytes with the audited raw file. It stops on errors.
No bypass or permissions workaround: a failed inspection is NOT a release.
Treat only a run ending with "Candidate:" and a successful exit as a candidate.
A successful run prints a path under builds/clean.*/candidate/ containing:
- sentinel-os-0.3.0-tester-arm64.img.xz
- SHA256SUMS
- TESTERS.txt

Keep logs, VM files, raw images, manifests and build trees private. Keep the
original .img.xz read-only. Checks are targeted, not proof of absolute absence
of secrets. The principal protection is never importing any personal storage.
Review release inputs locally for names, IDs, hostnames, addresses and keys.
Generic private ranges, documentation addresses, loopback and disabled public
test targets in program code are not saved devices. The tests use synthetic
fixtures, not a Pi. No real disk images are mounted by --check.

## Required acceptance test before sharing

1. Verify the checksum. Flash only a SPARE card using TESTERS.txt. The write
   erases that card. Never use the working Pi-hole card or clone a booted card.
2. Confirm the setup wizard runs before Home; create a throwaway local user.
   Check the desktop, locale, DHCP, reboot, full-screen choice, Escape, and
   localhost /healthz. Check systemctl is-enabled ssh (expect disabled), no
   saved devices, no old results, no previous networks or previous admin.
   Verify the SSH and VNC settings, sudo policy and desktop login options.
3. On that test card only, add a sample device of your own and save preferences.
   Shut down, then flash the same untouched download to a SECOND spare card.
   Choose different details. Verify the setup prompts repeat, the device and
   choices did not transfer, and /etc/machine-id differs between boots on the
   two cards but stays stable across reboot of each card. Compare locally;
   never send IDs. Verify no shared SSH keys if you enable SSH for testing.
4. Recheck SHA256SUMS in candidate. Distribute only the original, never-booted
   compressed file, checksum and tester instructions after those checks and
   a redistribution review. Share the hash over a separate trusted channel.

No loop devices? Use a full Debian VM; check sudo modprobe loop and sudo
losetup -f. No ARM support? Check qemu-user-binfmt and arch-test arm64.
If the Pi OS desktop or first-boot packages change, the chroot checks or
inspection can stop. Save only the redacted failing lines, not system files.
Each run starts fresh. Do not blindly retry with low free space. Remove old
builds only after checking for leftover mounts or restore a clean VM snapshot.
If you change reviewed sources, update INPUTS.sha256 deliberately and rerun
tests; do not bypass the checks for an unexplained mismatch.
