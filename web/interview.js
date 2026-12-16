const byId = id => document.getElementById(id);
const message = byId('interview-status');

async function request(action, key, data = {}) {
  const response = await fetch('/api/interview/' + action, {
    method: 'POST',
    headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + key},
    body: JSON.stringify(data),
  });
  if (response.status === 403) throw new Error('This key does not grant that action.');
  if (!response.ok) throw new Error('The local interview service could not complete the request.');
  return response.json();
}

const states = {
  no_invite: 'Create an invite first.',
  waiting: 'Waiting for a proposal.',
  pending: 'Proposal pending.',
  approved: 'Proposal approved.',
  rejected: 'Proposal rejected.',
  expired: 'Invite expired.',
};

function bind(action, operation) {
  byId(action).addEventListener('click', async event => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await operation();
    } catch (error) {
      message.textContent = error.message;
    } finally {
      button.disabled = ['approve', 'reject'].includes(action) && current !== 'pending';
    }
  });
}

let current;
if (byId('guest-controls')) {
  const invite = new URLSearchParams(location.hash.slice(1)).get('invite') ?? '';
  if (!invite) {
    message.textContent = 'Open a valid guest invite.';
    byId('propose').disabled = true;
    byId('status').disabled = true;
  } else {
    bind('propose', async () => {
      const result = await request('propose', invite, {scenario: byId('scenario').value});
      message.textContent = states[result.status];
    });
    bind('status', async () => {
      const result = await request('status', invite);
      message.textContent = states[result.status];
    });
  }
} else {
  byId('interview-controls').hidden = false;
  const key = () => byId('presenter-key').value.trim();
  function render(result) {
    current = result.status;
    message.textContent = states[current] + (result.scenario ? ' ' + result.scenario : '');
    byId('approve').disabled = current !== 'pending';
    byId('reject').disabled = current !== 'pending';
    const open = byId('approved-link');
    open.hidden = !result.open;
    if (result.open) open.href = result.open;
    else open.removeAttribute('href');
  }
  bind('invite', async () => {
    const result = await request('invite', key());
    const link = byId('invite-link');
    link.href = new URL('/guest#invite=' + encodeURIComponent(result.invite), result.guest_origin);
    link.hidden = false;
    render({status: 'waiting'});
  });
  for (const action of ['review', 'approve', 'reject']) {
    bind(action, async () => render(await request(action, key())));
  }
}
