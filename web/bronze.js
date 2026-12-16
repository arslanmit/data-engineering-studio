const byId = id => document.getElementById(id);
const form = byId('bronze');
const feedback = byId('feedback');
const submit = form.querySelector('button');
for (const field of ['start-hour', 'end-hour']) {
  const select = byId(field);
  select.add(new Option('Choose hour', ''));
  for (let hour = 0; hour < 24; hour++) {
    const value = String(hour).padStart(2, '0') + ':00';
    select.add(new Option(value, value));
  }
}
submit.disabled = false;

function utcHour(field) {
  const date = byId(field + '-date').value;
  const hour = byId(field + '-hour').value;
  return date + 'T' + hour + 'Z';
}

function clear(message) {
  byId('totals').hidden = true;
  byId('coverage').hidden = true;
  for (const id of ['events', 'players', 'purchases', 'revenue', 'coverage']) byId(id).textContent = '';
  feedback.textContent = message;
  delete feedback.dataset.outcome;
}

form.addEventListener('input', () => clear('Range changed. Run verification again.'));
form.addEventListener('submit', async event => {
  event.preventDefault();
  const start = utcHour('start');
  const end = utcHour('end');
  const elapsed = Date.parse(end) - Date.parse(start);
  if (!Number.isFinite(elapsed) || elapsed <= 0 || elapsed > 168 * 3600000) {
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
    if (response.status === 409) throw new Error('Report blocked. One or more hours could not be verified.');
    if (!response.ok) throw new Error('The local report could not be loaded.');
    const result = await response.json();
    for (const id of ['events', 'players', 'purchases']) byId(id).textContent = result[id];
    byId('revenue').textContent = new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'})
      .format(result.revenue_cents / 100);
    byId('coverage').textContent = result.start + ' to ' + result.end_exclusive + ' (exclusive)';
    byId('coverage').hidden = false;
    byId('totals').hidden = false;
    feedback.textContent = 'Verified hours: ' + result.hours;
    feedback.dataset.outcome = 'correct';
  } catch (error) {
    clear(error.message);
    feedback.dataset.outcome = 'error';
  } finally {
    controls.forEach(control => { control.disabled = false; });
  }
});
