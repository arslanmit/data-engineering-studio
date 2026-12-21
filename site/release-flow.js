const runbook = {
  begin: {
    title: 'Trigger',
    detail: 'Select pull request to inspect a change. Select main to rehearse promotion from dev to staging.',
  },
  tests: {
    title: 'Scala tests',
    detail: 'Test reward-event validation and aggregation before accepting a build. A failed automated gate blocks artifact packaging.',
  },
  artifact: {
    title: 'Artifact',
    detail: 'Package the report with its source revision and keep the same artifact for every environment in this run.',
  },
  plan: {
    title: 'Dev plan',
    detail: 'Terraform reviews the dev change with separate state. After a merge, retain the dev artifact and prepare a staging plan against staging state.',
  },
  approval: {
    title: 'Approval',
    detail: 'The staging reviewer compares the exact candidate, plan and environment. An approval is recorded for this simulated run only.',
  },
  deploy: {
    title: 'Staging deploy',
    detail: 'Promote the checked artifact and apply the approved staging plan. Wait for smoke checks before marking the release healthy.',
  },
  smoke: {
    title: 'Smoke check',
    detail: 'Compare staged player and points totals with the candidate. A failed smoke check can leave the candidate active even though the run failed.',
  },
  rollback: {
    title: 'Recovery',
    detail: 'Re-plan from the current state against the last known good artifact. The simulated rollback also verifies the restored output before reporting recovery.',
  },
};

const explanations = {
  beginner: 'A pull request rehearses checks and a dev plan. A main run adds an approval and staging deployment. Follow the cards to see where each decision is made.',
  intermediate: 'Keep the artifact tied to its revision and use separate Terraform state for dev and staging. Promote the checked artifact and bind approval to the reviewed staging plan.',
  advanced: 'Use a plan that matches the target state and artifact. On a smoke failure, keep the failed candidate’s evidence, review current state, then plan and verify recovery. A rollback of release content may still need a forward migration for data changes.',
};

const stages = Object.entries(runbook);

function element(tag, content, className) {
  const node = document.createElement(tag);
  node.textContent = content;
  if (className) node.className = className;
  return node;
}

