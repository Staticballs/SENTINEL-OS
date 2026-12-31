#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
sha256sum --quiet --strict -c INPUTS.sha256
for s in scripts/*.sh stage4/99-sentinel/*-run*.sh config/pi-gen.conf; do bash -n "$s"; done
for s in stage4/99-sentinel/files/{sentinel-home,sentinelctl};do sh -n "$s";done
/usr/bin/python3 -IB tests/test.py
