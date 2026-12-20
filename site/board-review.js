import { calculate, presets } from './sizing.js';

const defaults = presets.global.inputs;
export const assumptions = [
  'Daily events = active players × events per player. Peak events/s = daily events ÷ 86,400 × peak multiplier.',
  'Sizing uses ' + defaults.headroom + '× peak headroom. Kafka partitions use the higher of the ingress limit (' +
    defaults.partitionMBps + ' MB/s per partition) and the consumer limit (' +
    defaults.partitionEventsPerSecond.toLocaleString('en-US') + ' events/s per partition).',
  'Spark assumes ' + defaults.sparkEventsPerCore.toLocaleString('en-US') +
    ' events/s per core and rounds up to ' + defaults.coresPerExecutor + ' cores per executor. The same sizing assumptions apply to Spark on Databricks.',
  'Lake retention multiplies daily bytes by retention days and a ' + defaults.compressionRatio +
    ' stored-to-raw ratio. The result uses decimal GB and excludes replicas, logs and indexes.',
  'These are planning estimates. Confirm partition skew, processing rates, freshness and recovery with a representative load test.',
].join(' ');

const controls = new Set(['airflow', 'terraform']);
const serving = new Set(['bi', 'snowflake', 'duckdb']);
const storage = new Set(['lake', 'snowflake']);
const streamProcessing = new Set(['spark', 'databricks']);
const precise = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });

function formatEstimate(value) {
  return value > 0 && value < 0.01 ? '<0.01' : precise.format(value);
}

function reachable(outgoing, starts) {
  const seen = new Set(starts);
  const queue = [...starts];
  for (let index = 0; index < queue.length; index++) {
    for (const next of outgoing.get(queue[index]) ?? []) {
      if (!seen.has(next)) {
        seen.add(next);
        queue.push(next);
      }
    }
  }
  return seen;
}

function graphNotes(nodes, edges, realtime) {
  if (!nodes.length) return ['Add a source and connect its data path toward storage and a consumer or dashboard.'];

  const dataNodes = nodes.filter(node => !controls.has(node.type));
  const outgoing = new Map(dataNodes.map(node => [node.id, []]));
  for (const { from, to } of edges) {
    if (outgoing.has(from) && outgoing.has(to)) outgoing.get(from).push(to);
  }

  const byType = (types, ids) => dataNodes.filter(node => types.has(node.type) && (!ids || ids.has(node.id)));
  const sourceNodes = byType(new Set(['source']));
  if (!sourceNodes.length) return ['Add an event source so the review can trace a directed data path.'];

  const fromSources = reachable(outgoing, sourceNodes.map(node => node.id));
  const notes = [];
  if (!byType(serving, fromSources).length) {
    notes.push('Connect ingestion and processing to a warehouse, query engine or dashboard so the output has a serving path.');
  }
  if (!byType(storage, fromSources).length) {
    notes.push('Identify reachable durable storage and define replay and retention. If DuckDB provides storage, specify the persistent database or Parquet location.');
  }

  const kafka = byType(new Set(['kafka']), fromSources);
  const processors = byType(streamProcessing, fromSources);
  if (realtime) {
    const afterKafka = reachable(outgoing, kafka.map(node => node.id));
    const afterProcessing = reachable(outgoing, processors.filter(node => afterKafka.has(node.id)).map(node => node.id));
    if (!byType(serving, afterProcessing).length) {
      notes.push('For the streaming requirement, explain how a continuous source reaches the serving layer. One option is Kafka → Spark or Databricks → serving.');
    }
  }
  if (kafka.length) {
    notes.push('Check skew and rebalance recovery. A hot partition can saturate before average throughput reaches the modeled limit.');
  }
  if (processors.length) {
    notes.push('Define checkpoint storage, sink idempotency and how you verify recovery after a restart.');
  }
  if (processors.some(node => node.type === 'databricks')) {
    notes.push('For Databricks, identify the compute sizing, checkpoint location and Delta table retention that support your replay and recovery targets.');
  }

  const isolated = dataNodes.filter(node => !fromSources.has(node.id));
  if (isolated.length) {
    notes.push(whole.format(isolated.length) + (isolated.length === 1 ? ' component is' : ' components are') +
      ' outside the directed path from a source. Check link direction and missing dependencies.');
  }
  if (!notes.length) {
    notes.push('A source reaches storage and serving. Explain how freshness, retries and replay meet the stated requirements.');
  }
  return notes;
}

export function review(state) {
  const notes = graphNotes(state.nodes, state.edges, state.realtime);
  let result;
  try {
    result = calculate({
      dau: Number(state.dau),
      eventsPerPlayer: Number(state.events),
      peakMultiplier: Number(state.peak),
      eventBytes: Number(state.bytes),
      hotDays: Number(state.days),
      archiveDays: Number(state.days),
    });
  } catch (error) {
    if (!(error instanceof RangeError)) throw error;
    return { metrics: [], notes: [error.message, ...notes] };
  }

  return {
    metrics: [
      ['Daily events', whole.format(result.dailyEvents)],
      ['Peak traffic', formatEstimate(result.peakEventsPerSecond) + ' events/s'],
      ['Kafka minimum', whole.format(result.kafkaPartitions) + ' partitions'],
      ['Spark allocation', whole.format(result.sparkCores) + ' cores'],
      ['Retained lake data', formatEstimate(result.hotStorageGB + result.archiveStorageGB) + ' GB'],
    ],
    notes,
  };
}
