const byId = id => document.getElementById(id);
const route = [
  ['/', 'Purchase Replay', 'Show the revenue impact of a repeated payment.'],
  ['/sql-lab', 'SQL Playground', 'Group by transaction ID and verify the result.'],
  ['/python-lab', 'Python Playground', 'Reject malformed levels at the boundary.'],
  ['/traffic', 'Traffic Storm', 'Compare lag, partition skew, and cost.'],
  ['/recovery', 'Frozen Pipeline', 'Resume from a durable checkpoint.'],
  ['/revenue', 'Missing Revenue', 'Block publication until the source matches.'],
  ['/incident', 'Ultimate Incident', 'Decide when it is safe to publish.'],
];
const lengths = {3: 1, 10: 3, 30: 7};
let remaining;
let deadline;
let interval;

function renderRoute() {
  const entries = route.slice(0, lengths[byId('duration').value]).map(([path, name, goal]) => {
    const item = document.createElement('li');
    const link = document.createElement('a');
    link.target = '_blank';
    link.rel = 'noopener';
    link.href = path + (path.endsWith('-lab') && byId('challenge').checked ? '?challenge=1' : '');
    link.textContent = name;
    const description = document.createElement('p');
    description.textContent = goal;
    item.append(link, description);
    return item;
  });
  byId('route').replaceChildren(...entries);
}

function renderTime() {
  const seconds = Math.ceil(remaining / 1000);
  byId('remaining').textContent = [Math.floor(seconds / 60), seconds % 60]
    .map(value => String(value).padStart(2, '0')).join(':');
}

function stop(message, button) {
  clearInterval(interval);
  interval = undefined;
  byId('status').textContent = message;
  byId('start').textContent = button;
}

function tick() {
  remaining = Math.max(0, deadline - performance.now());
  renderTime();
  if (remaining === 0) stop('Time is up.', 'Restart timer');
}

function reset() {
  remaining = Number(byId('duration').value) * 60000;
  stop('Timer ready.', 'Start timer');
  renderTime();
}

byId('duration').addEventListener('change', () => {
  reset();
  renderRoute();
});
byId('challenge').addEventListener('change', renderRoute);
byId('reset').addEventListener('click', reset);
byId('start').addEventListener('click', () => {
  if (interval !== undefined) {
    tick();
    if (remaining > 0) stop('Timer paused.', 'Resume timer');
    return;
  }
  if (remaining === 0) reset();
  deadline = performance.now() + remaining;
  byId('start').textContent = 'Pause timer';
  byId('status').textContent = 'Timer running.';
  interval = setInterval(tick, 200);
});
reset();
renderRoute();
