#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
bash scala/release.sh "$work/rewards.json"
bash infra/release/check.sh "$work/rewards.json"
python3 -m delivery.rehearse "$work/rewards.json"
