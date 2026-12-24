import {SURPRISES,AWARDS,VERSIONS,OUTCOMES,outcome,recorded,arrived,steps,decisions,original,points,answers,designMap,killMap,script,single,cause,list,day,clock} from './warehouse-story.js';

const el=id=>document.getElementById(id);
const make=(tag,text='',name='')=>Object.assign(document.createElement(tag),{textContent:text,className:name});
const text=(id,value)=>el(id).textContent=value;
const CHOICES=[...SURPRISES,'awards','versions'], TEAMS={Fox:'--fox',Owl:'--owl',Elk:'--elk'};
const color=team=>`var(${TEAMS[team]||'--unknown'})`;
let page, run=null, told=[], local=false, busy=false, picked=false, asking=0, log='', loaded='';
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
  const step=told[index], last=index===told.length-1;
  loads(step.loads);
  picture(step);
  text('told',step.told+(last?' '+el('verdict').textContent:''));
  text('position',index+1+' / '+told.length);
  el('step').value=index+1;
  el('step').setAttribute('aria-valuetext',`Build ${step.build.build}, ${index+1} of ${told.length}`);
  el('back').disabled=index===0;
  el('next').disabled=el('end').disabled=el('pending').hidden=last;
  el('result').hidden=el('verdict').hidden=!last;
}
function loads(entries){
  el('loads').replaceChildren(...entries.map(({load,awards,moves,state})=>{
    const item=make('li','',state);
    item.append(make('strong','Load '+load),...awards.map(({id,note})=>make('span',`${id} · ${note}`)),
      ...moves.map(({who,team,since})=>make('span',`${who[0].toUpperCase()+who.slice(1)} → ${team}, ${day(since)}${clock(since)==='00:00'?'':' '+clock(since)}`)),make('span',{now:'read now',read:'read before',skipped:'skipped'}[state]||'not read yet','state'));
    return item;
  }));
}
function bead({id,points,wrong,uncovered,fresh},name){
  const kind=name||(wrong?'wrong':fresh?'fresh':'');
  return Object.assign(make('span',`${id} ${points}`,'award '+kind),{title:`Award ${id}, ${points} points. ${{wrong:uncovered?'Its version does not cover this moment.':'It must not be here.',fresh:'This build wrote it.',aside:'It does not count.',missing:'It should count.'}[kind]||'An earlier build wrote it.'}`});
}
function picture({columns,rows,missing,quarantine}){
  const head=make('tr');
  head.append(make('th','Version'),...columns.map((time,index)=>{
    const cell=Object.assign(make('th'),{scope:'col'});
    if(!index||day(time)!==day(columns[index-1]))cell.append(make('span',day(time)),make('br'));
    cell.append(clock(time));
    return cell;
  }));
  const line=(title,note,awards,name,bar)=>{
    const row=make('tr'), label=Object.assign(make('th',title),{scope:'row'});
    label.append(make('small',note));
    row.append(label,...columns.map((_,column)=>{
      const cell=make('td');
      if(bar&&column>=bar.from&&column<bar.to){
        const mark=make('i','',[column===bar.from&&bar.starts&&'first',column===bar.to-1&&bar.ends&&'last'].filter(Boolean).join(' '));
        mark.style.setProperty('--team',color(bar.team));
        cell.append(mark);
      }
      cell.append(...awards.filter(award=>award.column===column).map(award=>bead(award,name)));
      return cell;
    }));
    return row;
  };
  let player;
  const body=rows.map(row=>{
    const from=!row.start||row.start<'1901'?'':`from ${day(row.start)}${clock(row.start)==='00:00'?'':' '+clock(row.start)}`, to=!row.end||row.end>'9999'?'':`to ${day(row.end)}${clock(row.end)==='00:00'?'':' '+clock(row.end)}`;
    const made=line(`Player ${row.player} · ${row.team??'no version'}`,row.broken?`${from} ${to}: it ends before it starts`:[from,to].filter(Boolean).join(' ')||'at any time',row.awards,'',{...row,starts:row.start>=columns[0],ends:row.end<'9999'});
    if(row.player!==player)made.className='next';
    player=row.player;
    return made;
  });
  for(const [title,note,awards,name] of [['Quarantine','the deliveries contradict each other',quarantine,'aside'],['Missing','no table holds it',missing,'wrong']])if(awards.length){
    const made=line(title,note,awards,name);
    made.className='next';
    body.push(made);
  }
  const top=document.createElement('thead'), rest=document.createElement('tbody');
  top.append(head);
  rest.append(...body);
  el('picture').replaceChildren(top,rest);
}
function legend(){
  el('legend').replaceChildren(...Object.keys(TEAMS).map(team=>{
    const item=make('li'), mark=make('i');
    mark.style.setProperty('--team',color(team));
    item.append(mark,'valid in '+team);
    return item;
  }),...[['fresh','written by this build'],['','left as it was'],['wrong','does not belong here, or is missing'],['aside','set aside']].map(([kind,meaning])=>{
    const item=make('li');
    item.append(make('span','A 8','award '+kind),meaning);
    return item;
  }),make('li','Each column is a moment. The distances are not to scale.'));
}
const at=()=>el('step').value-1;
const go=index=>run&&show(Math.min(Math.max(0,index),told.length-1));
el('step').oninput=()=>go(at());
for(const [id,target] of Object.entries({back:()=>at()-1,next:()=>at()+1,end:()=>told.length-1}))el(id).onclick=()=>{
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
const mark=found=>found?make('td',(found.ok?'✓ ':'✗ ')+found.text,found.ok?'good':'bad'):make('td');
function result(){
  const found=outcome(run.verdict), guess=el('controls').elements.prediction.value, {rows,total}=points(run), number=(value,right)=>make('td',String(value),value===right?'':'bad');
  text('verdict',(found==='right'?'✓ ':'✗ ')+OUTCOMES[found]+'.'+(!guess?'':guess===found?' You predicted this.':' You predicted: '+OUTCOMES[guess].toLowerCase()+'.'));
  table('totals',['Team','Expected','After the backfill','After the full refresh'],[...rows.map(({date_key,team,points:[right,...built]})=>[`${team}, ${day(date_key)}`,right,...built.map(value=>number(value,right))]),
    ['All teams',total[0],...total.slice(1).map(value=>number(value,total[0]))]]);
  table('answers',['Question','After the backfill','After the full refresh'],answers(run).map(([question,...found])=>[question,...found.map(mark)]));
  const fits=original(run,page.evidence.designs[0]);
  el('changed').hidden=fits;
  el('explained').hidden=!fits;
  if(!fits)return;
  el('decision').replaceChildren(...decisions(run).map(([choice,consequence])=>{
    const item=make('li');
    item.append(make('strong',choice+'. '),consequence);
    return item;
  }));
  const map=designMap(page.evidence,page,page.surprises,run.request), cells=map.flatMap(row=>row.cells), right=cells.filter(({wrong})=>wrong==='right').length, silent=cells.filter(({wrong,agree})=>wrong!=='right'&&agree).length;
  text('lesson',`With these loads, ${right} of ${cells.length} designs end${right===1?'s':''} right.`+(silent?` In ${silent} wrong one${silent>1?'s':''}, both builds agree with each other.`:'')+' Each cell shows the points after the backfill.');
  table('map',['A build writes',...Object.values(VERSIONS)],map.map(({label,cells})=>[label,...cells.map(({wrong,total,faults,chosen})=>
    make('td',total+(wrong==='right'?' ✓':': '+faults.join(', ')),[wrong==='right'?'exact':'changed',chosen&&'now'].filter(Boolean).join(' ')))]));
  const deaths=killMap(page.evidence), names=['quarantine','dim_player','fct_award','team_points'];
  text('dying',`The check killed a backfill of the safe design before each of its ${deaths.total} changes to the database. Each death left one of these mixtures of old and new tables. Every time, the same loads were built once more, and the warehouse was right.`);
  table('kills',['Builds that died',...names],deaths.groups.map(({kills,tables})=>[kills,...names.map(name=>make('td',tables[name],tables[name]==='new'?'new':''))]));
}
function open(record){
  run=record;
  told=steps(run,run);
  const {request:r}=run, chosen=name=>[...el('controls').elements[name].options].find(({value})=>value===r[name])?.text??r[name];
  text('shown',['Awards: '+chosen('awards').toLowerCase(),'Versions: '+chosen('versions').toLowerCase()].join(' · '));
  Object.assign(el('step'),{max:told.length,disabled:false});
  el('ask').disabled=false;
  forget();
  result();
  // Show the file that the chosen design uses, unless the learner has picked another one.
  const {awards,versions}=page.designs;
  if(!picked)el('file').value='project/'+([...Object.values(awards[r.awards]||{}),...Object.values(versions[r.versions]||{})][0]||'models/fct_award.sql');
  source();
  show(0);
}

/* Questions in the browser */
function forget(){
  asking++; // Drop the answer to a question about another run, or to another question.
  el('found').replaceChildren();
  if(run)text('answered','The tables of the run above are ready.');
}
function reset(){
  forget();
  el('sql').value=page.questions[el('question').value];
  loaded=el('sql').value;
}
el('reset').onclick=reset;
el('question').onchange=()=>{if(el('sql').value===loaded||confirm('Replace your query?'))reset();};
el('ask').onclick=async()=>{
  const turn=++asking;
  let query, said, answer={columns:[],rows:[]};
  el('found').replaceChildren();
  try{query=single(el('sql').value);}catch(error){text('answered',error.message);return;}
  text('answered','Loading DuckDB and asking…');
  try{
    const {execute}=await import('./duck-engine.js');
    if(turn!==asking)return; // A second click can overtake the first one while the engine loads.
    // Text looks the same in every browser. DuckDB would send a moment as a number.
    answer=await execute(script(run),`SELECT COLUMNS(*)::VARCHAR FROM (${query}\n)`,false,200);
    said=answer.rows.length?`${answer.rows.length} row${answer.rows.length>1?'s':''}.`:'No row.';
  }catch(error){said='DuckDB stopped: '+error.message;}
  if(turn!==asking)return;
  text('answered',said);
  if(answer.rows.length)table('found',answer.columns,answer.rows.map(row=>row.map(value=>value??'NULL')));
};

/* Runs */
function source(){
  const name=el('file').value;
  text('source',file(name)??(name==='log'?log||'No log is available. The local runner keeps the log of the last run until it stops.':
    !run?'Run once to see this.':name==='rows'?run.states.flatMap((state,index)=>Object.entries(state).filter(([table])=>table!=='dim_date').flatMap(([table,rows])=>
      rows.map(row=>`build ${run.builds[index].build} · ${table} · ${JSON.stringify(row)}`))).join('\n'):JSON.stringify(run.attempt.manifest,null,2)));
}
el('file').onchange=()=>{picked=true;source();};
async function api(path,body){
  const response=await fetch('/api/warehouse'+path,body&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).catch(()=>{throw Error('The local runner does not answer.');});
  if(response.status===404&&!path)return null; // This server does not offer the exercise.
  const data=await response.json().catch(()=>({error:'The local runner gave no readable answer.'}));
  if(!response.ok||data.error)throw Error(data.error||'The local runner failed.');
  return data;
}
const lines=body=>body.split('\n').filter(line=>line.trim()).map(line=>JSON.parse(line));
function published({current,last,errors}){
  const attempt=last?.attempt;
  log=attempt?.log||'';
  if(attempt&&attempt.manifest.status!=='succeeded')throw Error([attempt.reason||(
    attempt.manifest.status==='timed_out'?'The run exceeded its time limit.':'The run was cancelled.'),cause(log)].join(' ').trim());
  if(!current)throw Error(errors.snapshot||'Nothing is published yet.');
  if(!current.summary)throw Error(errors.snapshot||'This program publishes something else.');
  const {manifest,summary:{files,...verdict},datasets}=current, request=manifest.parameters, tables=Object.keys(page.evidence.designs[0].tables[0]);
  const states=datasets.builds.map(({step})=>Object.fromEntries(tables.map(name=>[name,datasets.states.filter(row=>row.step===step&&row.table===name).map(({row})=>row)])));
  const raw={pages:lines(files['input/raw_pages.jsonl']),moves:lines(files['input/moves.jsonl'])};
  return {request,attempt:{manifest},builds:datasets.builds,states,verdict,files,...arrived(raw,JSON.parse(files['choices.json']).surprises,request)};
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
  present(local?'dbt is building in a new container. This takes about ten seconds.':'',async()=>
    local?published((await api('/run',{project:'rewards-warehouse',cancel_after_rows:0,...request})).project):
      {...recorded(page.evidence,request),...arrived(page,page.surprises,request)});
};
/* A reload does not stop a run. Wait for its end, then show what it published. */
async function resumed(){
  while((await api('/progress')).active)await new Promise(resolve=>setTimeout(resolve,500));
  return published((await api('')).projects[0]);
}

async function start(){
  page=await(await fetch('./warehouse.json')).json();
  const {evidence,checks,sources,questions}=page, date=evidence.generated_utc.slice(0,10), {dependencies:{python,machine,packages},limits}=evidence.designs[0].attempt.manifest;
  text('recorded',`Recorded on ${date} on a local Docker engine · Python ${python} · dbt ${packages['dbt-core']} · DuckDB ${packages.duckdb} · ${machine} · ${limits.memory_mb} MB and ${limits.cpu_percent/100} CPU per run`);
  el('checklist').replaceChildren(...Object.values(checks).map(label=>make('li','✓ '+label)));
  el('question').replaceChildren(...Object.keys(questions).map(name=>new Option(name,name)));
  reset();
  legend();
  // Only a server without this API means a recorded page. Any other failure must stay visible.
  const state=location.hostname==='127.0.0.1'&&location.pathname==='/warehouse.html'?await api(''):null;
  local=state!==null;
  text('mode',local?'Local runner · every run starts dbt in a real container':'Recorded runs · this page replays captured results and starts no container');
  el('file').replaceChildren(...Object.keys(sources).map(name=>new Option(name,name)),
    ...Object.entries({rows:'Rows of this run',manifest:'Run manifest',...(local&&{log:'Program log'})}).map(([value,label])=>new Option(label,value)));
  loads([]);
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
