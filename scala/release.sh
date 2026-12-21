#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 || $1 != /* ]]; then
  printf 'Usage: bash scala/release.sh /absolute/output.json\n' >&2
  exit 2
fi

root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
destination=$1
if [[ -d $destination ]]; then
  printf 'Choose a file path, not a directory.\n' >&2
  exit 2
fi
staged=$(mktemp "${destination}.stage.XXXXXXXX")
trap 'rm -f -- "$staged"' EXIT
(
  cd "$root"
  export STUDIO_REWARD_OUTPUT="$staged"
  sbt --server --batch --no-colors test 'runMain studio.RewardRelease'
)
mv -f -- "$staged" "$destination"
