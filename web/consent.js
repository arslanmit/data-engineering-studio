const byId = id => document.getElementById(id);
let token;
let sample;
let busy = false;

function controls() {
  byId('grant').disabled = busy || Boolean(token);
  byId('retention').disabled = busy || Boolean(token);
  for (const id of ['send', 'revoke']) byId(id).disabled = busy || !token;
}

async function post(action, payload) {
  const response = await fetch('/api/consent/' + action, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  });
  if (response.status === 404) throw new Error('Start the local server with --visitor-db to enable intake.');
  if (!response.ok) throw new Error('The request failed. Check the local server and retry.');
  return response.json();
}

function bind(id, run) {
  byId(id).addEventListener('click', async () => {
    busy = true;
    controls();
    try {
      byId('status').textContent = await run();
    } catch (error) {
      byId('status').textContent = error.message;
    } finally {
      busy = false;
      controls();
    }
  });
}

bind('grant', async () => {
  const result = await post('grant', {retention: byId('retention').value});
  token = result.token;
  sample = {event_id: crypto.randomUUID(), mission: 'purchase', outcome: 'passed', occurred_at: result.starts};
  return 'Consent is on. You can send the sample event.';
});
bind('send', async () => {
  const result = await post('event', {token, event: sample});
  return {
    accepted: 'Accepted. One event was recorded.',
    duplicate: 'Duplicate. No second record was created.',
    consent_required: 'The grant is expired or no longer active. Withdraw it before starting a new grant.',
    outside_capture_window: 'The sample is outside the allowed capture window.',
    conflict: 'The sample conflicts with an existing event.',
  }[result.status];
});
bind('revoke', async () => {
  await post('revoke', {token});
  token = undefined;
  sample = undefined;
  return 'Consent was withdrawn and its records were deleted.';
});
