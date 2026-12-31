# How SENTINEL runs

[pi-gen configuration](../sentinel-tester/config/pi-gen.conf) selects ARM64 Trixie desktop stages 0–4. The [overlay](../sentinel-tester/stage4/99-sentinel/01-run.sh) installs application files under `/usr/local/lib/sentinel`, command wrappers, desktop entries and service definitions. It does not copy a developer home directory.

| Component | When it runs | What it does |
| --- | --- | --- |
| [System dashboard](../sentinel-tester/stage4/99-sentinel/files/sentinel-dashboard.service) | At boot, under a dynamic service account | Reports machine health on loopback. Home reads `/api/status`. |
| [Home](../sentinel-tester/stage4/99-sentinel/files/home.py) | In the signed-in user's graphical session | Shows setup, charts, saved device checks, the Lab map and alerts. |
| [Session monitor](../sentinel-tester/stage4/99-sentinel/files/sentinel-watch.service) | After the user accepts setup | Samples health and configured checks on a nominal 30-second interval. Home reads its per-user snapshot. |
| [Local CLI](../sentinel-tester/stage4/99-sentinel/files/sentinel.py) | On demand | `sentinelctl status` reads measurements directly. It can work even when the dashboard service is stopped. |

## Network behavior

| Trigger | What leaves the Pi |
| --- | --- |
| Open the map or refresh Neighbors | The map reads saved results. Neighbors reads the local IPv4 neighbor cache, not a subnet sweep. |
| Save a device | The monitor checks that target on the local network. A device check uses ping; a TCP check attempts the chosen port; the Plex check requests `/identity` over local HTTP without a token. |
| Enable scheduled Internet checks | A TCP connection to `1.1.1.1:443` and DNS resolution of `example.com` through the system DNS service. |
| Enable the local Pi-hole check | Checks the FTL service and queries `example.com` via the local resolver. |
| Run a manual DNS test | Queries `example.com` (A) and `doubleclick.net` (A and AAAA) via loopback. The resolver may forward them. This can happen even if scheduled checks are off. |

These are SENTINEL's checks. The underlying OS can independently contact network services. A cache entry is not proof of availability, and a successful port check does not establish that the application works.

## Data boundary

- Setup preferences and saved endpoints: `~/.config/sentinel/choices.json` and `network.json`.
- Per-user event history: `~/.local/state/sentinel/watch-events.json`. The monitor keeps up to 120 entries.
- Live sample: `$XDG_RUNTIME_DIR/sentinel-watch/latest.json`. A snapshot older than 75 seconds is not used as a fresh result.
- Dashboard: local read-only HTTP at `127.0.0.1:8787`. Status data can include host details. Do not port-forward the service or publish raw responses.

Do not commit any of the above data. The [README illustration](assets/lab-map.png) uses the bundled renderer and synthetic fixtures. Regenerate from the root with `/usr/bin/python3 -IB tools/preview.py` on a machine with Pycairo and DejaVu fonts.
