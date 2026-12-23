const el=id=>document.getElementById(id);
const make=(tag,text='')=>Object.assign(document.createElement(tag),{textContent:text});
const text=(id,value)=>el(id).textContent=value;
const short=value=>value.replace('sha256:','').slice(0,12);
const count=(n,noun)=>n+' '+noun+(n===1?'':'s');
const wait=ms=>new Promise(done=>setTimeout(done,ms));
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));

const LABELS={
  restore_repeats_result:'A restored project repeats the same sorted result',
  layout_changes_result_does_not:'File layout changes while the sorted result does not',
  cancel_during_write_keeps_snapshot:'Cancelling inside an open file keeps the last snapshot readable',
  project_isolation:'Project A cannot read project B',
  resource_limits:'The kernel enforces the recorded memory, CPU and process limits',
  cleanup_after_success:'Success leaves no container or staging files',
  cleanup_after_timeout:'A timeout leaves no container or staging files',
  cleanup_after_cancellation:'A cancellation leaves no container or staging files',
  recovery_after_host_kill:'Recovery removes the container of a killed host process'
};
const DECISIONS={
  event_id:'The event ID separates a retry from a second award. Require producers to assign it once and keep it across retries.',
  player_points:'Two real awards share a player and an amount, so event B disappeared. Business values cannot identify an event.',
  none:'The retry counted as a third award for player 7. At-least-once delivery needs an idempotent consumer.'
};
const ENDINGS={cancelled:'Cancelled',timed_out:'The deadline passed',failed:'The run failed',interrupted:'The host process stopped'};
let page, state, local=false, busy=false, selected=0, held=false;
const baseline={}; // The snapshot that each project's current one is compared with.

const project=()=>state.projects[selected];

function table(id,head,rows){
  const target=el(id);
  target.replaceChildren();
  const top=target.insertRow();
  for(const label of head){const th=make('th',label);th.scope='col';top.append(th);}
  for(const values of rows){
    const row=target.insertRow();
    for(const value of values)row.insertCell().append(value instanceof Node?value:String(value));
  }
}

/* Run lifecycle */
function step(name,status,detail){
  document.querySelector(`#flow [data-step=${name}]`).dataset.state=status;
  text('f-'+name,detail);
}
function blocks(progress,discarded=false){
  // The text beside the blocks gives the exact count.
  el('rows').replaceChildren(...Array.from({length:Math.min(progress?.staged_rows||0,24)},()=>{
    const block=make('i');
    block.className=discarded?'discarded':progress.open_file?'open':'';
    return block;
  }));
}
function readers(){
  const {current,errors}=project();
  if(current)step('reader','done',(current.summary?current.summary.points+' points · ':'')+short(current.manifest.output.digest));
  else if(errors.snapshot)step('reader','stopped','An error, because the snapshot is unreadable');
  else step('reader','','No snapshot yet');
}
const copied=()=>local?'Choices saved to parameters.json, then copied':'Copied into the run';
function idle(message){
  step('source','','main.py, parameters, input');
  step('container','','Fresh for every run');
  step('staging','','Invisible to readers');
  step('commit','','One atomic pointer');
  blocks();
  text('status',message);
}
function moving(progress){
  step('source','done',copied());
  step('container','active','No network or host mount');
  step('staging',progress?'active':'',!progress?'Waiting for the first file':count(progress.staged_rows,'row')+(progress.open_file?' · '+progress.open_file+' is open':' · '+count(progress.complete_files,'complete file')));
  step('commit','','Waiting');
  blocks(progress);
}
function settled(){
  const {attempt,progress}=project().last, {status,output}=attempt.manifest, good=status==='succeeded';
  const rows=progress?.staged_rows||0;
  step('source','done',copied());
  step('container',good?'done':'stopped',attempt.cleanup.container_removed?'Removed':'Cleanup pending');
  step('staging',good?'done':'stopped',good?count(rows,'row')+' moved to the snapshot':rows?count(rows,'row')+' discarded':'Nothing was staged');
  step('commit',good?'done':'stopped',good?short(output.digest):'Never reached');
  blocks(progress,!good);
  text('status',good?'Published. Replacing one pointer made the new snapshot visible.':explain(attempt,progress));
}
function explain({manifest,reason},progress){
  const {current,errors}=project();
  const where=!progress?' before the first file opened.':progress.open_file?' while '+progress.open_file+' was open.':' after '+count(progress.complete_files,'complete file')+'.';
  const seen=current?' Readers still see the previous snapshot.':errors.snapshot?' The current snapshot is unreadable, so readers get an error.':' No snapshot exists yet, so readers see nothing.';
  return ENDINGS[manifest.status]+where+(reason?' '+reason:'')+seen;
}

