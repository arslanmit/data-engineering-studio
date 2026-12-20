import {drawResult} from './charts.js';
import {execute, cancel} from './duck-engine.js';

const el = id => document.getElementById(id);
const editor = el('editor');
const exercisePicker = el('exercise');
const feedback = el('feedback');
const formatter = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
let payload;
let exercise;
let activeRun;
let deadline;
let tick;

function create(tag, text) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  return element;
}

function announce(text, tone) {
  feedback.textContent = text;
  if (tone) feedback.dataset.tone = tone;
  else delete feedback.dataset.tone;
}

function equalCell(actual, expected) {
  if (typeof actual === 'number' && typeof expected === 'number') {
    if (Number.isSafeInteger(actual) && Number.isSafeInteger(expected)) return actual === expected;
    const difference = Math.abs(actual - expected);
    return difference <= Math.max(1e-9, Math.abs(expected) * 1e-12);
  }
  return actual === expected;
}

function equalRows(actual, expected) {
  if (actual.length !== expected.length) return false;
  const matched = Array(expected.length).fill(-1);
  // Rematch a previous row when more than one numeric row falls within tolerance.
  function match(index, seen) {
    return expected.some((target, candidate) => {
      const row = actual[index];
      if (seen.has(candidate) || row.length !== target.length ||
          !row.every((value, col) => equalCell(value, target[col]))) return false;
      seen.add(candidate);
      if (matched[candidate] >= 0 && !match(matched[candidate], seen)) return false;
      matched[candidate] = index;
      return true;
    });
  }
  return actual.every((_, index) => match(index, new Set()));
}

function showResults({columns, rows, elapsedMs}) {
  el('results').hidden = false;
  el('plan').hidden = true;
  el('result-info').textContent =
    formatter.format(rows.length) + ' rows · ' + formatter.format(elapsedMs) + ' ms measured in this browser';
  const table = create('table');
  const headings = table.createTHead().insertRow();
  columns.forEach(name => {
    const cell = create('th', name);
    cell.scope = 'col';
    headings.append(cell);
  });
  const body = table.createTBody();
  rows.forEach(row => {
    const line = body.insertRow();
    row.forEach(value => {
      const cell = line.insertCell();
      cell.textContent = value === null ? 'NULL' : String(value);
      if (value === null) cell.dataset.null = '';
    });
  });
  el('result-table').replaceChildren(table);
}

function showPlan({rows, elapsedMs}) {
  el('plan').hidden = false;
  el('results').hidden = true;
  el('plan-info').textContent = formatter.format(elapsedMs) + ' ms measured in this browser';
  el('plan-text').textContent = rows.map(row => row.join('\n')).join('\n\n');
}

function showHelp(which, open) {
  el(which).setAttribute('aria-expanded', String(open));
  el(which).textContent = (open ? 'Hide ' : 'Show ') + which;
  el(which + '-text').hidden = !open;
}

function endChallenge(message, tone, expired = false) {
  clearInterval(tick);
  deadline = undefined;
  el('timer').hidden = !expired;
  el('challenge').setAttribute('aria-pressed', 'false');
  el('challenge').textContent = 'Start 3-minute challenge';
  el('hint').disabled = el('solution').disabled = false;
  if (message) announce(message, tone);
}

function updateClock() {
  const remaining = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
  el('timer').textContent = Math.floor(remaining / 60) + ':' + String(remaining % 60).padStart(2, '0');
  if (remaining === 0) {
    el('timer').dataset.expired = '';
    endChallenge('Time expired. Continue in practice or review the solution.', 'error', true);
  }
}

el('challenge').onclick = () => {
  if (deadline) {
    endChallenge('Challenge ended. The query remains in your editor.');
    return;
  }
  editor.value = exercise.starter;
  clearOutput();
  showHelp('hint', false);
  showHelp('solution', false);
  el('hint').disabled = el('solution').disabled = true;
  el('timer').hidden = false;
  delete el('timer').dataset.expired;
  deadline = Date.now() + 3 * 60 * 1000;
  el('challenge').setAttribute('aria-pressed', 'true');
  el('challenge').textContent = 'End challenge';
  announce('Challenge started. Submit a matching result before the timer ends.');
  updateClock();
  tick = setInterval(updateClock, 250);
};

function busy(on) {
  el('run').disabled = el('explain').disabled = on;
  el('cancel').hidden = !on;
  el('challenge').disabled = el('reset-query').disabled = el('use-solution').disabled = on;
  editor.readOnly = on;
  editor.setAttribute('aria-busy', String(on));
}

