'use strict';

const element = id => document.getElementById(id);
const set = (id, content) => { element(id).textContent = content; };
const numberFormat = new Intl.NumberFormat('en', { maximumFractionDigits: 3 });
const numeric = (value, suffix = '') => Number.isFinite(value) ? numberFormat.format(value) + suffix : 'Unavailable';
const path = 'https://github.com/arslanmit/data-engineering-studio/blob/main/';
const scala = 'streaming/bench/src/main/scala/';
const selector = element('lab-case');
const stageSelector = element('trial-stage');
const state = { report: null, steps: [] };

function row(values, summary = false) {
  const result = document.createElement('tr');
  for (const [index, value] of values.entries()) {
    const item = document.createElement(index === 0 ? 'th' : 'td');
    if (index === 0) item.scope = 'row';
    item.textContent = value;
    result.append(item);
  }
  if (summary) result.classList.add('summary');
  return result;
}

const stageNames = {
  end_to_end: 'Send to completion of Spark trigger',
  produce_ack: 'Producer send to Kafka acknowledgement',
  kafka_to_batch: 'Kafka acknowledgement to batch start',
  batch_processing: 'Spark addBatch duration',
};

function showTrials() {
  const { warmups, trials } = state.report.benchmark;
  const stage = stageSelector.value;
  set('trial-note', `${warmups} warm-up runs before ${trials.length} recorded trials. Recorded order: ${trials.map(trial => trial.route === 'baseline' ? 'baseline' : 'balanced').join(' → ')}.`);
  set('trial-caption', `${stageNames[stage]} · milliseconds`);
  const rows = trials.map((trial, index) => {
    const duration = trial.stages_ms[stage];
    const route = trial.route === 'baseline' ? 'Baseline' : 'Balanced';
    return row([
      `${index + 1} · ${route}`, numeric(trial.throughput_eps),
      ...['p50', 'p95', 'p99', 'samples'].map(key => numeric(duration[key])),
    ]);
  });
  element('trial-rows').replaceChildren(...rows);
}

const code = {
  kafka: 'KafkaLab.scala',
  spark: 'CrashLab.scala',
  'event-time': 'CrashLab.scala',
  schema: 'KafkaLab.scala',
  benchmark: 'StreamingBench.scala',
  failover: null,
};

function kafkaCase(report) {
  const { rebalance, idempotence } = report.kafka;
  const members = rebalance.member_counts.join(' → ');
  const assignments = rebalance.partition_counts.map(counts => counts.join(' and '));
  return {
    title: 'Consumer membership and producer delivery',
    description: 'Observe partition ownership as a Kafka group gains and loses a member. Compare protocol idempotence with business event identity.',
    steps: [
      ['Start', `One member received ${assignments[0]} partitions.`],
      ['Join', `After a second consumer joined, member partition counts were ${assignments[1]}.`],
      ['Leave', `After the second consumer left, the remaining member received ${assignments[2]} partitions.`],
      ['Reconcile', `The group processed ${rebalance.events} events with ${rebalance.missing} missing and ${rebalance.duplicates} duplicate records. Final group lag was ${rebalance.group_lag_after}.`],
      ['Check identity', `A producer with idempotence enabled stored ${idempotence.physical_records} Kafka records. The payloads contained ${idempotence.unique_event_ids} unique event IDs because the application repeated a send.`],
    ],
    metrics: [
      ['Group members', members], ['Final lag', rebalance.group_lag_after], ['Producer idempotence', idempotence.enabled ? 'Enabled' : 'Disabled'],
      ['Broker sequence', idempotence.broker_last_sequence], ['Logical duplicate events', idempotence.application_duplicates],
      ['Observed client retries', idempotence.retries_observed ?? 'Unavailable'],
    ],
    question: 'When a second consumer joins, what proves a rebalance happened? Which duplicate can still reach the sink?',
    answer: 'Inspect the assignments before and after membership changes. Producer idempotence deduplicates protocol retries for the producer session. An application issuing separate send requests with the same event ID can write both records, so a sink may still need an identity check.',
  };
}

