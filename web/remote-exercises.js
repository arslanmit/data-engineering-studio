const form = document.querySelector('#runner');
const key = document.querySelector('#presenter-key');
const exercise = document.querySelector('#remote-exercise');
const start = form.querySelector('button[type=submit]');
const cancel = document.querySelector('#cancel-run');
const refresh = document.querySelector('#refresh-run');
const status = document.querySelector('#runner-status');
const cleanup = document.querySelector('#runner-cleanup');
const link = document.querySelector('#runner-link');
let busy = false;
let active = false;

const statuses = {
  queued: 'Queued',
  requested: 'Requested',
  waiting: 'Waiting for a runner',
  pending: 'Pending',
  in_progress: 'Running',
  success: 'Passed',
  failure: 'Failed',
  cancelled: 'Cancelled',
  timed_out: 'Timed out',
  cancellation_requested: 'Cancellation requested. Refresh for the final result.',
  idle: 'Select an exercise to start.',
};
const cleanupLabels = {
  pending: 'Workspace cleanup pending.',
  verified: 'Workspace removal verified.',
  workspace_not_created: 'Workspace creation did not run.',
  unconfirmed: 'Workspace cleanup unconfirmed. Check the GitHub run.',
};

async function send(action) {
  if (busy || !form.reportValidity()) return;
  busy = true;
  start.disabled = cancel.disabled = refresh.disabled = true;
  try {
    const response = await fetch('/api/remote-exercises/' + action, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + key.value.trim()},
      body: JSON.stringify(action === 'start' ? {exercise: exercise.value} : {}),
    });
    if (response.status === 403) throw new Error('Enter the presenter key.');
    if (response.status === 404) throw new Error('Start the local server with remote exercises enabled.');
    if (!response.ok) throw new Error('The runner could not complete the request.');
    const result = await response.json();
    if (result.error) throw new Error(result.error);
    if (result.url) {
      link.href = result.url;
      link.hidden = false;
    }
    active = result.status !== 'idle' && !result.complete;
    status.textContent = statuses[result.status] ?? result.status;
    cleanup.textContent = cleanupLabels[result.cleanup] ?? '';
    cleanup.hidden = !cleanup.textContent;
  } catch (error) {
    status.textContent = error.message;
  } finally {
    busy = false;
    start.disabled = active;
    cancel.disabled = !active;
    refresh.disabled = false;
  }
}

form.addEventListener('submit', event => {
  event.preventDefault();
  send('start');
});
cancel.onclick = () => send('cancel');
refresh.onclick = () => send('status');