function stopRun() {
  if (!activeRun) return;
  activeRun = undefined;
  busy(false);
  cancel();
}

function clearOutput() {
  el("chart").replaceChildren();
  el('results').hidden = el('plan').hidden = true;
}

function selectExercise() {
  stopRun();
  endChallenge();
  clearOutput();
  exercise = payload.exercises.find(item => item.id === exercisePicker.value);
  if (!exercise) return;
  el('exercise-title').textContent = exercise.title;
  el('prompt').textContent = exercise.question;
  el('expected').textContent = 'Output columns in order · ' + exercise.columns.join(', ') +
    '. Validation checks row values and duplicate counts regardless of row order.';
  showHelp('hint', false);
  showHelp('solution', false);
  el('hint-text').textContent = exercise.hint;
  el('explanation').textContent = exercise.explanation;
  el('reference-sql').textContent = exercise.solution;
  editor.value = exercise.starter;
  announce('Run the starter query or replace it with your own.');
}

async function run(explain = false) {
  if (!exercise || activeRun) return;
  const sql = editor.value.trim();
  if (!sql) {
    announce('Enter a SQL query.', 'error');
    return;
  }
  const request = Symbol();
  activeRun = request;
  const startedInChallenge = Boolean(deadline);
  const target = exercise;
  busy(true);
  clearOutput();
  announce(explain ? 'Running EXPLAIN ANALYZE in DuckDB…' : 'Executing SQL in DuckDB…');
  try {
    const result = await execute(payload.setup, sql, explain);
    if (activeRun !== request) return;
    if (deadline) updateClock();
    if (explain) {
      showPlan(result);
      if (!startedInChallenge || deadline) {
        announce('Query plan ready. EXPLAIN ANALYZE executes the query to collect timings.');
      }
      return;
    }
    showResults(result);
    const matches = result.columns.length === target.columns.length && equalRows(result.rows, target.rows);
    el('chart').replaceChildren();
    if (matches) drawResult(el('chart'), target.id, result.rows);
    if (matches && deadline) endChallenge('Challenge passed. Result matches the reference output.', 'success');
    else if (matches) announce(startedInChallenge
      ? 'Time expired before the result returned. The output matches in practice mode.'
      : 'Result matches the reference output.', 'success');
    else announce((startedInChallenge && !deadline ? 'Time expired. ' : '') +
      'Result differs from the reference. Expected ' + target.rows.length +
      ' rows and ' + target.columns.length + ' columns. Check the grain, filters and null handling.', 'error');
  } catch (error) {
    if (activeRun === request) announce(error.message || 'DuckDB could not execute this query.', 'error');
  } finally {
    if (activeRun === request) {
      activeRun = undefined;
      busy(false);
    }
  }
}

el('hint').onclick = () => showHelp('hint', el('hint-text').hidden);
el('solution').onclick = () => showHelp('solution', el('solution-text').hidden);
function loadQuery(sql) {
  editor.value = sql;
  clearOutput();
  announce('Run the query to check its result.');
  editor.focus();
}

el('use-solution').onclick = () => loadQuery(exercise.solution);
el('reset-query').onclick = () => loadQuery(exercise.starter);
editor.addEventListener('input', () => {
  if (!el('results').hidden || !el('plan').hidden) {
    clearOutput();
    announce('Query changed. Run it again to check the result.');
  }
});
exercisePicker.onchange = selectExercise;
el('run').onclick = () => run();
el('explain').onclick = () => run(true);
el('cancel').onclick = () => { stopRun(); announce('Query cancelled.'); };
editor.addEventListener('keydown', event => {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    run();
  }
});

function present(on) {
  document.body.classList.toggle('presenter', on);
  el('present').setAttribute('aria-pressed', String(on));
  el('present').textContent = on ? 'Exit presenter view' : 'Presenter view';
}

el('present').onclick = () => present(!document.body.classList.contains('presenter'));
document.addEventListener('keydown', event => { if (event.key === 'Escape') present(false); });

fetch('./analytics.json').then(response => {
  if (!response.ok) throw new Error('Dataset request failed');
  return response.json();
}).then(data => {
  if (typeof data.setup !== 'string' || !Array.isArray(data.exercises) || !data.exercises.length) {
    throw new Error('Missing exercises');
  }
  payload = data;
  data.exercises.forEach(item => exercisePicker.add(new Option(item.title, item.id)));
  el('schema').textContent = data.schema || 'Fixture schema is unavailable for this build.';
  selectExercise();
  el('load-status').hidden = true;
  el('workspace').hidden = false;
}).catch(() => {
  el('load-status').textContent = 'Exercises are unavailable. Reload this page to try again.';
});
