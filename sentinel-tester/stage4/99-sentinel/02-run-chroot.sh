#!/bin/bash
set -eu
test "$(dpkg --print-architecture)" = arm64
test -x /usr/bin/labwc
test -x /usr/sbin/lightdm
test -f /etc/xdg/autostart/piwiz.desktop
test -x /usr/bin/dig
test -x /usr/bin/lxterminal
/usr/bin/python3 -IB /usr/local/lib/sentinel/sentinel.py --version
/usr/bin/python3 -IB -c 'import gi,cairo;gi.require_version("Gtk","3.0");gi.require_foreign("cairo"); from gi.repository import Gtk'
/usr/bin/python3 -IB -c 'import runpy; app=runpy.run_path("/usr/local/lib/sentinel/home.py"); assert app["load_net"]()==[] and not app["choices"]()'
systemctl enable sentinel-dashboard.service
systemctl disable ssh.service
systemctl set-default graphical.target