function sparkCase(report) {
  const run = report.spark.crash;
  return {
    title: 'Abrupt termination and checkpoint recovery',
    description: 'A driver processes a synthetic file stream, receives a kill signal, and restarts from the same checkpoint.',
    steps: [
      ['Write checkpoint', `${run.first_committed} events reached the sink before termination.`],
      ['Kill the driver', `The lab sent ${run.signal} and recorded exit status ${run.exit_code}.`],
      ['Restart', `Persistent query ID preserved: ${run.same_query_id ? 'yes' : 'no'}. Execution run ID changed: ${run.changed_run_id ? 'yes' : 'no'}.`],
      ['Compare IDs', `The recovered sink contained ${run.after_restart_committed} records. Reconciliation found ${run.missing_ids} missing and ${run.duplicate_ids} duplicated IDs.`],
    ],
    metrics: [
      ['Exit status', `${run.signal} · ${run.exit_code}`], ['Recovery time', numeric(run.recovery_ms, ' ms')],
      ['Committed before kill', run.first_committed], ['Cumulative after restart', run.after_restart_committed],
      ['Missing IDs', run.missing_ids], ['Duplicate IDs', run.duplicate_ids],
    ],
    question: 'What shows the new Spark process used the previous query checkpoint?',
    answer: 'The persistent query ID survives the restart, the execution run ID changes, and an independent sink reconciliation proves the expected records arrived exactly once in this fixture.',
  };
}

function eventTimeCase(report) {
  const run = report.spark.watermark;
  return {
    title: 'Event time, watermarks and late records',
    description: 'The Spark windowed query advances its event-time watermark before the lab sends late events.',
    steps: [
      ['Advance watermark', `With an event-time delay of ${run.delay_seconds} seconds, the reported watermark before late input was ${run.watermark_before_late}.`],
      ['Submit late records', `An existing window accepted ${run.accepted_late} late event. A closed window dropped ${run.dropped_late} late event.`],
      ['Finalise windows', `The checked window counted ${run.finalized_event_count} events. Spark reported ${run.rejected_late_count} record dropped by the watermark.`],
    ],
    metrics: [
      ['Watermark delay', numeric(run.delay_seconds, ' s')], ['Accepted late events', run.accepted_late],
      ['Dropped late events', run.dropped_late], ['Finalised event count', run.finalized_event_count],
    ],
    question: 'What distinguishes an out-of-order event that still updates an open window from one dropped by Spark?',
    answer: 'Compare the window with the watermark in effect when the micro-batch starts. In this fixture, subsequent data advances the watermark and closes the earlier window. The report checks both the finalized count and the dropped-row metric.',
  };
}

function schemaCase(report) {
  const run = report.kafka.schema;
  return {
    title: 'Schema compatibility and dead-letter routing',
    description: 'The validator reads two compatible event versions and routes rejected records to a Kafka dead-letter topic.',
    steps: [
      ['Read v1', `The validator accepted ${run.accepted_v1} record and supplied ${run.v1_default_currency} as the default currency.`],
      ['Read v2', `The validator accepted ${run.accepted_v2} record and preserved the provided currency, ${run.v2_currency}.`],
      ['Read dead letters', `The Kafka DLQ contained ${run.dlq_records} records. Observed reason codes were ${run.dlq_reasons.join(', ')}.`],
    ],
    metrics: [
      ['Accepted v1', run.accepted_v1], ['Accepted v2', run.accepted_v2], ['DLQ records', run.dlq_records],
      ['DLQ reason codes', run.dlq_reasons.join(' · ')],
    ],
    question: 'How does the pipeline keep an older producer working and leave rejected records available for investigation?',
    answer: 'Version 1 receives a defined default for its missing field. Version 2 carries the field explicitly. Rejected Kafka records enter a separate topic with reason codes that support diagnosis.',
  };
}

function benchmarkCase(report) {
  const { trials, warmups } = report.benchmark;
  return {
    title: 'Repeat both Kafka partition routes',
    description: 'The benchmark warms the JVM and alternates the recorded order across routing strategies. The table shows each measured trial.',
    steps: [
      ['Warm up', `${warmups} warm-up runs precede the recorded trials.`],
      ...trials.map((trial, index) => [
        `Trial ${index + 1} · ${trial.route === 'baseline' ? 'Baseline' : 'Balanced'}`,
        `Partition counts were ${trial.partition_counts.join(' / ')}. The Spark backlog fell from ${trial.peak_stream_lag} to ${trial.final_stream_lag}. Restart throughput was ${numeric(trial.throughput_eps, ' events/s')}.`,
      ]),
    ],
    metrics: [
      ['Warm-up runs', warmups], ['Measured trials', trials.length],
      ['Events per trial', trials[0].events], ['Total missing IDs', trials.reduce((sum, trial) => sum + trial.recovery.missing, 0)],
      ['Total duplicate IDs', trials.reduce((sum, trial) => sum + trial.recovery.duplicates, 0)],
    ],
    question: 'Do these trials establish that balanced routing is always faster?',
    answer: 'Compare the spread across trials, the run order, and each timing stage. These measurements characterize a bounded workload on the isolated runner. A production decision requires evidence across representative loads and infrastructure.',
  };
}

