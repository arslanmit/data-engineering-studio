#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]] || {
  echo 'Run via Isolated streaming benchmark on a fresh GitHub-hosted VM.' >&2
  exit 2
}
cd "$(dirname "$0")/.."
scratch=$(mktemp -d "$RUNNER_TEMP/streaming.XXXXXXXX")
cp -R streaming/infra "$scratch/config"
tf() { terraform -chdir="$scratch/config" "$@"; }
broker=
applied=no
cleanup() {
  local failed=0
  if [[ -n "$broker" ]]; then docker rm -f "$broker" || failed=1; fi
  if [[ $applied == yes ]]; then
    tf destroy -auto-approve -input=false || failed=1
    [[ -z $(tf state list) ]] || failed=1
  fi
  rm -rf -- "$scratch"
  if (( failed )); then exit 1; fi
  echo 'Isolated workload removed'
}
trap cleanup EXIT
tf init -input=false
tf validate
tf test
applied=yes
tf apply -auto-approve -input=false
export EVENTS CAP
EVENTS=$(tf output -raw events)
CAP=$(tf output -raw cap)
[[ $(tf output -raw partitions) == 3 ]]
export REPORT_PATH="$scratch/report.json" SPARK_LOCAL_IP=127.0.0.1
export COURSIER_REPOSITORIES=https://repo.maven.apache.org/maven2
printf '[repositories]\nlocal\nmaven-central: %s\n' "$COURSIER_REPOSITORIES" >"$scratch/repos"
export JDK_JAVA_OPTIONS="-Dsbt.repository.config=$scratch/repos -Dsbt.override.build.repos=true"
broker=$(docker run -d --rm --memory=1536m --cpus=2 --network host \
  -e KAFKA_NODE_ID=1 -e KAFKA_PROCESS_ROLES=broker,controller \
  -e KAFKA_LISTENERS=PLAINTEXT://127.0.0.1:19092,CONTROLLER://127.0.0.1:19093 \
  -e KAFKA_ADVERTISED_LISTENERS=PLAINTEXT://127.0.0.1:19092 \
  -e KAFKA_CONTROLLER_QUORUM_VOTERS=1@127.0.0.1:19093 \
  -e KAFKA_CONTROLLER_LISTENER_NAMES=CONTROLLER \
  -e KAFKA_LISTENER_SECURITY_PROTOCOL_MAP=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT \
  -e KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=1 -e KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS=0 \
  apache/kafka:4.0.0)
for i in {1..30}; do
  if docker exec "$broker" /opt/kafka/bin/kafka-topics.sh --bootstrap-server 127.0.0.1:19092 --list; then break; fi
  if (( i == 30 )); then docker logs "$broker"; exit 1; fi
  sleep 2
done
(cd streaming/bench && sbt run)
python3 streaming/verify.py "$REPORT_PATH"
