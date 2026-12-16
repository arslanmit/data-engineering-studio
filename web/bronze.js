const byId = id => document.getElementById(id);
const form = byId('bronze');
const feedback = byId('feedback');
const submit = form.querySelector('[type=submit]');
const download = byId('download');
let verifiedQuery;
const preset = byId('last-seven-days');
const HOUR_MS = 3600000;
const REPORT_WINDOW_HOURS = 168;
for (const field of ['start-hour', 'end-hour']) {
  const select = byId(field);
  select.add(new Option('Choose hour', ''));
  for (let hour = 0; hour < 24; hour++) {
    const value = String(hour).padStart(2, '0') + ':00';
    select.add(new Option(value, value));
  }
}
function fillRange(start, end) {
  for (const [field, iso] of [['start', start], ['end', end]]) {
    byId(field + '-date').value = iso.slice(0, 10);
    byId(field + '-hour').value = iso.slice(11, 16);
  }
}

function selectLastSevenDays() {
  const end = Math.floor(Date.now() / HOUR_MS) * HOUR_MS;
  fillRange(new Date(end - REPORT_WINDOW_HOURS * HOUR_MS).toISOString(), new Date(end).toISOString());
  byId('archive-range').value = '';
  clear('Last 7 days selected. Run verification to check all 168 hours.');
}

preset.addEventListener('click', selectLastSevenDays);
selectLastSevenDays();
preset.disabled = false;
submit.disabled = false;

function utcHour(field) {
  const date = byId(field + '-date').value;
  const hour = byId(field + '-hour').value;
  return date + 'T' + hour + 'Z';
}

function clear(message) {
  verifiedQuery = undefined;
  download.hidden = true;
  byId('totals').hidden = true;
  byId('coverage').hidden = true;
  for (const id of ['events', 'players', 'purchases', 'revenue', 'coverage']) byId(id).textContent = '';
  feedback.textContent = message;
  delete feedback.dataset.outcome;
}

async function blockedMessage(response, action) {
  const issue = await response.json().catch(() => null);
  const descriptions = new Map([
    ['missing', 'Missing partition'], ['manifest', 'Invalid manifest'], ['stream', 'Mixed source streams'],
    ['checksum', 'Parquet checksum mismatch'], ['content', 'Invalid partition contents'],
    ['scope', 'Event outside the selected hour or source'], ['duplicate', 'Duplicate event or sequence'],
  ]);
  const detail = descriptions.get(issue?.reason);
  return detail && issue.hour
    ? `${action} blocked. ${detail} at ${issue.hour}.`
    : `${action} blocked. The selected range could not be verified.`;
}

form.addEventListener('input', () => clear('Range changed. Run verification again.'));
form.addEventListener('submit', async event => {
  event.preventDefault();
  const start = utcHour('start');
  const end = utcHour('end');
  const elapsed = Date.parse(end) - Date.parse(start);
  if (!Number.isFinite(elapsed) || elapsed <= 0 || elapsed > REPORT_WINDOW_HOURS * HOUR_MS) {
    clear('Choose an end hour after the start, within a range of 168 hours.');
    feedback.dataset.outcome = 'error';
    return;
  }
  const query = new URLSearchParams({start, end});
  const controls = [...form.querySelectorAll('input, select, button')];
  controls.forEach(control => { control.disabled = true; });
  clear('Verifying the selected hours…');
  try {
    const response = await fetch('/api/bronze?' + query);
    if (response.status === 404) throw new Error('Start the local server with --bronze-root.');
    if (response.status === 409) {
      throw new Error(await blockedMessage(response, 'Report'));
    }
    if (!response.ok) throw new Error('The local report could not be loaded.');
    const result = await response.json();
    for (const id of ['events', 'players', 'purchases']) byId(id).textContent = result[id];
    byId('revenue').textContent = new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'})
      .format(result.revenue_cents / 100);
    byId('coverage').textContent = result.start + ' to ' + result.end_exclusive + ' (exclusive)';
    byId('coverage').hidden = false;
    byId('totals').hidden = false;
    verifiedQuery = query.toString();
    download.hidden = false;
    feedback.textContent = 'Verified hours: ' + result.hours;
    feedback.dataset.outcome = 'correct';
  } catch (error) {
    clear(error.message);
    feedback.dataset.outcome = 'error';
  } finally {
    controls.forEach(control => { control.disabled = false; });
  }
});

async function loadArchiveRanges() {
  try {
    const response = await fetch('/api/bronze/ranges');
    if (!response.ok) return;
    const ranges = await response.json();
    if (!ranges.length) return;
    const picker = byId('archive-range');
    for (const [index, range] of ranges.entries()) {
      picker.add(new Option(`${range.start} → ${range.end_exclusive} (${range.hours} h)`, String(index)));
    }
    picker.addEventListener('change', () => {
      if (picker.value === '') return;
      const range = ranges[Number(picker.value)];
      fillRange(range.start, range.end_exclusive);
    });
    for (const field of ['start-date', 'start-hour', 'end-date', 'end-hour']) {
      byId(field).addEventListener('input', () => { picker.value = ''; });
    }
    byId('archive-picker').hidden = false;
  } catch {
    // Manual UTC entry remains available if the archive listing cannot load.
  }
}

loadArchiveRanges();

download.addEventListener('click', async () => {
  const query = verifiedQuery;
  download.disabled = true;
  try {
    const response = await fetch('/api/bronze.csv?' + query);
    if (response.status === 409) throw new Error(await blockedMessage(response, 'CSV'));
    if (!response.ok) throw new Error('The CSV could not be downloaded. Verify the range again.');
    const csv = await response.blob();
    if (verifiedQuery !== query) return;
    const url = URL.createObjectURL(csv);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'bronze-kpis.csv';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    if (verifiedQuery === query) {
      clear(error.message);
      feedback.dataset.outcome = 'error';
    }
  } finally {
    download.disabled = false;
  }
});
