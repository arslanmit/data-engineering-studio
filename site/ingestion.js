import {story,decisions,crashMap,lesson,outcome,original,compare,payload,statements,cause,list,times,ORDERS,OUTCOMES} from './ingestion-story.js';

const el=id=>document.getElementById(id);
const make=(tag,text='',name='')=>Object.assign(document.createElement(tag),{textContent:text,className:name});
const text=(id,value)=>el(id).textContent=value;
const CHOICES=['rate_limit','repeated_page','crash','save_cursor','dedupe_key'];
let page, run=null, steps=[], local=false, busy=false, merging=0, log='', loaded='';
// A local project keeps its own copy of the program, which the learner may have changed.
const file=name=>run?.files?.[name.replace('project/','')]??page.sources[name];
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));

function table(id,head,rows){
  const cell=(tag,scope,value)=>value instanceof Node?value:Object.assign(make(tag,String(value)),scope&&{scope});
  el(id).replaceChildren(...[head,...rows].map((values,index)=>{
    const row=make('tr');
    row.append(...values.map((value,column)=>index?cell(column?'td':'th',!column&&'row',value):cell('th','col',value)));
    return row;
  }));
}

/* Steps */
function show(index){
  const step=steps[index], last=index===steps.length-1;
  for(const lane of document.querySelectorAll('#flow li')){
    lane.dataset.state=lane.dataset.lane===step.lane?step.state:'';
    lane.querySelector('span').textContent=step[lane.dataset.lane];
  }
  feed(step);
  el('saved').replaceChildren(...Object.entries(times(step.saved)).map(([id,count])=>count>1?make('b',id+' ×'+count,'again'):make('b',id)));
  text('told',step.told+(last?' '+el('verdict').textContent:''));
  text('position',index+1+' / '+steps.length);
  el('step').value=index+1;
  el('step').setAttribute('aria-valuetext',index+1+' of '+steps.length);
  el('back').disabled=index===0;
  el('next').disabled=el('end').disabled=el('pending').hidden=last;
  el('result').hidden=el('verdict').hidden=!last;
}
function feed({saved,quarantined,place}){
  const items=(run?.feed||page.feed).map(({event_id,player,points},index)=>{
    const state=saved.includes(event_id)?'stored':quarantined.includes(event_id)?'quarantined':index<place?'missing':'', item=make('li','',state);
    item.append(make('b',event_id),...['player '+player,points+' points',state||'not read'].map(line=>make('span',line)));
    return item;
  });
  items.splice(place,0,Object.assign(make('li','','cursor'),{ariaLabel:'Saved cursor'}));
  el('feed').replaceChildren(...items);
}
const at=()=>el('step').value-1;
const go=index=>run&&show(Math.min(Math.max(0,index),steps.length-1));
el('step').oninput=()=>go(at());
for(const [id,target] of Object.entries({back:()=>at()-1,next:()=>at()+1,end:()=>steps.length-1}))el(id).onclick=()=>{
  go(target());
  // A disabled button drops the focus. The slider takes it, so the keys keep working.
  if(el(id).disabled)el('step').focus({preventScroll:true});
};
document.addEventListener('keydown',event=>{
  const move={ArrowRight:1,ArrowLeft:-1}[event.key];
  if(!move||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||event.target.closest('input,select,textarea,pre,.wide'))return;
  go(at()+move);
});

