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
declare -A nodes=()
applied=no
cleanup() {
  local failed=0
  for cid in "${nodes[@]}"; do docker rm -fv "$cid" || failed=1; done
  if [[ $applied == yes ]]; then
    tf destroy -auto-approve -input=false || failed=1
    [[ -z $(tf state list) ]] || failed=1
  fi
  rm -rf -- "$scratch"
  if (( failed )); then exit 1; fi
  echo 'Resilience workload removed'
}
trap cleanup EXIT
trap 'exit 130' INT TERM
tf init -input=false
tf validate
tf test
applied=yes
tf apply -auto-approve -input=false
export EVENTS CAP
EVENTS=$(tf output -raw events)
CAP=$(tf output -raw cap)
[[ $(tf output -raw resilience_brokers) == 3 ]]
export REPORT_PATH="$scratch/bench.json" SPARK_LOCAL_IP=127.0.0.1 STUDIO_ABBA=1
export CRASH_REPORT="$scratch/spark.json" KAFKA_REPORT="$scratch/kafka.json"
export COURSIER_REPOSITORIES=https://repo.maven.apache.org/maven2
printf '[repositories]\nlocal\nmaven-central: %s\n' "$COURSIER_REPOSITORIES" >"$scratch/repos"
export JDK_JAVA_OPTIONS="-Dsbt.repository.config=$scratch/repos -Dsbt.override.build.repos=true"
voters=1@127.0.0.1:19093,2@127.0.0.1:19193,3@127.0.0.1:19293
cluster=$(python3 -c 'import uuid,base64;print(base64.urlsafe_b64encode(uuid.uuid4().bytes).decode().rstrip("="))')
for i in 1 2 3; do
  port=$((18992+i*100))
  nodes[$i]=$(docker run -d --memory=1536m --cpus=1 --network host \
    -e CLUSTER_ID="$cluster" -e KAFKA_NODE_ID="$i" -e KAFKA_PROCESS_ROLES=broker,controller \
    -e KAFKA_HEAP_OPTS="-Xms384m -Xmx512m" \
    -e KAFKA_LISTENERS="PLAINTEXT://127.0.0.1:$port,CONTROLLER://127.0.0.1:$((port+1))" \
    -e KAFKA_ADVERTISED_LISTENERS="PLAINTEXT://127.0.0.1:$port" \
    -e KAFKA_CONTROLLER_QUORUM_VOTERS="$voters" -e KAFKA_CONTROLLER_LISTENER_NAMES=CONTROLLER \
    -e KAFKA_LISTENER_SECURITY_PROTOCOL_MAP=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT \
    -e KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=3 -e KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS=0 \
    apache/kafka:4.0.0)
done
client=1
kafka() {
  timeout 45 docker exec -i "${nodes[$client]}" "/opt/kafka/bin/kafka-$1.sh" \
    --bootstrap-server "127.0.0.1:$((18992+client*100))" "${@:2}"
}
for i in {1..12}; do
  if kafka topics --list; then break; fi
  if (( i == 12 )); then docker logs "${nodes[1]}"; exit 1; fi
  sleep 2
done
(cd streaming/bench && sbt 'runMain KafkaLab' && sbt 'runMain CrashLab' && sbt 'runMain StreamingBench')
topic="failover-$GITHUB_RUN_ID"
kafka topics --create --topic "$topic" --partitions 1 --replication-factor 3 --config min.insync.replicas=2
leader() {
  kafka topics --describe --topic "$topic" | awk '/Partition: 0[[:space:]]/ {for(i=1;i<=NF;i++) if($i=="Leader:") print $(i+1)}'
}
before=$(leader)
[[ $before =~ ^[123]$ ]]
printf 'before\n' | kafka console-producer --topic "$topic" --sync --producer-property acks=all
client=$((before%3+1))
docker kill "${nodes[$before]}"
for i in {1..15}; do
  after=$(leader || true)
  if [[ $after =~ ^[123]$ && $before != "$after" ]]; then break; fi
  sleep 2
done
[[ $after =~ ^[123]$ && $before != "$after" ]]
printf 'after\n' | kafka console-producer --topic "$topic" --sync --producer-property acks=all
messages=$(kafka console-consumer --topic "$topic" --partition 0 --offset earliest --max-messages 2 --timeout-ms 20000)
[[ $messages == $'before\nafter' ]]
python3 -m streaming.resilience "$scratch" "$before" "$after"
