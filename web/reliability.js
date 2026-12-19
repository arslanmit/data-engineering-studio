const lab = document.getElementById('reliability');
const button = lab.querySelector('button[type="submit"]');
const choices = lab.querySelector('fieldset');
const feedback = document.getElementById('feedback');
const totals = document.getElementById('reliability-totals');
const trace = document.getElementById('reliability-trace');
const recorded = location.pathname.endsWith('/reliability.html');

const lessons = {
  late: {
    concept: 'The event timestamp determines the partition. An arrival after closing still belongs to its original UTC hour. The scheduler detects a source snapshot mismatch and the lab rebuilds that hour.',
    code: [
      'append_late_event_to_source()',
      'check = cycle(source, archive_root, now=boundary, lookback=2)',
      'if check detects a source snapshot mismatch:',
      '    rebuild_only_the_affected_hour_from_source()',
      'assert report(archive_root, start, end) matches the source',
      'assert retry leaves the verified output unchanged',
    ].join('\n'),
  },
  missing: {
    concept: 'The report requires a complete time range. An omitted hour could make a partial total look valid. The quality gate blocks the range until the scheduler backfills the missing hour.',
    code: [
      'remove_one_partition_from_the_lab_archive()',
      'expect PartitionError from report(archive_root, start, end)',
      'cycle(source, archive_root, now=boundary, lookback=2)',
      'assert report(archive_root, start, end) matches the source',
      'assert retry leaves the verified output unchanged',
    ].join('\n'),
  },
  corrupt: {
    concept: 'A checksum detects changes to a Parquet file after publication. The recovery step moves the damaged partition aside and rebuilds it from source records before allowing the report.',
    code: [
      'damage_a_parquet_file_in_the_lab_archive()',
      'expect PartitionError from report(archive_root, start, end)',
      'quarantine_the_affected_partition()',
      'cycle(source, archive_root, now=boundary, lookback=2)',
      'assert report(archive_root, start, end) matches the source',
      'assert retry leaves the verified output unchanged',
    ].join('\n'),
  },
};

if (recorded) {
  document.getElementById('reliability-mode').textContent = 'Recorded results from isolated Python and DuckDB runs';
  button.textContent = 'Replay recorded run';
  feedback.textContent = 'Choose a scenario to replay its recorded checks.';
}

function showResult(result, scenario) {
  document.getElementById('events-before').textContent = result.before;
  document.getElementById('events-after').textContent = result.recovered ? result.after : 'Unavailable';
  document.getElementById('gate-status').textContent = result.blocked ? 'Blocked' : 'Open';
  document.getElementById('gate-check').textContent = result.gate === 'archive' ? 'Source snapshot' : 'DuckDB report';
  document.getElementById('recovery-status').textContent = result.recovered ? 'Verified' : 'Failed';
  document.getElementById('retry-status').textContent = result.idempotent ? 'Unchanged' : 'Changed';
  document.getElementById('lab-steps').replaceChildren(...result.steps.map(step => {
    const item = document.createElement('li');
    const title = document.createElement('strong');
    const detail = document.createElement('p');
    title.textContent = step.title;
    detail.textContent = step.detail;
    item.append(title, detail);
    return item;
  }));
  document.getElementById('lab-concept').textContent = lessons[scenario].concept;
  document.getElementById('lab-code').textContent = lessons[scenario].code;
  totals.hidden = false;
  trace.hidden = false;

  const passed = result.blocked && result.recovered && result.idempotent;
  feedback.textContent = passed
    ? 'Fault detected. Verified reporting resumed and the retry left the output unchanged.'
    : 'At least one reliability check failed. Review the execution trace.';
  feedback.dataset.outcome = passed ? 'correct' : 'error';
}

function clearResult() {
  trace.hidden = true;
  totals.hidden = true;
  delete feedback.dataset.outcome;
}

lab.addEventListener('change', () => {
  clearResult();
  feedback.textContent = recorded ? 'Replay the selected scenario to see its recorded checks.' : 'Run the selected scenario to inspect the result.';
});

lab.addEventListener('submit', async event => {
  event.preventDefault();
  const scenario = new FormData(lab).get('scenario');
  button.disabled = true;
  choices.disabled = true;
  clearResult();
  feedback.textContent = recorded ? 'Loading recorded results…' : 'Verifying the isolated pipeline…';

  try {
    const response = recorded
      ? await fetch('./reliability.json')
      : await fetch('./api/reliability', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scenario }),
      });
    if (!response.ok) throw new Error('Reliability results unavailable');
    const payload = await response.json();
    const result = recorded ? payload[scenario] : payload;
    if (result?.scenario !== scenario || !Array.isArray(result.steps)) throw new Error('Invalid scenario result');
    showResult(result, scenario);
  } catch {
    clearResult();
    feedback.textContent = recorded
      ? 'Could not load recorded evidence. Reload the page and try again.'
      : 'Could not complete the isolated run. Check the Studio server and try again.';
    feedback.dataset.outcome = 'error';
  } finally {
    choices.disabled = false;
    button.disabled = false;
  }
});

button.disabled = false;
