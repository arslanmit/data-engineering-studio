const scenarios = {
  smj: {
    title: 'Sort-merge join',
    join: 'SortMergeJoin',
    exchange: 'Hash shuffle on player_id',
    right: 'Hash shuffle on player_id',
    partitions: [68, 8, 8, 8, 8],
    lesson: 'Spark repartitions both inputs by join key, then sorts matching partitions. A hot key concentrates rows in one partition and can leave one task running after the other tasks finish.',
    check: 'Inspect Exchange and SortMergeJoin in the physical plan. Compare the largest task with the median.',
  },
  salt: {
    title: 'Salt the hot key',
    join: 'SortMergeJoin on (player_id, salt)',
    exchange: 'Hash shuffle on player_id + salt',
    right: 'Replicate the hot dimension row for each salt',
    partitions: [25, 25, 25, 25],
    lesson: 'Assign hot-key fact rows a deterministic salt and copy the matching dimension row to every salt. Each fact row still matches once for a unique dimension key. The fact data is redistributed before the join.',
    check: 'Compare row counts and matched IDs with the baseline. Check the cost of replicating the dimension rows.',
  },
  aqe: {
    title: 'Adaptive Query Execution',
    join: 'SortMergeJoin with split reads',
    exchange: 'Run the original shuffle, then inspect partition sizes',
    right: 'Reuse matching dimension data for the split reads',
    partitions: [23, 23, 22, 8, 8, 8, 8],
    lesson: 'AQE uses runtime shuffle statistics. When an eligible sort-merge join partition exceeds both skew thresholds, Spark can split its read and replicate corresponding data from the other side.',
    check: 'Inspect the final adaptive plan and compare heavy task durations. The initial plan can differ from the final plan.',
    split: true,
  },
  broadcast: {
    title: 'Broadcast hash join',
    join: 'BroadcastHashJoin',
    exchange: 'Keep fact scan partitions',
    right: 'Broadcast the small build side to executors',
    partitions: [25, 25, 25, 25],
    lesson: 'Spark builds a hash table from the small dimension and shares it with executors. Fact partitions can probe it locally. This removes the fact-side join shuffle in this example.',
    check: 'Inspect BroadcastExchange and BroadcastHashJoin. Check whether the build side fits in executor memory and compare shuffle bytes.',
  },
  cache: {
    title: 'Cache a reused result',
    join: 'InMemoryTableScan on the next action',
    exchange: 'Materialize the joined result on the first action',
    right: 'Read the small dimension while filling the cache',
    partitions: [25, 25, 25, 25],
    lesson: 'The first action fills the cache. The diagram shows the later action reusing the materialized partitions. Persisting an intermediate result trades memory for avoided recomputation.',
    check: 'Compare first-action and repeated-action costs separately. Unpersist cached data when the workload no longer needs it.',
  },
};

