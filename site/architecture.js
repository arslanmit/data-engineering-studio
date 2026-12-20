import {fields, presets, calculate} from './sizing.js';
import {lessons, challenges} from './design-lessons.js';

const el = id => document.getElementById(id);
const local = location.pathname.endsWith('/architecture');
const pages = local ? 'https://arslanmit.github.io/data-engineering-studio/' : './';
const fmt = n => n.toLocaleString('en-US', {maximumFractionDigits: 2});
const usd = n => '$' + fmt(n);
const node = (tag, text) => {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  return item;
};
function link(label, href) {
  const a = node('a', label);
  if (local && /^\.\/(resilience|operations|streaming|reliability)\.html$/.test(href)) href = href.slice(0,-5);
  a.href = local && href.startsWith('./learn.html') ? pages + href.slice(2) : href;
  return a;
}
function rows(id, entries) {
  el(id).replaceChildren(...entries.map(([name, value]) => {
    const line = node('div');
    line.append(node('dt', name), node('dd', value));
    return line;
  }));
}

for (const [key, preset] of Object.entries(presets)) el('preset').add(new Option(preset.name, key));
const groups = {
  hotDays:'Retention & compression', kafkaRetentionHours:'Kafka & replication',
  sparkEventsPerCore:'Spark sizing', computeHoursPerMonth:'Monthly rates & hours',
  targetRtoMinutes:'Recovery assumptions',
};
let container = el('inputs');
for (const [name, spec] of Object.entries(fields)) {
  if (groups[name]) {
    container = node('details');
    container.append(node('summary', groups[name]));
    el('inputs').append(container);
  }
  const label = node('label', spec.label + ' (' + spec.unit + ')');
  const input = node('input');
  Object.assign(input, {id:name, type:'number', min:spec.min, max:spec.max, step:spec.step, required:true});
  label.append(input);
  container.append(label);
}
const goals = {
  global:'Can the team trust daily retention across regions?',
  launch:'Can we publish a reliable launch funnel at low cost?',
  liveops:'Can we detect a store outage during a sale?',
};
let selected = 'Kafka';
function flow(pattern, cloud, sink, m) {
  const lake = cloud === 'AWS' ? 'Amazon S3' : 'Cloud Storage';
  const spark = el('compute').value === 'Databricks' ? 'Databricks' : cloud === 'AWS' ? 'Amazon EMR' : 'Dataproc';
  const notes = {
    Game:'Generate an event ID on the client. Attach event time, anonymous player ID and contract version. Retry with the original ID.',
    Kafka:fmt(m.kafkaPartitions) + ' partitions at the assumed peak. Hash by player for per-player order. Watch for hot keys and consumer lag.',
    Airflow:'Schedule closed UTC hours, validate manifests and backfill only incomplete intervals. Hourly delivery can delay a decision by a full cycle.',
    [lake]:'Keep immutable Bronze objects by event date and hour. Rebuild from retained source records when a contract changes.',
    [spark]:'Run Spark with ' + m.sparkExecutors + ' executors per modeled path. Keep checkpoints separate from business data. Test state size and skew.',
    Snowflake:'Load staged files into a staging table, deduplicate event IDs and merge into a fact table. Track warehouse credits separately.',
    DuckDB:'Read verified Parquet locally for reconciliation. Test memory and concurrency before using a single host for large dashboards.',
    KPI:'Compare distinct daily players, first-session completion and settled revenue. Stop publication when a required input is missing.',
  };
  const live = ['Game','Kafka',spark,sink,'KPI'];
  const hourly = [pattern === 'lambda' ? 'Kafka' : 'Game',lake,spark,sink,'KPI'];
  const paths = pattern === 'lambda' ? [live,hourly] : [pattern === 'batch' ? hourly : live];
  const scheduled = paths.includes(hourly);
  if (!paths.flat().includes(selected) && !(scheduled && selected === 'Airflow')) selected = paths[0][1];
  const board = el('flow');
  board.replaceChildren(node('h3','Gaming analytics · logical data flow'),
    node('p','Modeled design · Solid arrows show data movement. Select a component to inspect its role.'));
  function highlight(name) {
    selected = name;
    board.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.textContent === name));
    el('explain').textContent = name + ' · ' + notes[name];
  }
  function component(name) {
    const button = node('button',name);
    button.onclick = () => highlight(name);
    return button;
  }
  for (const path of paths) {
    const line = node('div');
    line.className = 'line';
    const lane = path === live ? 'Streaming · continuous' : 'Batch · closed UTC hours';
    const payloads = path === live ? ['Events','Records','Results','Metrics']
      : ['Events','Parquet','Results','Metrics'];
    line.setAttribute('role','group');
    line.setAttribute('aria-label', lane);
    path.forEach((name,index) => {
      if (index) line.append(node('i',payloads[index-1]));
      line.append(component(name));
    });
    board.append(node('small',lane),line);
  }
  if (scheduled) {
    const control = node('div');
    control.className = 'schedule';
    control.append(component('Airflow'),node('span','Orchestration only · schedules hourly Spark jobs on '+spark+' and checks input coverage.'));
    board.append(control);
  }
  if (pattern === 'lambda') board.append(node('p','Both paths use the same event IDs. Reconcile by ID before publishing combined KPIs.'));
  if (pattern === 'kappa') board.append(node('p','Replay · Archive Kafka events in '+lake+' and reprocess them through the same Spark logic.'));
  highlight(selected);
}
let saved, current;
el('pin').onclick = () => { saved = current; render(); };
el('clear').onclick = () => { saved = undefined; render(); };
function render() {
  const input = Object.fromEntries(Object.keys(fields).map(k => [k, el(k).valueAsNumber]));
  const pattern = el('pattern').value;
  const batch = pattern === 'batch';
  const paths = pattern === 'lambda' ? 2 : 1;
  let m;
  try { m = calculate(input); }
  catch (e) {
    el('pin').disabled = true;
    el('output').hidden = true;
    el('error').textContent = e.message;
    return;
  }
  el('pin').disabled = false;
  el('output').hidden = false;
  el('error').textContent = '';
  el('context').textContent = fmt(input.dau) + ' DAU · ' + el('cloud').value + (el('compute').value === 'Databricks' ? ' · Databricks' : '') + ' · ' + el('sink').value;
  el('goal').textContent = goals[el('preset').value];
  el('kpis').replaceChildren(...[
    ['Events / day',fmt(m.dailyEvents)],['Peak events/s',fmt(m.peakEventsPerSecond)],
    ['Kafka partitions',batch ? 'Off' : fmt(m.kafkaPartitions)],['Spark executors',fmt(m.sparkExecutors * paths)],
  ].map(([title,value]) => {
    const block = node('div',title);
    block.append(node('strong',value));
    return block;
  }));
  flow(pattern, el('cloud').value, el('sink').value, m);
  rows('capacity', [
    ['Provisioned events/s',fmt(m.provisionedEventsPerSecond)],
    ['Ingress / consumer partitions',batch ? 'Off' : m.kafkaIngressPartitions + ' / ' + m.kafkaConsumerPartitions],
    ['Required / allocated cores',m.sparkRequiredCores * paths + ' / ' + m.sparkCores * paths],
    ['Executor memory',fmt(m.sparkMemoryGiB * paths) + ' GiB'],
    ['Raw input / day',fmt(m.dailyRawGB) + ' GB'],
    ['Hot / archive GB',fmt(m.hotStorageGB) + ' / ' + fmt(m.archiveStorageGB)],
    ['Replicated broker disk',fmt(batch ? 0 : m.kafkaStorageGB) + ' GB'],
  ]);
  rows('recovery', [
    ['RTO target / restore',input.targetRtoMinutes + ' / ' + input.restoreMinutes + ' min'],
    ['Restore gap',m.rtoMet ? 'Within assumption' : '+' + fmt(m.rtoGapMinutes) + ' min'],
    ['RPO target / replication lag',input.targetRpoMinutes + ' / ' + input.replicationLagMinutes + ' min'],
    ['Data loss exposure',m.rpoMet ? 'Within assumption' : '+' + fmt(m.rpoGapMinutes) + ' min over target'],
  ]);
  const advice = {
    batch:'Hourly batches simplify replay. A live outage may go undetected until the next run.',
    lambda:'Two paths reduce serving delay but need a shared event key and a reconciliation rule.',
    kappa:'One processing path simplifies changes. Keep enough source history to rebuild state.',
  };
  el('decision').textContent = advice[pattern] + (m.rtoMet ? '' : ' Test a pre-warmed standby.') +
    (m.rpoMet ? '' : ' Reduce replication lag before promising this RPO.');
  const compute = m.monthlyComputeUsd * paths;
  const disk = batch ? 0 : m.monthlyKafkaUsd;
  const subtotal = compute + disk + m.monthlyStorageUsd;
  el('cost').textContent = usd(subtotal) + ' subtotal';
  current = {
    name: fmt(input.dau) + ' DAU · ' + pattern + ' · ' + el('cloud').value + (el('compute').value === 'Databricks' ? ' · Databricks' : '') + ' · ' + el('sink').value,
    'Events per day': fmt(m.dailyEvents),
    'Kafka partitions': batch ? 'Off' : fmt(m.kafkaPartitions),
    'Spark executors': fmt(m.sparkExecutors * paths),
    'Hot + archive GB': fmt(m.hotStorageGB + m.archiveStorageGB),
    'Monthly subtotal': usd(subtotal),
    'RTO / RPO gaps in minutes': fmt(m.rtoGapMinutes) + ' / ' + fmt(m.rpoGapMinutes),
  };
  el('difference').hidden = el('clear').hidden = !saved;
  el('pin').textContent = saved ? 'Replace saved design' : 'Save design for comparison';
  if (saved) {
    el('compare-title').textContent = saved.name + ' → ' + current.name;
    rows('deltas',Object.keys(current).filter(k => k !== 'name').map(k => [k,saved[k] + ' → ' + current[k]]));
  }
  rows('prices', [['Spark CPU',usd(compute)],['Lake storage',usd(m.monthlyStorageUsd)],['Kafka disk',usd(disk)]]);
  el('exclusions').textContent = 'Editable example rates only. Excludes Databricks DBUs, warehouse, network, memory, broker compute, orchestration, standby and tax. Cloud selection changes the design, not the rates.';
  el('math').replaceChildren(...[
    'Events/day = DAU × events/player. Peak events/s = events/day ÷ 86,400 × peak ratio. Multiply by headroom for sizing.',
    'Partitions = round up the larger of provisioned MB/s ÷ MB/s per partition and provisioned events/s ÷ consumer rate. Assumes even routing.',
    'Spark cores per path = round up provisioned rate ÷ events/s per core. Round up again to whole executors. Lambda budgets two equal paths. Hourly batch assumes each peak hour can drain within one hour.',
    'Hot GB = raw GB/day × stored fraction × hot days. Archive GB uses remaining retention days. Broker GB = raw GB/day × retention hours ÷ 24 × replication factor.',
    'Monthly subtotal = allocated cores × runtime × CPU rate + each storage tier × its rate. Assumes steady-state retention. Replication lag is a proxy for potential data loss.',
  ].map(t => node('p', t)));
}
function reset() {
  const key = el('preset').value;
  const preset = presets[key];
  el('brief').textContent = preset.description;
  for (const [k,v] of Object.entries(preset.inputs)) el(k).value = v;
  el('pattern').value = key === 'launch' ? 'batch' : key === 'liveops' ? 'lambda' : 'kappa';
  el('sink').value = key === 'launch' ? 'DuckDB' : 'Snowflake';
  el('compute').value = 'native';
  el('cloud').value = 'AWS';
  render();
}
el('inputs').onsubmit = e => e.preventDefault();
el('inputs').oninput = render;
el('preset').onchange = el('reset').onclick = reset;
for (const id of ['cloud','compute','sink','pattern']) el(id).onchange = render;
reset();

