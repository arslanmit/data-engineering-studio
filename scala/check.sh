#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
(
  cd "$root/scala"
  sbt --server --batch --no-colors test
  sbt --server --batch --no-colors "runMain studio.StudioLab packets \"$root/pipeline/event_packets.jsonl\" \"$scratch/scala.json\""
)
(cd "$root" && python3 -m scala.assert_parity "$scratch/scala.json")