function mountReleaseFlow(root) {
  root.innerHTML = `
    <header class="release-flow-head">
      <div><h2>Release pipeline designer</h2>
      <p>Promote a Scala gaming rewards report from dev to staging.</p></div>
      <span class="release-flow-badge">Pipeline simulation</span>
    </header>
    <fieldset id="release-config" class="release-flow-config">
      <legend>Configure a run</legend>
      <label for="release-trigger">Trigger
        <select id="release-trigger">
          <option value="main">Push to main</option><option value="pr">Pull request</option>
        </select>
      </label>
      <label for="release-gate">Automated tests
        <select id="release-gate">
          <option value="pass">Pass</option><option value="fail">Fail</option>
        </select>
      </label>
      <label for="release-outcome">Staging smoke check
        <select id="release-outcome">
          <option value="pass">Pass</option><option value="fail">Fail after deploy</option>
        </select>
      </label>
    </fieldset>
    <div class="release-flow-controls">
      <button type="button" id="release-step">Next step</button>
      <button type="button" id="release-play" aria-pressed="false">Run</button>
      <button type="button" id="release-reset">Reset</button>
    </div>
    <ol id="release-graph" aria-label="Release pipeline stages"></ol>
    <div class="release-flow-console">
      <p id="release-status" role="status"></p>
      <div class="release-flow-controls" id="release-decisions">
        <button type="button" id="release-approve">Approve staging</button>
        <button type="button" id="release-reject">Reject</button>
        <button type="button" id="release-rollback">Re-plan and roll back</button>
      </div>
      <dl class="release-flow-facts">
        <div><dt>Retained artifact</dt><dd id="release-artifact"></dd></div>
        <div><dt>Active staging release</dt><dd id="release-active"></dd></div>
      </dl>
    </div>
    <div class="release-flow-detail">
      <h3 id="release-stage-title"></h3>
      <p id="release-stage-detail"></p>
    </div>
    <div class="release-flow-learn">
      <label for="release-level">Lesson depth
        <select id="release-level">
          <option value="beginner">Beginner</option><option value="intermediate">Intermediate</option>
          <option value="advanced">Advanced</option>
        </select>
      </label>
      <p id="release-lesson"></p>
      <p><a href="https://github.com/arslanmit/data-engineering-studio/blob/main/.github/workflows/ci.yml">Inspect this repository’s GitHub Actions workflow ↗</a></p>
      <details><summary>Debugging challenge · 60 seconds</summary>
        <p>The staging apply completed. The smoke check found different totals and the release job failed. What do you do first?</p>
        <div class="release-flow-controls">
          <button type="button" id="release-challenge-start">Start timer</button>
          <output id="release-challenge-clock" aria-label="Time remaining"></output>
        </div>
        <div class="release-flow-controls" id="release-answers">
          <button type="button" data-answer="retry" disabled>Rerun apply immediately</button>
          <button type="button" data-answer="inspect" disabled>Inspect active release and state</button>
          <button type="button" data-answer="plan" disabled>Reuse the old staging plan</button>
        </div>
        <p id="release-challenge-result" role="status"></p>
        <details><summary>Solution</summary><p>Inspect the active release and current state. The failed job can leave the candidate deployed. Build a fresh plan for the retained release and verify the restored totals.</p></details>
      </details>
    </div>`;

  const get = id => root.querySelector('#release-' + id);
  const graph = get('graph');
  const cards = new Map();
  const labels = new Map();
  const statusLabels = {
    waiting: 'Queued', running: 'Needs decision', done: 'Passed', ready: 'Ready',
    failed: 'Failed', skipped: 'Skipped', blocked: 'Rejected',
  };
  let current = 'begin';
  let stageStatus = {};
  let candidate = 'Waiting for artifact';
  let staging = 'Previous release · verified';
  let mode = 'idle';
  let timer;
  let challengeTimer;
  let message;

  function inspect(stage) {
    for (const [id, card] of cards) card.setAttribute('aria-pressed', String(id === stage));
    get('stage-title').textContent = runbook[stage].title;
    get('stage-detail').textContent = runbook[stage].detail;
  }

  for (const [id, lesson] of stages) {
    const item = element('li', '');
    const button = element('button', '', 'release-flow-card');
    button.type = 'button';
    button.dataset.stage = id;
    const status = element('span', '', 'release-flow-state');
    button.append(element('strong', lesson.title), status);
    button.addEventListener('click', () => inspect(id));
    item.append(button);
    graph.append(item);
    cards.set(id, button);
    labels.set(id, status);
  }

  function draw() {
    for (const [id, card] of cards) {
      const state = stageStatus[id] ?? 'waiting';
      card.dataset.state = state;
      if (id === current) card.setAttribute('aria-current', 'step');
      else card.removeAttribute('aria-current');
      labels.get(id).textContent = statusLabels[state];
    }
    get('status').textContent = message;
    get('artifact').textContent = candidate;
    get('active').textContent = staging;
    get('approve').hidden = get('reject').hidden = mode !== 'approval';
    get('rollback').hidden = mode !== 'failed-smoke';
    get('decisions').hidden = !['approval', 'failed-smoke'].includes(mode);
    get('step').disabled = timer !== undefined || !['idle', 'run'].includes(mode);
    get('play').disabled = !['idle', 'run'].includes(mode);
    get('play').textContent = timer === undefined ? 'Run' : 'Pause';
    get('play').setAttribute('aria-pressed', String(timer !== undefined));
    get('config').disabled = current !== 'begin';
  }

  function pause() {
    clearInterval(timer);
    timer = undefined;
  }

  function select(stage, state, text) {
    current = stage;
    stageStatus[stage] = state;
    message = text;
    inspect(stage);
  }

  function stop(nextMode) {
    mode = nextMode;
    pause();
  }

  function skip(...ids) {
    for (const id of ids) stageStatus[id] = 'skipped';
  }

  function advance() {
    mode = 'run';
    switch (current) {
      case 'begin':
        stageStatus.begin = 'done';
        if (get('gate').value === 'fail') {
          select('tests', 'failed', 'Scala tests failed. Artifact packaging and Terraform promotion are blocked.');
          skip('artifact', 'plan', 'approval', 'deploy', 'smoke', 'rollback');
          stop('finished');
        } else {
          select('tests', 'done', 'Scala tests passed. The reward totals are ready to package.');
        }
        break;
      case 'tests':
        candidate = 'rewards.json · candidate · 2 players / 25 points';
        select('artifact', 'done', 'Packaged rewards.json and linked it to the candidate revision.');
        break;
      case 'artifact':
        select('plan', 'done', 'Dev plan reviewed against dev state. Staging is unchanged.');
        if (get('trigger').value === 'pr') {
          message = 'Pull request checks passed. Staging remains on the previous release.';
          skip('approval', 'deploy', 'smoke', 'rollback');
          stop('finished');
        }
        break;
      case 'plan':
        select('approval', 'running', 'The staging plan is ready. Approve or reject this candidate.');
        stop('approval');
        break;
      case 'approval':
        staging = 'Candidate · awaiting smoke check';
        select('deploy', 'done', 'The approved candidate is active in staging. Run the smoke check.');
        break;
      case 'deploy':
        if (get('outcome').value === 'fail') {
          staging = 'Candidate · smoke check failed';
          select('smoke', 'failed', 'Staging totals changed unexpectedly. Review state and recover the retained release.');
          stop('failed-smoke');
        } else {
          staging = 'Candidate · verified';
          select('smoke', 'done', 'Smoke check passed. Staging totals match rewards.json.');
          skip('rollback');
          stop('finished');
        }
        break;
    }
    draw();
  }

  function reset() {
    pause();
    current = 'begin';
    stageStatus = {begin: 'ready'};
    if (get('trigger').value === 'pr') skip('approval', 'deploy', 'smoke', 'rollback');
    get('outcome').disabled = get('trigger').value === 'pr';
    mode = 'idle';
    candidate = 'Waiting for artifact';
    staging = 'Previous release · verified';
    message = 'Ready to simulate. Choose Next step or Run.';
    inspect('begin');
    draw();
  }

  get('trigger').addEventListener('change', reset);
  get('step').addEventListener('click', advance);
  get('play').addEventListener('click', () => {
    if (timer === undefined) {
      timer = setInterval(advance, 1250);
      advance();
    } else {
      pause();
      draw();
    }
  });
  get('reset').addEventListener('click', reset);
  get('approve').addEventListener('click', () => {
    select('approval', 'done', 'Staging approved. Continue to deploy the candidate.');
    mode = 'run';
    draw();
  });
  get('reject').addEventListener('click', () => {
    select('approval', 'blocked', 'Staging rejected. The previous release stays active.');
    skip('deploy', 'smoke', 'rollback');
    stop('finished');
    draw();
  });
  get('rollback').addEventListener('click', () => {
    staging = 'Previous release · recovered and verified';
    select('rollback', 'done', 'Recovery verified. The previous release is active and the failed candidate remains available for diagnosis.');
    stop('finished');
    draw();
  });

  function setLesson() {
    get('lesson').textContent = explanations[get('level').value];
  }
  get('level').addEventListener('change', setLesson);
  setLesson();

  const answers = [...get('answers').querySelectorAll('button')];
  function finishChallenge(message) {
    clearInterval(challengeTimer);
    answers.forEach(answer => { answer.disabled = true; });
    get('challenge-result').textContent = message;
  }
  get('challenge-start').addEventListener('click', () => {
    clearInterval(challengeTimer);
    const deadline = Date.now() + 60_000;
    get('challenge-clock').textContent = '60 s';
    get('challenge-result').textContent = '';
    answers.forEach(answer => { answer.disabled = false; });
    challengeTimer = setInterval(() => {
      const remaining = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      get('challenge-clock').textContent = remaining + ' s';
      if (remaining === 0) finishChallenge('Time expired. Review the solution and try again.');
    }, 200);
  });
  for (const answer of answers) {
    answer.addEventListener('click', () => {
      const passed = answer.dataset.answer === 'inspect';
      finishChallenge(passed
        ? 'Correct. Verify what changed, then prepare a recovery plan against the current state.'
        : 'Review the solution. The current state may differ from the one used to create the original plan.');
    });
  }
  reset();
}

const root = document.getElementById('release-flow');
if (root) mountReleaseFlow(root);
