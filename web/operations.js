'use strict';

const element = id => document.getElementById(id);
const set = (id, value) => { element(id).textContent = value; };
const recorded = location.pathname.endsWith('/operations.html');
const button = element('run-measurement');
const feedback = element('measurement-status');
const scenario = element('scenario');
const slider = element('time-step');
const timeline = element('timeline');
const formatter = new Intl.NumberFormat('en', { maximumFractionDigits: 3 });
const action = {
  slow_consumer: 'Restore drain capacity, then check whether lag returns to zero while throughput keeps up with incoming events.',
  stale_source: 'Investigate upstream delivery and verify that the latest committed event becomes fresh again when input resumes.',
};
let report;

function metric(value, unit = '') {
  return Number.isFinite(value) ? `${formatter.format(value)}${unit ? ` ${unit}` : ''}` : '—';
}

function healthLabel(value) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function showMetrics(prefix, sample) {
  set(`${prefix}-freshness`, metric(sample.freshness_s, 's'));
  set(`${prefix}-lag`, metric(sample.lag, 'events'));
  set(`${prefix}-throughput`, metric(sample.throughput_eps, 'events/s'));
  for (const percentile of ['p50', 'p95', 'p99']) {
    set(`${prefix}-${percentile}`, metric(sample.latency_ms[percentile], 'ms'));
  }
}

function showMeasurement(measured) {
  showMetrics('measured', measured);
  set('measured-health', healthLabel(measured.health));
  element('measured-alerts').hidden = measured.alerts.length === 0;
  set('measured-alerts', measured.alerts.join(' · '));
  set('measured-peak', metric(measured.peak_lag, 'events'));
  const captured = new Date(measured.captured_at).toISOString();
  const capture = recorded ? 'Build-time measurement' : 'Measurement completed';
  feedback.textContent = `${capture} · ${captured} · ${measured.events} events committed.`;
  element('measured-metrics').hidden = false;
  set('measured-samples', `${measured.samples} latency samples · ${measured.attempts} attempts · ${metric(measured.error_rate * 100, '%')} errors.`);
  const rows = [['Queue', measured.stages_ms.queue], ['Processing', measured.stages_ms.processing]];
  element('measured-stages').replaceChildren(...rows.map(([name, latencies]) => {
    const row = document.createElement('tr');
    const label = document.createElement('th');
    label.scope = 'row';
    label.textContent = name;
    row.append(label);
    for (const percentile of ['p50', 'p95', 'p99']) {
      const cell = document.createElement('td');
      cell.textContent = metric(latencies[percentile], 'ms');
      row.append(cell);
    }
    return row;
  }));
  element('stage-measurements').hidden = false;
}

function showWindow(index) {
  const window = report.simulations[scenario.value].timeline[index];
  slider.value = index;
  slider.setAttribute('aria-valuetext', `Second ${window.second}, ${window.stage}`);
  set('time-label', `t+${window.second}s`);
  set('stage', window.stage);
  const health = element('pipeline-health');
  health.textContent = healthLabel(window.health);
  health.toggleAttribute('data-alert', window.alerts.length > 0);
  showMetrics('sim', window);
  set('sim-arrivals', metric(window.arrivals, 'events/s'));
  set('sim-capacity', metric(window.capacity, 'events/s'));
  const alerts = window.alerts.length ? window.alerts : ['No active alerts'];
  element('alerts').replaceChildren(...alerts.map(message => {
    const item = document.createElement('li');
    item.textContent = message;
    return item;
  }));
  for (const item of timeline.querySelectorAll('button')) {
    if (Number(item.dataset.index) === index) item.setAttribute('aria-current', 'step');
    else item.removeAttribute('aria-current');
  }
}

function targetSummary(target) {
  const verdict = target.met ? 'Met' : 'Missed';
  return `${verdict} · ${target.good}/${target.eligible} good windows · ${target.percent}% vs. ${target.target}% target`;
}

function showScenario() {
  const incident = report.simulations[scenario.value];
  // Both incidents share one scale. Otherwise a small queue would look like a large one.
  const peak = Math.max(1, ...Object.values(report.simulations).flatMap(({timeline}) => timeline.map(window => window.lag)));
  slider.max = incident.timeline.length - 1;
  timeline.replaceChildren(...incident.timeline.map((window, index) => {
    const item = document.createElement('li');
    const step = document.createElement('button');
    const track = document.createElement('span');
    const bar = document.createElement('span');
    const label = document.createElement('span');
    step.type = 'button';
    step.dataset.index = index;
    step.toggleAttribute('data-alert', window.alerts.length > 0);
    step.setAttribute('aria-label', `Second ${window.second}, ${window.stage}, lag ${window.lag}`);
    track.className = 'bar-track';
    track.setAttribute('aria-hidden', 'true');
    bar.className = 'bar';
    bar.style.setProperty('--lag-height', `${window.lag / peak * 100}%`);
    track.style.setProperty('--limit', `${report.thresholds.lag / peak * 100}%`);
    label.textContent = `+${window.second}s`;
    track.append(bar);
    step.append(track, label);
    step.addEventListener('click', () => showWindow(index));
    item.append(step);
    return item;
  }));
  const thresholds = report.thresholds;
  set('thresholds', `The SLO requires freshness ≤ ${thresholds.freshness_s} s, lag ≤ ${thresholds.lag} events and observed P95 ≤ ${thresholds.p95_ms} ms. The example SLA allows freshness up to ${thresholds.sla_freshness_s} s.`);
  set('slo', targetSummary(incident.slo));
  set('sla', targetSummary(incident.sla));
  set('root-cause', incident.root_cause);
  set('next-step', action[scenario.value]);
  element('diagnosis').open = false;
  showWindow(0);
}

async function loadReport() {
  button.disabled = true;
  feedback.removeAttribute('data-error');
  element('measured-metrics').hidden = true;
  element('stage-measurements').hidden = true;
  element('simulation').hidden = true;
  feedback.textContent = recorded ? 'Loading the published build capture…' : 'Measuring the isolated pipeline…';

  try {
    const response = recorded
      ? await fetch('./operations.json')
      : await fetch('./api/operations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: '{}',
      });
    if (!response.ok) throw new Error('Report request failed');
    const payload = await response.json();
    const incidents = Object.entries(payload.simulations);
    if (payload.measured.source !== 'measured' || !incidents.length
      || incidents.some(([, incident]) => incident.source !== 'simulation' || !incident.timeline.length)) {
      throw new Error('Invalid report origins or empty timeline');
    }
    report = payload;
    const previous = scenario.value;
    scenario.replaceChildren(...incidents.map(([id, incident]) => new Option(incident.title, id)));
    if (Object.hasOwn(report.simulations, previous)) scenario.value = previous;
    showMeasurement(report.measured);
    showScenario();
    element('simulation').hidden = false;
  } catch {
    element('measured-metrics').hidden = true;
    element('stage-measurements').hidden = true;
    element('simulation').hidden = true;
    feedback.textContent = recorded
      ? 'Could not load the build capture. Reload the evidence to try again.'
      : 'Could not complete the isolated measurement. Check the Studio server and try again.';
    feedback.setAttribute('data-error', '');
  } finally {
    button.disabled = false;
  }
}

scenario.addEventListener('change', showScenario);
slider.addEventListener('input', () => showWindow(Number(slider.value)));
button.addEventListener('click', loadReport);
button.disabled = false;
if (recorded) {
  button.textContent = 'Reload published evidence';
  loadReport();
}
