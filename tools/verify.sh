#!/usr/bin/env bash
# Run only on an ordinary Linux account. This never runs a privileged build.
set -euo pipefail
cd "$(dirname "$0")/.."
export LC_ALL=C.UTF-8
[[ $EUID -ne 0 ]] || { echo 'Use your normal user, not root.' >&2; exit 1; }
(
  cd sentinel-tester
  bash scripts/build.sh --check
)
/usr/bin/python3 -IB tools/check_repo.py
