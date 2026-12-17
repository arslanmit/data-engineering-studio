const form = document.querySelector('#script-form');
const source = document.querySelector('#source');
const status = document.querySelector('#script-status');
const output = document.querySelector('#script-output');
const button = form.querySelector('button');

form.addEventListener('input', () => {
  output.hidden = true;
  status.textContent = 'Script edited. Run it to see the result.';
});
form.addEventListener('submit', async event => {
  event.preventDefault();
  button.disabled = true;
  source.readOnly = true;
  output.hidden = true;
  status.textContent = 'Running in a fresh container…';
  try {
    const response = await fetch('/api/python-script-lab', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({source: source.value}),
    });
    if (response.status === 404) throw new Error('Start the local server with --python-scripts.');
    if (!response.ok) throw new Error('The script request could not run.');
    const result = await response.json();
    const messages = {
      exited: 'Process exited with code ' + result.exit_code + '.',
      timeout: 'Stopped after five seconds.',
      output_limit: 'Stopped at the 16 KiB output limit.',
    };
    status.textContent = result.error ?? messages[result.status];
    output.textContent = result.output ?? '';
    output.hidden = !output.textContent;
  } catch (error) {
    status.textContent = error.message;
  } finally {
    source.readOnly = false;
    button.disabled = false;
  }
});
