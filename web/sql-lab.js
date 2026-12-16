const form = document.getElementById('exercise');
const query = document.getElementById('query');
const outcome = document.getElementById('outcome');
const rows = document.getElementById('rows');
const button = form.querySelector('button');
const challenge = new URLSearchParams(location.search).get('challenge') === '1';
document.getElementById('challenge-mode').hidden = !challenge;
document.getElementById('expected-panel').hidden = challenge;

function format(records) {
  return [form.dataset.columns ?? 'transaction_id | cents', ...records.map(([key, cents]) => key + ' | ' + cents)].join('\n');
}

form.addEventListener('input', () => {
  rows.hidden = true;
  outcome.textContent = 'Query edited. Run it to check the result.';
});
form.addEventListener('submit', async event => {
  event.preventDefault();
  button.disabled = true;
  query.readOnly = true;
  rows.hidden = true;
  outcome.textContent = 'Running the query…';
  try {
    const response = await fetch(form.dataset.endpoint ?? '/api/sql-lab', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({query: query.value, challenge}),
    });
    if (response.status === 404) throw new Error('Start the local server with --sql-lab.');
    if (!response.ok) throw new Error('The local exercise could not run this request.');
    const result = await response.json();
    outcome.textContent = result.error ?? (result.passed ? 'Passed both fixtures.' : 'The exercise did not pass both fixtures.');
    if (result.rows) {
      document.getElementById('observed').textContent = format(result.rows);
      if (!challenge) document.getElementById('expected').textContent = format(result.expected);
      rows.hidden = false;
    }
  } catch (error) {
    outcome.textContent = error.message;
  } finally {
    button.disabled = false;
    query.readOnly = false;
  }
});
