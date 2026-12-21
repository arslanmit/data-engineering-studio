#!/usr/bin/env bash
set -euo pipefail
artifact=${1:?Pass the absolute path to the Scala release artifact}
if [[ $artifact != /* ]]; then
    printf '%s\n' 'Pass an absolute artifact path.' >&2
    exit 1
fi
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
python3 -m infra.release.verify "$artifact"
