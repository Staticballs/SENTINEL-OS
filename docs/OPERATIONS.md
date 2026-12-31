# First boot and diagnostics

Use this page **after** you have verified and flashed an approved candidate. For the actual write procedure, follow [TESTERS.txt](../sentinel-tester/TESTERS.txt). A source archive is not a disk image.

## At the Pi

Connect the display, keyboard and mouse before booting. Create your local account in Raspberry Pi setup. If you reach a desktop without being asked to create an account, stop and report a first-boot failure. Do not reuse a staging login.

Choose a unique hostname and review desktop auto-login. Sign in normally. Open **SENTINEL Setup**, or run `sentinel-home setup` from the desktop terminal without sudo. Leave Internet and local DNS checks off during the baseline test. Save, then press **Esc** in Home to return to the desktop.

## Check the installation

Run these commands separately. Some fields can identify your network; view the output locally.

| Command | What to expect |
| --- | --- |
| `sentinelctl --version` | SENTINEL OS 0.3.0 |
| `sentinelctl status` | Local system readings, even if the browser is closed |
| `curl -fsS http://127.0.0.1:8787/healthz` | `ok` from the system dashboard |
| `systemctl is-enabled ssh` | `disabled` on a clean card; the command can return nonzero for that expected state |
| `systemctl --user is-active sentinel-watch.service` | `active` after accepting setup in your login session |
| `sentinel-home status` | A current sample after the monitor starts; no imported devices |
| `sentinel-home health` | Recent monitor readings or a missing-sensor state |

## If something looks wrong

- **Home was deferred:** rerun `sentinel-home setup` in a graphical terminal. Do not run the desktop as root.
- **Local CLI works but the browser fails:** check `systemctl is-active sentinel-dashboard.service` and the health URL on the Pi. No port forwarding is needed.
- **Health page works but the map is stale:** check the user service in the same signed-in session. Wait for the next sample. A healthy system service does not mean the session monitor is running.
- **Pi-hole or Unbound says not installed:** expected on a clean build. Leave the optional checks off. Do not change the router to test Home.
- **A device is missing from Neighbors:** it may simply be absent from the local cache. Review the address on a device you own before adding a check.
- **Another user's data is visible:** stop testing. Keep both cards private and follow the [security reporting procedure](../SECURITY.md).

For hardware acceptance, use a second spare card and the [two-card record](RELEASE.md#acceptance-record). Never redistribute a card after boot.