for (const [title, path] of Object.entries({
  'Scala':'learn.html?lesson=scala','Kafka & Spark':'streaming.html','Terraform':'learn.html?lesson=terraform',
  'Airflow':'learn.html?lesson=airflow','Snowflake / DuckDB model':'learn.html?lesson=warehouse',
  'CI/CD':'learn.html?lesson=ci','Recovery':'resilience.html','Operations':'operations.html',
})) el('links').append(link(title,'./' + path));
fetch('./resilience.json').then(response => {
  if (!response.ok) throw Error();
  return response.json();
}).then(data => {
  if (data.source !== 'measured') throw Error();
  const {crash} = data.spark;
  el('evidence').textContent = 'Spark file stream · ' + data.spark.captured_at.slice(0,10) +
    ' UTC. After SIGKILL, ' + crash.after_restart_committed + ' IDs verified in ' +
    fmt(crash.recovery_ms/1000) + ' s including JVM startup and shutdown. This small fixture cannot validate the proposed RTO or throughput.';
}).catch(() => {el('evidence').textContent = 'Recorded evidence unavailable. Capacity estimates remain hypothetical.';});

for (const lesson of lessons) {
  const card = node('details');
  const pre = node('pre');
  pre.append(node('code',lesson.code));
  card.append(node('summary',lesson.title),node('h3',lesson.summary),node('p',lesson.body),node('small',lesson.language),pre);
  for (const {label,href} of lesson.links) card.append(link(label,href),node('br'));
  el('lessons').append(card);
}
const presenter = el('present');
function present(on) {
  document.body.classList.toggle('present',on);
  presenter.setAttribute('aria-pressed',on);
  presenter.textContent = on ? 'Exit presenter view' : 'Presenter view';
}
presenter.onclick = () => present(!document.body.classList.contains('present'));
document.addEventListener('keydown', e => { if (e.key === 'Escape') present(false); });
for (const tab of document.querySelectorAll('[data-view]')) {
  tab.onclick = () => {
    for (const other of document.querySelectorAll('[data-view]')) {
      other.setAttribute('aria-pressed',other === tab);
      el(other.dataset.view).hidden = other !== tab;
    }
    if (tab.dataset.view !== 'design') stopQuiz();
  };
}
let timer, score, index;
function stopQuiz() {
  clearInterval(timer);
  el('question').replaceChildren();
  el('feedback').textContent = '';
  el('start').hidden = false;
}
function ask() {
  const current = challenges[index];
  const deadline = Date.now() + 90000;
  const clock = node('small');
  const box = el('question');
  el('feedback').textContent = '';
  box.replaceChildren(clock, node('h3',current.question));
  let closed = false;
  function finish(answer) {
    if (closed) return;
    closed = true;
    clearInterval(timer);
    if (Date.now() >= deadline) answer = -1;
    const ok = answer === current.answer;
    if (ok) score++;
    box.querySelectorAll('button').forEach(b => { b.disabled = true; });
    el('feedback').textContent = (ok ? 'Correct. ' : answer < 0 ? 'Time expired. ' : 'Review this choice. ') +
      current.options[current.answer] + ' — ' + current.explanation;
    const next = node('button', index + 1 === challenges.length ? 'Show score' : 'Next question');
    next.id = 'next';
    next.onclick = () => {
      if (++index < challenges.length) ask();
      else {
        stopQuiz();
        el('feedback').textContent = 'Score: ' + score + ' / ' + challenges.length + '. Revisit the engineering notes and try again.';
      }
    };
    box.append(next);
  }
  current.options.forEach((option,i) => {
    const choice = node('button',option);
    choice.onclick = () => finish(i);
    box.append(choice);
  });
  function tick() {
    const left = Math.max(0,Math.ceil((deadline-Date.now())/1000));
    clock.textContent = 'Question ' + (index+1) + ' / ' + challenges.length + ' · ' + left + ' s';
    if (!left) finish(-1);
  }
  timer = setInterval(tick,250);
  tick();
}
el('start').onclick = () => {
  stopQuiz();
  index = score = 0;
  el('start').hidden = true;
  ask();
};
