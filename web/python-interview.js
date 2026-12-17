const form = document.querySelector('#assessment');
const status = document.querySelector('#grade-status');
const key = document.querySelector('#presenter-key');
const source = document.querySelector('#candidate-code');
const button = form.querySelector('button');

form.addEventListener('input', () => { status.textContent = 'Ready to grade.'; });
form.addEventListener('submit', async event => {
  event.preventDefault();
  button.disabled = true;
  source.readOnly = true;
  key.readOnly = true;
  status.textContent = 'Checking the function…';
  try {
    const response = await fetch('/api/python-interview', {
      method: 'POST',
      headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + key.value.trim()},
      body: JSON.stringify({source: source.value}),
    });
    if (response.status === 404) throw new Error('Start the local server with private Python tests and an interview key.');
    if (response.status === 403) throw new Error('Enter the presenter key.');
    if (!response.ok) throw new Error('The function could not be graded.');
    const result = await response.json();
    status.textContent = result.passed ? 'Passed the assessment.' : 'Did not pass the assessment.';
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
    source.readOnly = false;
    key.readOnly = false;
  }
});