/* Result */
function result(){
  const {request,verdict,datasets}=run, {expected,observed,missing,duplicated,wrong,different}=verdict, found=outcome(verdict), guess=el('controls').elements.prediction.value;
  const kept=new Set((datasets.raw_pages||[]).flatMap(({body})=>JSON.parse(body).deliveries.map(row=>row.event_id)));
  text('verdict',(verdict.exactly_once?'✓ ':'✗ ')+OUTCOMES[found]+'.'+(!guess?'':guess===found?' You predicted this.':' You predicted: '+OUTCOMES[guess].toLowerCase()+'.'));
  table('totals',['Measure','Expected','Database'],[...['awards','players','points'].map(name=>[name,expected[name],observed[name]]),
    ['missing','none',missing.map(id=>id+(kept.has(id)?' (in the raw pages)':' (never saved)')).join(', ')||'none'],['counted more than once','none',list(duplicated)||'none'],['stored with other values','none',list(wrong)||'none'],
    ...(found==='wrong'?[['tables that differ','none',list(different).replace('_',' ')]]:[])]);
  const fits=original(run,page.evidence.matrix[0]);
  el('changed').hidden=fits;
  el('explained').hidden=!fits;
  if(!fits)return;
  el('decision').replaceChildren(...decisions(run).map(([choice,consequence])=>{
    const item=make('li');
    item.append(make('strong',choice+'. '),consequence);
    return item;
  }));
  const map=crashMap(page.evidence,request,page.feed), orders=Object.keys(ORDERS);
  text('lesson',lesson(map,request.dedupe_key));
  table('map',['The worker dies',...Object.values(ORDERS)],map.rows.map(({label,cells})=>[label,...cells.map(({text,state,kills,now},index)=>
    make('td',text+(kills?` (${kills} kills)`:'')+(now?' · killed here':''),[state,orders[index]===request.save_cursor&&'chosen',now&&'now'].filter(Boolean).join(' ')))]));
}
function open(record){
  run=record;
  if(el('sql').value===loaded)reset();
  steps=story(run,run.feed||page.feed);
  const {request:r}=run, chosen=name=>[...el('controls').elements[name].options].find(({value})=>value===r[name])?.text??r[name];
  text('shown',['Cursor: '+chosen('save_cursor'),'Key: '+chosen('dedupe_key'),r.rate_limit&&'429',r.repeated_page&&'repeated page',r.crash&&'kill'].filter(Boolean).join(' · '));
  Object.assign(el('step'),{max:steps.length,disabled:false});
  el('merge').disabled=false;
  merging++; // Drop the answer of a merge that still uses the pages of another run.
  text('merged','The run above kept '+run.datasets.raw_pages.length+' pages.');
  result();
  source();
  show(0);
}

/* The merge in the browser */
const RESULT=`SELECT 'award' AS from_table, event_id, player, points, event_time, schema_version, source_partition, NULL AS awards FROM award
UNION ALL BY NAME SELECT 'player_total' AS from_table, player, awards, points FROM player_total
UNION ALL BY NAME SELECT DISTINCT 'quarantine' AS from_table, event_id, player, points, event_time, schema_version, source_partition
  FROM delivery JOIN conflict USING (event_id)`;
function reset(){el('sql').value=loaded=file('project/increment.sql');}
el('reset').onclick=reset;
el('merge').onclick=async()=>{
  const turn=++merging, {raw_pages}=run.datasets, key=run.request.dedupe_key;
  const literal=value=>typeof value==='number'?value:"'"+String(value).replaceAll("'","''")+"'";
  const script=statements(file('project/schema.sql'));
  for(const {load,body} of raw_pages){
    JSON.parse(body).deliveries.forEach((row,index)=>{
      const values={load,position:index+1,...row,payload_digest:payload(row)};
      script.push(`INSERT INTO delivery (${Object.keys(values)}) VALUES (${Object.values(values).map(literal)})`);
    });
    const values={load,dedupe_key:literal(key)};
    script.push(...statements(el('sql').value.replace(/\$(load|dedupe_key)\b/g,(_,name)=>values[name])));
  }
  text('merged','Loading DuckDB and merging…');
  let told;
  try{
    const {execute}=await import('./duck-engine.js');
    const {columns,rows}=await execute(script,RESULT,false,20000), part=name=>rows.filter(([table])=>table===name).map(row=>
      Object.fromEntries(columns.map((column,index)=>[column,row[index]]).filter(([column,value])=>column!=='from_table'&&value!==null)));
    const {right,told:found}=compare({awards:part('award'),totals:part('player_total'),quarantine:part('quarantine')},run.feed||page.feed);
    told=`${right?'✓':'✗'} ${raw_pages.length} pages gave ${found}`;
  }catch(error){told='DuckDB stopped: '+error.message;}
  if(turn===merging)text('merged',told);
};

