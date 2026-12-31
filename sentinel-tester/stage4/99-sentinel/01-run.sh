#!/bin/bash
set -euo pipefail
: "${ROOTFS_DIR:?Only run under pi-gen}"
dest=$(realpath -e "$ROOTFS_DIR")
[[ "$dest" == /*/rootfs && -f "$dest/etc/os-release" && -x "$dest/usr/bin/python3" ]] || exit 1
cd "$(dirname "${BASH_SOURCE[0]}")"
put() { install -D -m "$1" "files/$2" "$dest/$3"; }
put 0755 sentinelctl usr/local/bin/sentinelctl
put 0755 sentinel-home usr/local/bin/sentinel-home
put 0644 sentinel.py usr/local/lib/sentinel/sentinel.py
put 0644 home.py usr/local/lib/sentinel/home.py
put 0644 web/index.html usr/local/lib/sentinel/web/index.html
put 0644 web/style.css usr/local/lib/sentinel/web/style.css
put 0644 sentinel-dashboard.service etc/systemd/system/sentinel-dashboard.service
put 0644 sentinel-watch.service etc/systemd/user/sentinel-watch.service
put 0644 sentinel-home.desktop usr/share/applications/sentinel-home.desktop
put 0644 sentinel-setup.desktop usr/share/applications/sentinel-setup.desktop
put 0644 sentinel-session.desktop etc/xdg/autostart/sentinel-session.desktop
put 0644 motd etc/motd
put 0644 release etc/sentinel-release
put 0644 journal.conf etc/systemd/journald.conf.d/60-sentinel.conf
