import {delivery} from './delivery-nodes.js';
import {streaming} from './stream-nodes.js';

const topics = [delivery[0], ...streaming, delivery[1]];
const repo = 'https://github.com/arslanmit/data-engineering-studio/blob/main/';
const el = id => document.getElementById(id);
function make(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

const cases = {
  terraform: ['Will this input pass validation?', 'infra/modules/traffic/main.tf', [
    ['3 workers', [['Workers',3],['Routing','balanced'],['Input','Valid']], 'Three is within the allowed range of one to four. A valid input still needs a reviewed plan.'],
    ['5 workers', [['Workers',5],['Routing','balanced'],['Input','Rejected']], 'Five exceeds the module limit. Correct the worker count before applying the plan.']
  ]],
  scala: ['Separate replay model · what if an acknowledgement is lost?', 'scala/README.md', [
    ['Interrupted', [['Model partition',0],['Committed offset',-1]], 'The first write reached the sink. An acknowledgement failure prevents the offset commit.'],
    ['Retry', [['Committed offset',2],['Sales',2],['Revenue','$9.98']], 'Replaying purchase A against the in-memory business key keeps revenue stable. This models a partition without a broker.']
  ]],
  ci: ['Can this revision reach Pages?', '.github/workflows/ci.yml', [
    ['All checks pass', [['Branch','main'],['Test jobs','7 passed'],['Release','Eligible']], 'A push to main can proceed to build. Confirm the deployed revision separately.'],
    ['Scala fails', [['Branch','main'],['Scala','Failed'],['Release','Blocked']], 'The release requires all eight jobs. Fix the contract failure and rerun the checks before deploying.'],
    ['Pull request', [['Trigger','PR'],['Test jobs','7 passed'],['Release','Skipped']], 'The release condition excludes pull requests, even when verification succeeds.']
  ]]
};

function recorded(data) {
  if (data.source !== 'measured' || data.spark.source !== 'measured') throw Error('Missing measurements');
  const group = data.kafka.rebalance;
  const crash = data.spark.crash;
  const proof = 'docs/evidence/resilience.json';
  cases.kafka = ['How did partition ownership change?',proof,
    ['Before join','Member joins','Member leaves'].map((phase,i) => [
      phase, [['Consumers',group.member_counts[i]],...group.partition_counts[i].map((count,j)=>['Member '+(j+1)+' partitions',count])],
      'Ownership counts in this phase. Member labels are local to this view. Across all phases, '+group.events+' events, '+group.missing+' missing, '+group.duplicates+' duplicate.'])];
  cases.spark = ['Separate file-stream test · can a new driver resume the query?',proof,[
    ['Commit', [['Committed',crash.first_committed]], 'The isolated file stream persists its first batch before termination.'],
    ['Stop driver', [['Signal',crash.signal],['Exit code',crash.exit_code]], 'The driver stops. Retain the checkpoint and the existing Parquet output.'],
    ['Restart', [['Committed',crash.after_restart_committed],['Missing IDs',crash.missing_ids],['Duplicate IDs',crash.duplicate_ids]], 'Recorded recovery took '+(crash.recovery_ms/1000).toFixed(2)+' s in this run. The result applies to the synthetic file stream.']
  ]];
  for (const id of ['kafka','spark']) cases[id].push('Recorded test · '+data.captured_at.slice(0,10)+' UTC');
}

function scenario(id) {
  el('choices').replaceChildren();
  el('state').replaceChildren();
  el('caption').textContent = '';
  el('related').hidden = !cases[id];
  el('origin').textContent = '';
  if (!cases[id]) {
    el('question').textContent = 'Recorded test unavailable. Reload to retry.';
    return;
  }
  const [question, path, options, origin] = cases[id];
  el('question').textContent = question;
  el('origin').textContent = origin || 'Illustrative scenario · no execution';
  el('related').href = repo+path;
  el('related').textContent = origin ? 'Open recorded JSON ↗' : 'Check scenario assumptions ↗';
  for (const [label, values, caption] of options) {
    const button = make('button',label);
    button.onclick = () => {
      for (const other of el('choices').children) other.setAttribute('aria-pressed', String(other===button));
      el('state').replaceChildren(...values.map(([key,value])=>{
        const cell = make('div',key);
        cell.append(make('strong',value));
        return cell;
      }));
      if (id === 'ci') {
        const checks = make('ul','');
        checks.className = 'checks';
        checks.setAttribute('aria-label','Parallel jobs in this scenario');
        for (const job of ['Python & Chromium','Airflow','Scala','Terraform','Spark / Delta','dbt warehouse','Release gate']) {
          const failed = job === 'Scala' && label === 'Scala fails';
          const check = make('li',job);
          check.append(make('strong',failed ? 'Failed' : 'Passed'));
          checks.append(check);
        }
        el('state').prepend(checks);
      }
      if (id === 'kafka') {
        for (const [index,[,count]] of values.slice(1).entries()) {
          const strip = make('span','');
          strip.className = 'partitions';
          strip.setAttribute('aria-hidden','true');
          for (let n=0;n<count;n++) strip.append(make('i',''));
          el('state').children[index+1].append(strip);
        }
      }
      el('caption').textContent = caption;
    };
    el('choices').append(button);
  }
  el('choices').firstChild.click();
}

function show() {
  const topic = topics.find(t=>location.hash === '#'+t.id) || topics[0];
  for (const a of el('topics').children) a.setAttribute('aria-current',a.hash==='#'+topic.id?'page':'false');
  el('kind').textContent = 'Technical diagrams / '+topic.steps.length+' steps';
  el('simulate').href = './simulator.html#'+topic.id;
  el('headline').textContent = topic.title;
  el('summary').textContent = topic.summary;
  el('proof').href = repo+topic.proof;
  el('diagram').replaceChildren();
  topic.steps.forEach((step,i)=>{
    const item = make('li','');
    if (i) {
      const edge = make('span',step.edge);
      edge.className = 'edge';
      item.append(edge);
    }
    const button = make('button',step.name.en);
    button.prepend(make('b','0'+(i+1)));
    button.setAttribute('aria-controls','inspect');
    button.onkeydown = event => {
      const direction = {ArrowLeft:-1,ArrowRight:1}[event.key];
      if (!direction) return;
      event.preventDefault();
      const target = el('diagram').querySelectorAll('button')[i+direction];
      if (target) { target.focus(); target.click(); }
    };
    button.onclick = () => {
      el('diagram').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
      el('count').textContent = 'Step '+(i+1)+' / '+topic.steps.length;
      el('step').textContent = step.name.en;
      for (const key of ['detail','file','code','evidence','failure','action']) el(key).textContent = step[key].en ?? step[key];
      el('file').href = repo+step.file;
      el('answer').open = false;
    };
    item.append(button);
    el('diagram').append(item);
  });
  el('diagram').querySelector('button').click();
  scenario(topic.id);
}
for (const topic of topics) {
  const a = make('a',topic.title);
  a.href = '#'+topic.id;
  el('topics').append(a);
}
el('present').onclick = () => {
  const active = document.body.classList.toggle('present');
  el('present').setAttribute('aria-pressed',String(active));
  el('present').textContent = active ? 'Exit presentation' : 'Presenter view';
};
window.addEventListener('keydown', e=>{
  if (e.key==='Escape' && document.body.classList.contains('present')) el('present').click();
});
window.addEventListener('hashchange', () => {
  // Clicking the default topic adds its hash without changing the diagram.
  if (el('topics').querySelector('[aria-current="page"]')?.hash !== location.hash) show();
});
show();
fetch('./resilience.json').then(r=>r.json()).then(data=>{
  recorded(data);
  const id = location.hash.slice(1);
  if (id==='spark'||id==='kafka') scenario(id);
}).catch(()=>{ /* The source inspector remains usable without the capture. */ });
// An address with a topic leads to the diagram, not to the question above it.
if (topics.some(topic => '#' + topic.id === location.hash)) el('topics').scrollIntoView();
