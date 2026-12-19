'use strict';

const element = id => document.getElementById(id);
const set = (id, value) => { element(id).textContent = value; };
const formatter = new Intl.NumberFormat('en', { maximumFractionDigits: 3 });
const scenario = element('scenario');
const slider = element('time-step');
const timeline = element('timeline');
const stageNames = {
  produce_ack: 'Producer acknowledgement',
  kafka_to_batch: 'Kafka to Spark batch',
  batch_processing: 'Batch processing',
  end_to_end: 'End to end',
};
const percentiles = ['p50', 'p95', 'p99'];
let report;
let checkpoints = [];

function number(value, unit = '') {
  return Number.isFinite(value) ? `${formatter.format(value)}${unit ? ` ${unit}` : ''}` : '—';
}

function isCount(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

function isMetric(value) {
  return Number.isFinite(value) && value >= 0;
}

function isLag(value) {
  return isCount(value) || (Array.isArray(value) && value.length > 0 && value.every(isCount));
}

function validRun(run) {
  return run && isCount(run.events) && run.events > 0
    && Array.isArray(run.partition_counts) && run.partition_counts.length > 0 && run.partition_counts.every(isCount)
    && run.partition_counts.reduce((accumulator, count) => accumulator + count, 0) === run.events
    && ['peak_stream_lag', 'final_stream_lag'].every(key => isCount(run[key]))
    && ['group_lag_before', 'group_lag_after'].every(key => isLag(run[key]))
    && isMetric(run.throughput_eps) && isMetric(run.error_rate) && run.error_rate <= 1
    && Object.keys(stageNames).every(key => percentiles.every(p => isMetric(run.stages_ms?.[key]?.[p])))
    && ['first_committed', 'after_restart_committed', 'duplicates', 'missing'].every(key => isCount(run.recovery?.[key]))
    && Array.isArray(run.batches) && run.batches.length > 0
    && run.batches.every(batch => ['id', 'rows', 'remaining'].every(key => isCount(batch[key])));
}

function validReport(candidate) {
  return candidate?.source === 'measured' && Number.isFinite(Date.parse(candidate.captured_at))
    && validRun(candidate.cases?.baseline) && validRun(candidate.cases?.optimized)
    && candidate.cases.baseline.events === candidate.cases.optimized.events;
}

function showDistribution(run) {
  const busiest = Math.max(...run.partition_counts);
  const share = number(100 * busiest / run.events, '%');
  set('partition-skew', `The busiest partition received ${share} of ${number(run.events)} events.`);
  element('partition-chart').replaceChildren(...run.partition_counts.map((count, index) => {
    const item = document.createElement('li');
    const label = document.createElement('span');
    const track = document.createElement('span');
    const bar = document.createElement('span');
    const total = document.createElement('span');
    label.textContent = `Partition ${index}`;
    track.className = 'track';
    track.setAttribute('aria-hidden', 'true');
    bar.className = 'bar';
    bar.style.setProperty('--size', `${100 * count / run.events}%`);
    total.textContent = number(count, 'events');
    track.append(bar);
    item.append(label, track, total);
    return item;
  }));
}

function showLatencies(run) {
  const rows = Object.entries(stageNames).map(([key, label]) => {
    const row = document.createElement('tr');
    const heading = document.createElement('th');
    heading.scope = 'row';
    heading.textContent = label;
    row.append(heading);
    for (const percentile of percentiles) {
      const cell = document.createElement('td');
      cell.textContent = number(run.stages_ms[key][percentile]);
      row.append(cell);
    }
    return row;
  });
  element('stage-latency').tBodies[0].replaceChildren(...rows);
}

function showCheckpoint(index) {
  const checkpoint = checkpoints[index];
  if (!checkpoint) return;
  slider.value = index;
  slider.setAttribute('aria-valuetext', checkpoint.label);
  set('checkpoint', checkpoint.detail);
  for (const button of timeline.querySelectorAll('button')) {
    if (Number(button.dataset.index) === index) button.setAttribute('aria-current', 'step');
    else button.removeAttribute('aria-current');
  }
}

function lagTotal(lag) {
  return Array.isArray(lag) ? lag.reduce((sum, count) => sum + count, 0) : lag;
}

function showTimeline(run) {
  const { first_committed, after_restart_committed, duplicates, missing } = run.recovery;
  let cumulative = 0;
  checkpoints = [];
  for (const batch of run.batches) {
    cumulative += batch.rows;
    checkpoints.push({
      label: `Batch ${batch.id}`,
      detail: `Batch ${batch.id} committed ${number(batch.rows)} rows. ${number(batch.remaining)} events remained from that query's available input.`,
    });
    if (cumulative === first_committed) {
      checkpoints.push({
        label: 'Restart query',
        detail: `Spark stopped after ${number(first_committed)} committed rows. The producer added the remaining ${number(run.events - first_committed)} events. Spark restarted using the same checkpoint.`,
      });
    }
  }
  checkpoints.push({
    label: 'Sink verification',
    detail: `After restart: ${number(after_restart_committed)} cumulative rows. Sink comparison found ${number(duplicates)} duplicates and ${number(missing)} missing events.`,
  });
  slider.max = checkpoints.length - 1;
  timeline.replaceChildren(...checkpoints.map(({ label }, index) => {
    const item = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.index = index;
    button.textContent = label;
    button.addEventListener('click', () => showCheckpoint(index));
    item.append(button);
    return item;
  }));
  set('group-offsets', `The independent Kafka audit group’s lag went from ${number(lagTotal(run.group_lag_before))} to ${number(lagTotal(run.group_lag_after))} events. Spark progress was recovered from its checkpoint.`);
  showCheckpoint(0);
}

function showScenario() {
  const run = report.cases[scenario.value];
  set('throughput', number(run.throughput_eps, 'events/s'));
  set('peak-lag', number(run.peak_stream_lag, 'events'));
  set('final-lag', number(run.final_stream_lag, 'events'));
  set('error-rate', number(run.error_rate * 100, '%'));
  showDistribution(run);
  showLatencies(run);
  showTimeline(run);
  const { baseline, optimized } = report.cases;
  const delta = (a, b) => {
    if (!a) return 'no relative comparison';
    const pct = 100 * (b / a - 1);
    return pct === 0 ? 'unchanged' : Math.abs(pct).toFixed(1) + '% ' + (pct > 0 ? 'higher' : 'lower');
  };
  const speed = delta(baseline.throughput_eps, optimized.throughput_eps);
  const tail = delta(baseline.stages_ms.end_to_end.p95, optimized.stages_ms.end_to_end.p95);
  set('comparison', `Balanced vs. baseline · Restart throughput: ${number(baseline.throughput_eps)} → ${number(optimized.throughput_eps)} events/s (${speed}). End-to-end P95: ${tail}. Which trade-off matters for your SLA?`);
}

async function loadReport() {
  try {
    const response = await fetch('./streaming.json');
    if (!response.ok) throw new Error('Evidence unavailable');
    const candidate = await response.json();
    if (!validReport(candidate)) throw new Error('Invalid measured evidence');
    report = candidate;
    const timestamp = new Date(report.captured_at).toISOString();
    set('report-status', `Measured on an isolated runner · ${timestamp} · Synthetic input · Recorded results`);
    element('results').hidden = false;
    element('recovery').hidden = false;
    element('raw-report').hidden = false;
    scenario.disabled = false;
    showScenario();
  } catch {
    element('report-status').setAttribute('data-error', '');
    set('report-status', 'Measured benchmark evidence is unavailable for this build. The pipeline and implementation are available below.');
  }
}

if (location.pathname.endsWith('/streaming')) element('operations-link').href = './operations';

scenario.addEventListener('change', showScenario);
slider.addEventListener('input', () => showCheckpoint(Number(slider.value)));
loadReport();
