#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
uv run --isolated --no-project --python 3.12 --with-requirements requirements.txt python check.py
