#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
case "${1:-}" in
  packets)
    input=${2:-$root/pipeline/event_packets.jsonl}
    input="$(cd "$(dirname "$input")" && pwd)/$(basename "$input")"
    scratch=$(mktemp -d)
    trap 'rm -rf "$scratch"' EXIT
    (cd "$root/scala" && sbt --batch --no-colors \
      "runMain studio.StudioLab packets \"$input\" \"$scratch/decisions.json\"")
    cat "$scratch/decisions.json"
    ;;
  replay)
    (cd "$root/scala" && sbt --batch --no-colors \
      "runMain studio.StudioLab replay \"$root/pipeline/purchase_deliveries.jsonl\"")
    ;;
  *)
    printf 'Usage: bash scala/demo.sh packets [input.jsonl] or bash scala/demo.sh replay\n' >&2
    exit 2
    ;;
esac