/* Runs */
function source(){
  const name=el('file').value;
  text('source',file(name)??(name==='log'?log||'No log is available. The local runner keeps the log of the last run until it stops.':
    !run?'Run once to see this.':name==='rows'?run.datasets.timeline.map(row=>JSON.stringify(row)).join('\n'):JSON.stringify(run.attempt.manifest,null,2)));
}
el('file').onchange=source;
async function api(path,body){
  const response=await fetch('/api/ingestion'+path,body&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).catch(()=>{throw Error('The local runner does not answer.');});
  if(response.status===404&&!path)return null; // This server does not offer the exercise.
  const data=await response.json().catch(()=>({error:'The local runner gave no readable answer.'}));
  if(!response.ok||data.error)throw Error(data.error||'The local runner failed.');
  return data;
}
function published({current,last,errors}){
  const attempt=last?.attempt;
  log=attempt?.log||'';
  if(attempt&&attempt.manifest.status!=='succeeded')throw Error([attempt.reason||(
    attempt.manifest.status==='timed_out'?'The run exceeded its time limit.':'The run was cancelled.'),cause(log)].join(' ').trim());
  if(!current)throw Error(errors.snapshot||'Nothing is published yet.');
  if(!current.summary||!current.datasets.timeline||!current.datasets.raw_pages)throw Error(errors.snapshot||'This program publishes something else.');
  const {manifest,summary,datasets}=current;
  return {request:manifest.parameters,attempt:{manifest},datasets,verdict:summary,feed:summary.feed,files:summary.files};
}
async function present(note,result){
  busy=true;
  text('told',note);
  try{
    open(await result());
    el('story').scrollIntoView({block:'nearest'});
    el('step').focus({preventScroll:true});
  }catch(error){text('told','There is no new result. '+error.message);source();}
  finally{busy=false;}
}
el('controls').onsubmit=event=>{
  event.preventDefault();
  if(busy)return;
  const {elements}=el('controls'), request=Object.fromEntries(CHOICES.map(name=>[name,elements[name].type==='checkbox'?elements[name].checked:elements[name].value]));
  present(local?'Running in a new container. This takes a few seconds.':'',async()=>
    local?published((await api('/run',{project:'rewards-ingestion',cancel_after_rows:0,...request})).project):
      page.evidence.matrix.find(({request:r})=>CHOICES.every(name=>r[name]===request[name])));
};
/* A reload does not stop a run. Wait for its end, then show what it published. */
async function resumed(){
  while((await api('/progress')).active)await new Promise(resolve=>setTimeout(resolve,500));
  return published((await api('')).projects[0]);
}

async function start(){
  page=await(await fetch('./ingestion.json')).json();
  const {evidence,checks,sources}=page, day=evidence.generated_utc.slice(0,10), {dependencies:needs,limits}=evidence.matrix[0].attempt.manifest;
  text('recorded',`Recorded on ${day} on a local Docker engine · Python ${needs.python} · ${needs.machine} · ${limits.memory_mb} MB and ${limits.cpu_percent}% of one CPU per choice`);
  text('map-origin',`Recorded on ${day}. Each kill had a new database and a successor that finished the feed. No other fault was on.`);
  el('checklist').replaceChildren(...Object.values(checks).map(label=>make('li','✓ '+label)));
  el('reset').onclick();
  // Only a server without this API means a recorded page. Any other failure must stay visible.
  const state=location.hostname==='127.0.0.1'&&location.pathname==='/ingestion.html'?await api(''):null;
  local=state!==null;
  text('mode',local?'Local runner · every run starts a real container and measures its own times':'Recorded runs · this page replays captured results and starts no container');
  el('file').replaceChildren(...Object.entries({rows:'Rows of this run',manifest:'Run manifest',...(local&&{log:'Program log'})}).map(([value,label])=>new Option(label,value)),
    ...Object.keys(sources).map(name=>new Option(name,name)));
  feed({saved:[],quarantined:[],place:0});
  source();
  el('run').disabled=false;
  if(local)restore(state.projects[0]);
  if(state?.active)present('A run is still active. Its result will appear here.',resumed);
}
function restore(project){
  // A value that was edited by hand gets its own option, so running does not replace it unnoticed.
  for(const name of project.parameters?CHOICES:[]){
    const control=el('controls').elements[name], value=project.parameters[name];
    if(control.type==='checkbox'){control.checked=value===true;continue;}
    if(![...control.options].some(option=>option.value===value))control.append(new Option(value+' (stored)',value));
    control.value=value;
  }
  if(!project.current&&!project.errors.snapshot)return;
  // The last run may have failed. The result before it is still published.
  try{open(published({...project,last:null}));}
  catch(error){text('told','The last local result cannot be shown. '+error.message);}
  log=project.last?.attempt.log||'';
  source();
}
start().catch(error=>{
  text('mode',page?'The local runner is unavailable. '+error.message:'The recorded runs are unavailable.');
  text('told','Nothing can be run.');
});
