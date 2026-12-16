import fixtures from './mission-fixtures.js';

const missions = {
  traffic: {
    title: 'Traffic Storm',
    question: 'Which worker count and partition routing keep lag under control within budget?',
    summary: r => `Peak lag: ${r.peak_lag}. Final lag: ${r.final_lag}. Cost units: ${r.cost_units}. ${r.passed ? 'Target met.' : 'Target missed.'}`,
  },
  packets: {
    title: 'Corrupted Packets',
    question: 'Which events pass validation, and why are others quarantined?',
    summary: rows => `${rows.length} packets. Expand the output to inspect each validation decision.`,
  },
  recovery: {
    title: 'Frozen Pipeline',
    question: 'Which checkpoint restores the interrupted ledger completely?',
    summary: r => `Checkpoint: ${r.checkpoint_after}. Replayed events: ${r.replayed_ids.length}. ${r.verified ? 'Ledger verified.' : 'Report blocked.'}`,
  },
  revenue: {
    title: 'Missing Revenue',
    question: 'When is the original archive sufficient to restore the missing hour?',
    summary: r => r.verified ? `Verified sales: ${r.sales}. Revenue: ${r.revenue_cents} USD cents.` : 'Report blocked. At least one hour could not be verified.',
  },
  incident: {
    title: 'Ultimate Incident',
    question: 'Which combination of routing, quarantine and replay lets you release the KPI?',
    summary: r => r.release ? `KPI released. Sales: ${r.sales}. Revenue: ${r.revenue_cents} USD cents.` : 'KPI blocked. Inspect the gate results for details.',
  },
};

const mission = document.querySelector('#mission');
const choice = document.querySelector('#case');
const summary = document.querySelector('#result-summary');
const output = document.querySelector('#result-json');
const source = document.querySelector('#source');

function renderCase() {
  const result = fixtures[mission.value][choice.value];
  summary.textContent = missions[mission.value].summary(result);
  output.textContent = JSON.stringify(result, null, 2);
}

function renderMission() {
  document.querySelector('#question').textContent = missions[mission.value].question;
  source.href = `https://github.com/arslanmit/data-engineering-studio/blob/main/pipeline/${mission.value}.py`;
  choice.replaceChildren(...Object.keys(fixtures[mission.value]).map(key => new Option(key, key)));
  renderCase();
}

for (const [key, config] of Object.entries(missions)) {
  mission.add(new Option(config.title, key));
}
const requested = new URLSearchParams(location.search).get('mission');
if (Object.hasOwn(missions, requested)) mission.value = requested;
mission.addEventListener('change', renderMission);
choice.addEventListener('change', renderCase);
renderMission();
