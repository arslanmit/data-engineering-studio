const byId = id => document.getElementById(id);
let token;
let sample;
let busy = false;
let pending = null;
let reconnectPending = false;

class RequestError extends Error {
  constructor(message, retryable) {
    super(message);
    this.retryable = retryable;
  }
}

function controls() {
  byId('grant').disabled = busy || Boolean(token);
  byId('retention').disabled = busy || Boolean(token);
  byId('send').disabled = busy || !token || pending === 'revoke';
  byId('revoke').disabled = busy || !token;
}

async function post(action, payload) {
  let response;
  try {
    response = await fetch('/api/consent/' + action, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      signal: AbortSignal.timeout(8000),
      body: JSON.stringify(payload),
    });
  } catch {
    throw new RequestError('The local server could not be reached.', true);
  }
  if (response.status === 404) {
    throw new RequestError('Start the local server with --visitor-db to enable intake.', false);
  }
  if (!response.ok) throw new RequestError('The request failed. Check the local server and retry.', response.status >= 500);
  try {
    return await response.json();
  } catch {
    throw new RequestError('No usable acknowledgement arrived.', true);
  }
}

async function flush() {
  const action = pending;
  if (action === 'event' && Date.now() >= (sample.occurred_at + 86400) * 1000) {
    pending = null;
    return 'The queued sample expired and was removed.';
  }
  try {
    const result = await post(action, action === 'event' ? {token, event: sample} : {token});
    pending = null;
    if (action === 'revoke') {
      token = undefined;
      sample = undefined;
      return 'Consent was withdrawn and its records were deleted.';
    }
    return {
      accepted: 'Accepted. One event was recorded.',
      duplicate: 'Duplicate. No second record was created.',
      consent_required: 'The grant is expired or no longer active. Withdraw it before starting a new grant.',
      outside_capture_window: 'The sample is outside the allowed capture window.',
      conflict: 'The sample conflicts with an existing event.',
    }[result.status];
  } catch (error) {
    if (action === 'revoke') {
      return 'Withdrawal is pending. Sending is paused until the server confirms deletion.';
    }
    if (!error.retryable) {
      pending = null;
      throw error;
    }
    return 'Sample queued. It will retry when the connection returns or when you press Send again.';
  }
}

async function perform(run) {
  if (busy) return;
  busy = true;
  controls();
  try {
    byId('status').textContent = await run();
  } catch (error) {
    byId('status').textContent = error.message;
  } finally {
    busy = false;
    controls();
    if (reconnectPending) {
      reconnectPending = false;
      if (pending) void perform(flush);
    }
  }
}

byId('grant').addEventListener('click', () => perform(async () => {
  const result = await post('grant', {retention: byId('retention').value});
  token = result.token;
  sample = {event_id: crypto.randomUUID(), mission: 'purchase', outcome: 'passed', occurred_at: result.starts};
  return 'Consent is on. You can send the sample event.';
}));
byId('send').addEventListener('click', () => perform(() => {
  pending = 'event';
  return flush();
}));
byId('revoke').addEventListener('click', () => perform(() => {
  pending = 'revoke';
  return flush();
}));
window.addEventListener('online', () => {
  if (!pending) return;
  if (busy) reconnectPending = true;
  else void perform(flush);
});