function failoverCase(report) {
  const run = report.failover;
  if (!run) return {
    title: 'Kafka broker failover',
    description: 'This capture does not include verified broker failover evidence.',
    metrics: [], steps: [],
    question: 'Which checks would establish that a replica became leader and the broker kept serving the partition?',
    answer: 'Record the original leader, stop that test broker, observe the elected leader, and verify both the original and subsequent record from the surviving brokers.',
  };
  return {
    title: 'Kafka broker failover',
    description: 'The lab stops the leader of a replicated Kafka partition and verifies the next leader and both records.',
    steps: [
      ['Identify leader', `Broker ${run.leader_before} led a partition configured with ${run.replicas} replicas.`],
      ['Stop leader', `Broker ${run.leader_after} became leader after the isolated test stopped the original broker.`],
      ['Read records', `The surviving brokers served ${run.verified_messages} verified messages.`],
    ],
    metrics: [
      ['Leader before', run.leader_before], ['Leader after', run.leader_after],
      ['Replicas', run.replicas], ['Verified messages', run.verified_messages],
    ],
    question: 'What evidence distinguishes a successful leader election from a successful data-path recovery?',
    answer: 'A different elected leader proves the leadership change. Reading the original record and an acknowledged post-failover write exercises the data path.',
  };
}

const chapters = {
  kafka: kafkaCase, spark: sparkCase, 'event-time': eventTimeCase,
  schema: schemaCase, benchmark: benchmarkCase, failover: failoverCase,
};

function showStep(index) {
  set('checkpoint', state.steps[index]?.[1] ?? '');
  for (const button of element('case-timeline').querySelectorAll('button')) {
    if (Number(button.dataset.index) === index) button.setAttribute('aria-current', 'step');
    else button.removeAttribute('aria-current');
  }
}

function showChapter() {
  const key = selector.value;
  const chapter = chapters[key](state.report);
  set('case-title', chapter.title);
  set('case-description', chapter.description);
  set('interview-question', chapter.question);
  set('reasoning', chapter.answer);
  set('case-excerpt', excerpts[key] ?? '');
  element('case-source').href = path + (code[key] ? scala + code[key] : 'streaming/resilience.sh');
  element('interview-answer').open = false;
  element('case-code').open = false;
  element('case-metrics').replaceChildren(...chapter.metrics.map(([label, value]) => {
    const pair = document.createElement('div');
    const term = document.createElement('dt');
    const data = document.createElement('dd');
    term.textContent = label;
    data.textContent = value ?? 'Unavailable';
    pair.append(term, data);
    return pair;
  }));
  state.steps = chapter.steps;
  element('case-timeline').replaceChildren(...chapter.steps.map(([label], index) => {
    const item = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.index = index;
    button.textContent = label;
    button.addEventListener('click', () => showStep(index));
    item.append(button);
    return item;
  }));
  showStep(0);
  element('benchmark-trials').hidden = key !== 'benchmark';
  if (key === 'benchmark') showTrials();
}

async function loadEvidence() {
  try {
    const response = await fetch('./resilience.json');
    if (!response.ok) throw new Error('Evidence unavailable');
    const report = await response.json();
    if (report.source !== 'measured' || !Number.isFinite(Date.parse(report.captured_at))
        || !report.failover || !report.spark?.crash || !report.spark?.watermark || !report.kafka?.rebalance
        || !report.kafka?.idempotence || !report.kafka?.schema || report.benchmark?.trials?.length !== 4) {
      throw new Error('Invalid measured evidence');
    }
    state.report = report;
    showChapter();
    element('case-result').hidden = false;
    element('raw-evidence').hidden = false;
    selector.disabled = false;
    set('evidence-status', `Measured on an isolated runner · ${new Date(report.captured_at).toISOString()} · Synthetic inputs`);
  } catch {
    selector.disabled = true;
    element('case-result').hidden = true;
    set('evidence-status', 'Recorded evidence is unavailable. The lab source remains available below.');
  }
}