/* Results, history and source */
function problems(){
  const {errors,runs}=project(), saved=runs.some(({manifest})=>manifest.status==='succeeded');
  return [errors.files&&errors.files+' Correct the working files'+(saved?' or restore a snapshot':'')+' before the next run.',
    errors.snapshot&&errors.snapshot+' Run again to publish a new snapshot.',
    errors.limits,errors.history&&errors.history+' The next run sets an unreadable record aside.'].filter(Boolean).join(' ');
}
function results(){
  const {id,current}=project(), want=state.expected, problem=problems();
  readers();
  source();
  for(const name of ['totals','digests'])el(name).replaceChildren();
  text('compare','Publish two snapshots to compare them.');
  if(!current){
    text('verdict',problem?'Needs attention':'');
    text('decision',problem||'Run once to publish a snapshot.');
    return;
  }
  const {manifest,summary}=current;
  if(summary){
    const ok=Object.keys(want).every(key=>want[key]===summary[key]);
    table('totals',['Measure','Expected','Snapshot'],Object.keys(want).map(key=>[key,want[key],summary[key]]));
    text('verdict',ok?'✓ Reconciled':'✗ Does not reconcile');
  } else text('verdict','No exercise totals');
  text('decision',problem||(summary&&DECISIONS[manifest.parameters.dedupe_key])||'This output has no awards dataset with player and points, so the exercise totals do not apply.');
  const row=(label,m)=>[label,m.parameters.dedupe_key??'',m.seed,Object.entries(m.output.files).map(([name,file])=>name.split('/').pop()+' '+short(file.sha256)).join(' · '),short(m.output.digest)];
  const rows=[row('Current',manifest)], {label,manifest:other,waiting}=baseline[id]||{};
  if(other&&other.run_id!==manifest.run_id){
    const files=m=>JSON.stringify(Object.entries(m.output.files).map(([name,file])=>[name,file.sha256]).sort());
    rows.push(row(label,other));
    text('compare',waiting?'Run again to compare the new snapshot with the restored one.':
      other.output.digest!==manifest.output.digest?'The sorted digests differ, so the published rows changed.':
      files(other)===files(manifest)?'Both runs produced identical files.':
      'File hashes differ because arrival order or partitioning changed. The sorted digest matches, so the result is the same.');
  } else text('compare','Change the seed or partition count and run again to compare two layouts.');
  table('digests',['Snapshot','Deduplicate by','Seed','File digests','Sorted digest'],rows);
}
function history(){
  if(!local)return;
  const {runs,current}=project();
  table('history',['Created (UTC)','Status','Deduplicate by','Seed','Sorted digest','Action'],runs.map(({manifest:m})=>{
    const live=m.run_id===current?.manifest.run_id;
    let action='';
    if(m.status==='succeeded'){
      action=make('button','Restore files');
      action.disabled=busy;
      action.setAttribute('aria-label','Restore working files from '+m.timestamps.created);
      action.onclick=()=>restore(m);
    }
    return [m.timestamps.created.slice(0,19).replace('T',' '),m.status.replace('_',' ')+(live?' · current':''),m.parameters.dedupe_key??'',m.seed,m.output?short(m.output.digest):'None',action];
  }));
}
function source(){
  const name=el('file').value, {last,runs,current}=project(), manifest=(last?.attempt||runs[0]||current)?.manifest;
  text('source',name==='manifest'?(manifest?JSON.stringify(manifest,null,2):'Run once to create a manifest.'):
    name==='log'?(last?last.attempt.log||'The last run printed nothing.':'No log is available. The local runner keeps the log of the last run until it stops.'):page.sources[name]);
}
el('file').onchange=source;