const mount = document.getElementById('dag');
if (mount) {
  mount.classList.add('spark-dag');
  mount.innerHTML = `
    <header class="spark-dag-head">
      <div><h2>Spark execution DAG</h2><p>Follow a join from two inputs to scheduled tasks.</p></div>
      <span class="spark-simulation">Simulation · 100 fact rows</span>
    </header>
    <div class="spark-controls">
      <label for="spark-strategy">Execution strategy
        <select id="spark-strategy"></select>
      </label>
      <div class="spark-buttons">
        <button type="button" id="spark-step">Next step</button>
        <button type="button" id="spark-play" aria-pressed="false">Play</button>
        <button type="button" id="spark-reset">Reset</button>
      </div>
    </div>
    <ol id="spark-phases" aria-label="Execution phases"></ol>
    <div id="spark-graph" aria-label="Execution plan"></div>
    <div id="spark-stage" role="status" aria-live="polite"></div>
    <p id="spark-explanation"></p>
    <p id="spark-check"></p>
    <p><a href="https://spark.apache.org/docs/latest/sql-performance-tuning.html">Spark SQL performance tuning guide</a></p>`;

  const byId = id => mount.querySelector('#' + id);
  const strategy = byId('spark-strategy');
  const stepButton = byId('spark-step');
  const playButton = byId('spark-play');
  const phaseNav = byId('spark-phases');
  const phases = ['Scan', 'Exchange', 'Join', 'Result'];
  const phaseDescriptions = [
    'The scan reads the fact and dimension inputs. Each scan partition can be processed by its own task.',
    'The exchange determines where rows move. A shuffle creates a stage boundary. A local read can retain the current partitioning.',
    'A task processes one partition or adaptive partition split. This model shows two executors, each with two task slots.',
    'The logical join result is the same for equivalent plans. Compare the work required to arrive here.',
  ];
  let phase = 0;
  let timer;

  for (const [id, scenario] of Object.entries(scenarios)) {
    strategy.add(new Option(scenario.title, id));
  }
  phases.forEach((name, index) => {
    const item = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = name;
    button.addEventListener('click', () => {
      stop();
      phase = index;
      render();
    });
    item.append(button);
    phaseNav.append(item);
  });

  function stop() {
    clearInterval(timer);
    timer = undefined;
    playButton.textContent = 'Play';
    playButton.setAttribute('aria-pressed', 'false');
  }

  function step() {
    if (phase < phases.length - 1) phase++;
    if (phase === phases.length - 1) stop();
    render();
  }

  function card(label, text, modifier = '') {
    return `<div class="spark-card ${modifier}"><span>${label}</span><strong>${text}</strong></div>`;
  }

  function partitionCards(values) {
    return values.map((rows, index) => {
      const hot = rows > 45;
      const bar = Math.round(rows / Math.max(...values) * 100);
      const label = `P${index + 1} · ${rows} rows${hot ? ' · hot' : ''}`;
      return `<li class="${hot ? 'spark-hot' : ''}" style="--fill:${bar}%"><span>${label}</span></li>`;
    }).join('');
  }

  function executorCards(values) {
    const workers = [[], []];
    values.forEach((rows, index) => {
      const executor = Math.floor((index % 4) / 2);
      const wave = Math.floor(index / 4) + 1;
      workers[executor].push(`<li class="${rows > 45 ? 'spark-hot' : ''}">T${index + 1} → P${index + 1}<small>${rows} rows · wave ${wave}</small></li>`);
    });
    return workers.map((tasks, index) =>
      `<div class="spark-worker"><strong>Executor ${index + 1}</strong><span>2 task slots</span><ul>${tasks.join('')}</ul></div>`
    ).join('');
  }

  function render() {
    const scenario = scenarios[strategy.value];
    const cachedRead = strategy.value === 'cache';
    const showExecutors = phase === 2;
    const current = phases[phase];
    const partLabel = scenario.split ? 'Join-stage partition reads' : 'Join-stage fact partitions';
    const top = cachedRead
      ? card('First action', 'Materialize the join') + card('Storage', 'Persist result partitions')
      : card('Fact input', 'Game events') + card('Build input', 'Player dimension');
    const states = [
      top,
      card(cachedRead ? 'First action' : 'Fact path', scenario.exchange) +
        card(cachedRead ? 'First action' : 'Dimension path', scenario.right),
      card(cachedRead ? 'Repeated action' : 'Join stage', scenario.join),
      card('Result', 'Joined game events'),
    ];
    byId('spark-graph').innerHTML = states.map((cards, index) =>
      `<div class="spark-row spark-row-${index} ${phase === index ? 'spark-current' : ''}">${cards}</div>`
    ).join('');
    const status = byId('spark-stage');
    const graph = `<h3>${current} phase</h3><p>${phaseDescriptions[phase]}</p>`;
    const details = showExecutors
      ? `<div class="spark-stage-details"><div><h4>${partLabel}</h4><ul class="spark-partitions">${partitionCards(scenario.partitions)}</ul></div><div><h4>Example task placement</h4><div class="spark-workers">${executorCards(scenario.partitions)}</div></div></div>`
      : '';
    status.innerHTML = graph + details;
    byId('spark-explanation').textContent = scenario.lesson;
    byId('spark-check').textContent = scenario.check;
    [...phaseNav.querySelectorAll('button')].forEach((button, index) => {
      button.setAttribute('aria-current', phase === index ? 'step' : 'false');
    });
    stepButton.disabled = phase === phases.length - 1;
  }

  strategy.addEventListener('change', () => {
    stop();
    phase = 1;
    render();
  });
  stepButton.addEventListener('click', () => {
    stop();
    step();
  });
  playButton.addEventListener('click', () => {
    if (timer) {
      stop();
      return;
    }
    if (phase === phases.length - 1) phase = 0;
    playButton.textContent = 'Pause';
    playButton.setAttribute('aria-pressed', 'true');
    render();
    timer = setInterval(step, 1900);
  });
  byId('spark-reset').addEventListener('click', () => {
    stop();
    phase = 0;
    render();
  });
  render();
}