// Excerpts match the implementation linked in each chapter.
const excerpts = {
  "kafka": "val groupState = admin.describeConsumerGroups(Collections.singleton(group)).all().get(20, SECONDS).get(group)\n      require(groupState.state() == ConsumerGroupState.STABLE && groupState.members().size() == members.size,\n        \"Broker reported an unexpected group assignment\")\n      val counts = groupState.members().asScala.toVector.map(_.assignment().topicPartitions().size()).sorted\n      require(counts == (if (members.size == 2) Vector(1, 2) else Vector(3)), \"Invalid partition distribution\")\n      memberCounts += groupState.members().size()\n      partitionCounts += counts\n\nUsing.resource(new KafkaProducer(producerConfig, new StringSerializer, new StringSerializer)) { producer =>\n      val ids = Seq(\"payment-a\", \"payment-b\", \"payment-b\", \"payment-c\")\n      val writes = ids.map(id => send(producer, topic, 0, id, id))\n      require(writes.map(_.offset()) == (0L until 4L), \"Unexpected producer offsets\")\n      val partition = new TopicPartition(topic, 0)\n      val states = admin.describeProducers(Collections.singleton(partition))\n        .partitionResult(partition).get(20, SECONDS).activeProducers().asScala.toVector\n      require(states.size == 1 && states.head.producerId() >= 0 && states.head.lastSequence() == 3,\n        \"Broker did not track the idempotent producer sequence\")",
  "spark": "val before = withChild(root, \"before\") { process =>\n      val evidence = awaitMarker(process, root.resolve(\"before.json\"))\n      require(process.isAlive && Files.isRegularFile(root.resolve(\"checkpoint/commits/0\")),\n        \"Initial Spark query must be active with its first durable commit\")\n      process.destroyForcibly()\n      require(process.waitFor(10, SECONDS) && process.exitValue() == 137,\n        \"Spark driver did not terminate with SIGKILL\")\n      evidence\n    }\n    writeIds(root, \"second.json\", InitialCount until TotalCount)\n    val resumeStarted = System.nanoTime()\n    val after = withChild(root, \"after\") { process =>\n      val evidence = awaitMarker(process, root.resolve(\"after.json\"))\n      require(process.waitFor(20, SECONDS) && process.exitValue() == 0, \"Spark restart failed\")\n      evidence\n    }",
  "event-time": "val windows = spark.readStream.schema(\"event_time TIMESTAMP\").json(input.toString)\n      .withWatermark(\"event_time\", \"10 seconds\")\n      .groupBy(window(col(\"event_time\"), \"10 seconds\"))\n      .count()",
  "schema": "decoded match {\n        case Right(value) => accepted += value\n        case Left(reason) =>\n          val envelope = Json.createObjectNode()\n          envelope.put(\"reason\", reason)\n          envelope.put(\"source_topic\", source)\n          envelope.put(\"source_partition\", record.partition())\n          envelope.put(\"source_offset\", record.offset())\n          envelope.put(\"original_payload\", record.value())\n          val encoded = Json.writeValueAsString(envelope)\n          send(producer, target, 0, record.key(), encoded)\n          rejected += encoded\n      }",
  "benchmark": "val trials = report.putArray(\"trials\")\n            val order = Seq(\"baseline\", \"optimized\", \"baseline\", \"optimized\", \"optimized\", \"baseline\")\n            order.zipWithIndex.foreach { case (route, index) =>\n              val result = runCase(admin, spark, workspace, events, cap, s\"$route-$index\",\n                id => if (route == \"baseline\") 0 else id % Partitions)\n              result.put(\"route\", route)\n              if (index >= 2) trials.add(result)\n            }\n            report.put(\"warmups\", 2)",
  "failover": "before=$(leader)\n[[ $before =~ ^[123]$ ]]\nprintf 'before\\n' | kafka console-producer --topic \"$topic\" --sync --producer-property acks=all\nclient=$((before%3+1))\ndocker kill \"${nodes[$before]}\"\nfor i in {1..15}; do\n  after=$(leader || true)\n  if [[ $after =~ ^[123]$ && $before != \"$after\" ]]; then break; fi\n  sleep 2\ndone\n[[ $after =~ ^[123]$ && $before != \"$after\" ]]\nprintf 'after\\n' | kafka console-producer --topic \"$topic\" --sync --producer-property acks=all\nmessages=$(kafka console-consumer --topic \"$topic\" --partition 0 --offset earliest --max-messages 2 --timeout-ms 20000)\n[[ $messages == $'before\\nafter' ]]"
};

if (location.pathname.endsWith('/resilience')) element('streaming-link').href = './streaming';
selector.addEventListener('change', showChapter);
stageSelector.addEventListener('change', showTrials);
loadEvidence();