/* Controls */
function form(){
  // A value that was edited by hand gets its own option, so running does not replace it unnoticed.
  document.querySelectorAll('#controls [data-stored]').forEach(option=>option.remove());
  const {parameters,seed}=project();
  for(const [id,value] of Object.entries(parameters?{...parameters,seed}:{})){
    const control=el(id), stored=String(value);
    if(!control?.matches('#controls select'))continue;
    if(![...control.options].some(option=>option.value===stored)){
      const option=new Option(stored+' (stored)',stored);
      option.dataset.stored='';
      control.append(option);
    }
    control.value=stored;
  }
}
function choose(index){
  selected=index;
  [...el('projects').children].forEach((button,i)=>button.setAttribute('aria-pressed',i===index));
  form();
  idle('Predict the total before you run.');
  results();
  history();
}
function lock(value){
  // Disabling a focused control drops its focus. Return it only to a reader who was using the controls.
  if(value)held=document.activeElement!==document.body;
  busy=value;
  for(const control of document.querySelectorAll('#projects button,#controls select,#controls input,#run,#history button'))control.disabled=value;
  el('cancel').disabled=!value;
  if(!value&&held&&document.activeElement===document.body)el('run').focus({preventScroll:true});
}
async function api(path,body){
  const response=await fetch('/api/workspace'+path,body&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(response.status===404)return null;
  const data=await response.json();
  if(!response.ok)throw Error(data.error||'The local runner failed.');
  return data;
}
async function restore(manifest){
  if(busy)return;
  lock(true);
  el('cancel').disabled=true;
  try{
    state.projects[selected]=(await api('/restore',{project:project().id,run_id:manifest.run_id})).project;
    baseline[project().id]={label:'Restored',manifest,waiting:true};
    form();
    idle('Restored verified working files. Run again to compare the sorted digest.');
    results();
  }catch(error){text('status','Files were not restored. '+error.message);}
  finally{lock(false);history();}
}
el('cancel').onclick=async()=>{
  held=true;
  el('cancel').disabled=true;
  // The run may not have reached the server yet. Then the button must work again.
  try{el('cancel').disabled=(await api('/cancel',{})).cancelled||!busy;}
  catch(error){text('status',error.message);el('cancel').disabled=!busy;}
};

/* Runs */
async function follow(running){
  // A run started here may not have reached the server yet, so only a resumed run ends when nothing is active.
  while(!running||running()){
    // One lost answer must not freeze the view of a run whose own request still reports how it ends.
    const {active}=await api('/progress').catch(error=>{if(running)return {};throw error;});
    if(!active&&!running)break;
    if(active&&(!running||running()))moving(active.progress);
    await wait(150);
  }
}
async function runLocally(){
  let running=true;
  const polling=follow(()=>running).catch(()=>{ /* The run request reports the failure. */ });
  try{
    const {partitions,seed,dedupe_key,row_delay_ms,interrupt}=el('controls').elements;
    return (await api('/run',{project:project().id,seed:Number(seed.value),dedupe_key:dedupe_key.value,partitions:Number(partitions.value),row_delay_ms:Number(row_delay_ms.value),cancel_after_rows:interrupt.checked?1:0})).project;
  }finally{running=false;await polling;}
}
async function replay(){
  const {partitions,seed,dedupe_key,interrupt}=el('controls').elements;
  const record=page.evidence.matrix.find(({request:r})=>r.seed===Number(seed.value)&&r.dedupe_key===dedupe_key.value&&r.partitions===Number(partitions.value)&&r.cancel_after_rows===(interrupt.checked?1:0));
  const still=matchMedia('(prefers-reduced-motion:reduce)').matches;
  for(const progress of record.progress){moving(progress);if(!still)await wait(350);}
  // An unsuccessful run never moves the pointer, so the page keeps the snapshot it already showed.
  const current=record.attempt.manifest.status==='succeeded'?record.current:project().current;
  return {...project(),current,last:{attempt:record.attempt,progress:record.progress.at(-1)}};
}
function finish(result){
  const {id,current}=project(), compared=baseline[id];
  state.projects[selected]=result;
  if(!result.last)throw Error('Another process has run this project since.');
  if(result.last.attempt.manifest.status==='succeeded'){
    // The first run after a restore is compared with the restored snapshot.
    if(compared?.waiting)compared.waiting=false;
    else if(current)baseline[id]={label:'Previous',manifest:current.manifest};
  }
  results();
  settled();
}
el('controls').onsubmit=async event=>{
  event.preventDefault();
  if(busy)return;
  lock(true);
  moving(null);
  text('status',local?'Running in a new container…':'Replaying a recorded run…');
  try{finish(await(local?runLocally():replay()));}
  catch(error){idle('The run did not start or its result was lost. '+error.message);}
  finally{lock(false);history();}
};
async function resume(){
  // The page was opened or reloaded while the runner was busy.
  choose(Math.max(0,state.projects.findIndex(({id})=>id===state.active.project)));
  lock(true);
  moving(state.active.progress);
  text('status','Following a run that was already active…');
  try{
    await follow();
    finish((await api('')).projects[selected]);
  }catch(error){idle('Lost contact with the active run. '+error.message);}
  finally{lock(false);history();}
}

/* Page */
function record(){
  const {evidence}=page, {dependencies:needs,limits}=evidence.matrix[0].attempt.manifest, probe=evidence.facts.isolation;
  text('recorded','Recorded '+evidence.generated_utc.slice(0,10)+' on a local Docker engine · Python '+needs.python+' · '+needs.machine+' · '+limits.memory_mb+' MB and '+limits.cpu_percent+'% of one CPU per run');
  el('checklist').replaceChildren(...page.checks.filter(name=>evidence.checks[name]===true).map(name=>make('li','✓ '+LABELS[name])));
  table('probe',['Attempt','Observed'],[
    ['Find project A’s own marker',probe.own_marker_found?'Found, so the search works':'Not found'],
    ['Find project B’s marker',probe.other_marker_found?'Found':'Not found in '+probe.files_scanned.toLocaleString('en-US')+' files'],
    ['Open project B’s file by its host path',probe.neighbor_file],
    ['Request project B through the storage API',probe.host_path],
    ['See other processes',probe.processes===2?'Only its own program and supervisor':probe.processes+' processes'],
    ['Reach the Docker socket',probe.docker_socket],
    ['Open shared memory',probe.shared_memory],
    ['Open a network connection',probe.network],
    ['Write to the root filesystem',probe.root_write]]);
}
async function start(){
  page=await(await fetch('./workspace.json')).json();
  record();
  // Only a server without this API means a recorded page. Any other failure must stay visible.
  state=location.hostname==='127.0.0.1'&&location.pathname==='/workspace.html'?await api(''):null;
  local=state!==null;
  document.body.classList.toggle('recorded',!local);
  state??={active:null,expected:{awards:3,players:2,points:25},projects:[{id:'rewards-a',seed:42,parameters:{dedupe_key:'event_id',partitions:2},current:null,runs:[],last:null,errors:{}}]};
  text('mode',local?'Local runner · every run starts a real container · projects persist on this machine':'Recorded local runs · this page replays captured results and starts no container');
  el('file').replaceChildren(new Option('Run manifest','manifest'),...(local?[new Option('Program log','log')]:[]),...Object.keys(page.sources).map(name=>new Option(name,name)));
  el('projects').replaceChildren(...state.projects.map(({id},index)=>{
    const button=make('button',id);
    button.type='button';
    button.onclick=()=>choose(index);
    return button;
  }));
  if(state.active)return resume();
  choose(0);
  el('run').disabled=false;
}
start().catch(error=>{
  text('mode',page?'The local workspace is unavailable. '+error.message:'Workspace evidence is unavailable.');
  text('status','Nothing was run.');
});
