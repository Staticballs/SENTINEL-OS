# SENTINEL OS

**A Raspberry Pi desktop for checking the health of your Pi and the devices on your network.**

[Check the source](#check-the-source) · [Build in Debian](docs/BUILD.md) · [Test a card](sentinel-tester/TESTERS.txt) · [Release checklist](docs/RELEASE.md)

| Version | System | First hardware target | Distribution |
| --- | --- | --- | --- |
| **0.3.0** | Raspberry Pi OS Desktop · Trixie · ARM64 | Raspberry Pi 3 Model B+ | Private tester source |

> **This repository is a build kit.** You cannot flash the source ZIP. A candidate image must pass a mounted-image inspection and two independent first boots before it can be shared.

![SENTINEL Home Lab map showing a sample media server, workstation, storage, DNS and Internet checks](docs/assets/lab-map.png)

*Lab map rendered by [SENTINEL Home](sentinel-tester/stage4/99-sentinel/files/home.py) with simulated results and fictional addresses. Lines represent checks, not physical cables.*

## What you can monitor

- **Pi health:** CPU temperature, memory, root storage and local service status. A separate read-only dashboard runs on the Pi at `http://127.0.0.1:8787/`.
- **Network:** Save up to 15 checks for your own devices. Choose ping, a single TCP port or Plex. The Lab map shows the last 16 samples for the selected check. Neighbors reads the local IPv4 cache; it is not a complete device inventory.
- **Alerts:** Review confirmed failures and recoveries locally. One missed network sample does not create a failure alert.

The first login starts with an empty device list. Scheduled Internet and local Pi-hole checks are off by default. Pi-hole and Unbound are not bundled. [What sends traffic?](docs/ARCHITECTURE.md#network-behavior)

## Check the source

On Debian, from the repository root as a **regular user**:

```bash
sudo apt install python3 python3-cairo fonts-dejavu-core
bash tools/verify.sh
```

This checks file hashes, shell syntax, offline fixtures, version consistency and local documentation links. It does not build, mount or flash an image. Use a [dedicated Debian 13 VM](docs/BUILD.md) for a full build.

## Find your way around

| Task | Start here |
| --- | --- |
| Build from a checkout or troubleshoot the VM | [Builder guide](docs/BUILD.md) · [Original kit instructions](sentinel-tester/README.md) |
| Check the installed system or run setup again | [First boot and diagnostics](docs/OPERATIONS.md) |
| Verify and write the image to a spare card | [Tester instructions](sentinel-tester/TESTERS.txt) |
| Review services, privacy and network activity | [Architecture](docs/ARCHITECTURE.md) · [Security](SECURITY.md) |
| Submit a change or review a candidate | [Contributing](CONTRIBUTING.md) · [Release gates](docs/RELEASE.md) · [Changelog](CHANGELOG.md) |

## Distribution

This checkout is for private evaluation. No project license has been selected. Keep builds internal until the maintainer has reviewed redistribution rights and source obligations for the complete image.
