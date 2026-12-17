const form = document.getElementById('exercise');
const query = document.getElementById('query');
const outcome = document.getElementById('outcome');
const rows = document.getElementById('rows');
const button = form.querySelector('button');
const exercise = document.getElementById('sql-exercise') ?? document.getElementById('python-exercise');
if (exercise) {
  const heading = document.querySelector('main h1');
  const brief = document.getElementById('exercise-brief');
  const salesBrief = brief.textContent;
  exercise.addEventListener('change', () => {
    if (exercise.id === 'python-exercise') {
      const useFunction = exercise.value === 'function';
      heading.textContent = useFunction ? 'Write a validation function.' : 'Which levels are valid?';
      brief.textContent = useFunction
        ? 'Define validate(level, is_integer). Use if and return to handle the type and range checks.'
        : salesBrief;
      document.getElementById('query-label').textContent = useFunction ? 'Your Python function' : 'Your Python expression';
      query.value = useFunction ? 'def validate(level, is_integer):\n    return is_integer' : 'is_integer';
    } else {
      const replays = exercise.value === 'replays';
      heading.textContent = replays ? 'Find repeated deliveries.' : 'One row per sale.';
      brief.textContent = replays
        ? 'Return one row per transaction ID that appears more than once, with its amount in cents. Omit transactions delivered once.'
        : salesBrief;
    }
    rows.hidden = true;
    outcome.textContent = 'Exercise changed. Run your query to check it.';
  });
}
const challenge = new URLSearchParams(location.search).get('challenge') === '1';
document.getElementById('challenge-mode').hidden = !challenge;
document.getElementById('expected-panel').hidden = challenge;

function format(records) {
  return [form.dataset.columns ?? 'transaction_id | cents', ...records.map(([key, cents]) => key + ' | ' + cents)].join('\n');
}

form.addEventListener('input', () => {
  rows.hidden = true;
  outcome.textContent = 'Code edited. Run it to check the result.';
});
form.addEventListener('submit', async event => {
  event.preventDefault();
  button.disabled = true;
  if (exercise) exercise.disabled = true;
  const payload = {query: query.value, challenge};
  if (exercise) payload.exercise = exercise.value;
  query.readOnly = true;
  rows.hidden = true;
  outcome.textContent = 'Running the exercise…';
  try {
    const response = await fetch(form.dataset.endpoint ?? '/api/sql-lab', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload),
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
    if (exercise) exercise.disabled = false;
    query.readOnly = false;
  }
});
