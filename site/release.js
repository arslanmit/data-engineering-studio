import {FAULTS,BEYOND,DESIGNS,TASKS,list,short,recorded,recordedStories,published,original,beyond,tell,verdict,designMap,crashMap} from './release-story.js';
import {MANIFEST,canonical,digest,describe,artifact,ownManifest,approvedDigest} from './release-digest.js';
import {cause} from './warehouse-story.js';

const el=id=>document.getElementById(id);
const make=(tag,text='',name='')=>Object.assign(document.createElement(tag),{textContent:text,className:name});
const text=(id,value)=>el(id).textContent=value;
const CHOICES=[...FAULTS,...Object.keys(DESIGNS)], EDITED='fct_award.jsonl';
const PREDICTIONS={right:'readers always see one whole, right release',wrong:'readers will see something wrong'};
const STATES={waiting:'· waiting',done:'✓ done',refused:'⊘ refused',killed:'✗ killed',repeated:'↻ repeated',failed:'✗ failed'};
let page, run=null, told=[], local=false, busy=false, picked=false, guess='', log='', approved=null, judging=0;
// A local project keeps its own copy of the program, which the learner may have changed.
const file=name=>run?.files?.[name.replace('project/','')]??page.sources[name];
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));

function table(target,head,rows){
  const cell=(tag,scope,value)=>value instanceof Node?value:Object.assign(make(tag,String(value)),scope&&{scope});
  target.replaceChildren(...[head,...rows].map((values,index)=>{
    const row=make('tr');
    row.append(...values.map((value,column)=>index?cell(column?'td':'th',!column&&'row',value):cell('th','col',value)));
    return row;
  }));
}
const say=(title,words)=>el('told').replaceChildren(make('strong',title+' '),words);

/* Scenes */
function show(index){
  const scene=told[index], before=told[index-1], last=index===told.length-1;
  work(scene,before);
  loads(scene.loads);
  shelf(scene,before);
  say(scene.title,scene.told+(last?' '+el('verdict').textContent:''));
  text('position',index+1+' / '+told.length);
  el('step').value=index+1;
  el('step').setAttribute('aria-valuetext',`${scene.title}, ${index+1} of ${told.length}`);
  el('back').disabled=index===0;
  el('next').disabled=el('end').disabled=el('pending').hidden=last;
  el('result').hidden=el('verdict').hidden=!last;
}
function work({tasks,restore},before){
  const cell=(state,old)=>make('td',STATES[state]??String(state),state+(before&&old!==state?' now':''));
  const back=cell(restore,before?.restore);
  back.colSpan=TASKS.length;
  table(el('work'),['Window',...TASKS],[...tasks.map((row,at)=>['Window '+row.window,...TASKS.map(task=>cell(row[task],before?.tasks[at]?.[task]))]),['Go back',back]]);
}
function loads(entries){
  el('loads').replaceChildren(...[...new Set(entries.map(({window})=>window))].map(window=>{
    const box=make('div'), items=make('ol'), mine=entries.filter(entry=>entry.window===window);
    items.append(...mine.map(({load,short:name,closed,state})=>{
      const item=make('li','',state);
      item.append(make('strong','Load '+load),make('span',{arrived:'✓ arrived',missing:'✗ missing',changed:'≠ other bytes',waiting:'· not here yet'}[state]),
        make('code',closed?'note '+name.slice(0,8):'no note yet'));
      return item;
    }));
    box.append(make('p',`Window ${window} is ${mine.every(({closed})=>closed)?'closed':'open'}.`),items);
    return box;
  }));
}
function shelf(scene,before){
  const {artifacts,ledger,pointer,reader}=scene, copied=run.request.switch==='copy';
  const lines=(tag,...parts)=>{const box=make(tag);box.append(...parts.filter(Boolean));return box;};
  const line=(value,name='')=>value&&make('span',value,name), none=words=>[make('li',words)];
  el('artifacts').replaceChildren(...artifacts.length?artifacts.map(({short:name,window,loads,change,changed,approved:known,current})=>lines('li',make('code',name),
    line(`${window===null?'no known window':'window '+window}${loads.length?`, made when loads ${list(loads.map(String))} had arrived`:''}`),
    line(known?'✓ approved':'· not approved'),
    change&&line(`✗ ${change.award===null?change.file+' has changed':`award ${change.award} now has ${change.points} points`}${change.fitting?', with a fitting manifest':''}`,'hurt'),
    changed.length>0&&line('changed: '+changed.join(', '),'hurt'),current&&line('← the pointer names it'))):none('None yet.'));
  el('ledger').replaceChildren(...ledger.length?ledger.map(({short:name,window})=>lines('li',make('code',name),line(window===null?'':'window '+window))):none('Nothing is approved yet.'));
  el('pointer').replaceChildren(...(pointer?[make('strong','Release '+pointer.release),line(pointer.window===null?'no window':'window '+pointer.window),make('code',pointer.short??'no artifact'),
    line(pointer.previous?`before it: release ${pointer.previous.release}, window ${pointer.previous.window}`:'before it: nothing'),
    pointer.withdrew!==null&&line('withdrew release '+pointer.withdrew),copied&&line('Readers use copied tables beside it.')]:[line(reader.problem?'It cannot be read.':'There is no pointer yet.')]).filter(Boolean));
  // The tables of an edited program may hold any rows.
  const awards=(reader.tables.fct_award??[]).map(row=>`${row?.event_id??'?'} ${row?.points??'?'}`);
  el('reader').replaceChildren(...[make('strong',(reader.wrong?'✗ ':reader.view==='nothing'?'○ ':'✓ ')+(reader.after??reader.view)),
    pointer&&line('under release '+pointer.release),reader.problem&&line(String(reader.problem),'hurt'),awards.length>0&&line('Points of each award: '+awards.join(', '))].filter(Boolean));
  const news={artifacts,ledger,pointer,reader:[reader.content,reader.view,reader.problem]};
  const old=before&&{artifacts:before.artifacts,ledger:before.ledger,pointer:before.pointer,reader:[before.reader.content,before.reader.view,before.reader.problem]};
  for(const name of Object.keys(news))el(name).parentElement.className=name==='reader'&&reader.wrong?'wrong':old&&JSON.stringify(news[name])!==JSON.stringify(old[name])?'now':'';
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
  if(!move||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||event.target.closest('input,select,textarea,pre,.wide,.lane'))return;
  go(at()+move);
});

/* Result */
function result(){
  const found=verdict(run), right=found.startsWith('✓');
  text('verdict',found+(!guess?'':right===(guess==='right')?' You predicted this.':` You predicted: ${PREDICTIONS[guess]}.`));
  const known=CHOICES.every(name=>typeof run.request[name]==='boolean'||page.choices[name]?.includes(run.request[name]));
  const told=known&&recorded(page,run.request), same=known&&original(run,told), others=same?beyond(run,told):[], fits=same&&!others.length;
  text('changed',others.length?`The comparison of the designs is left out, because no recorded combination has ${list(others)}.`:
    'This run used a changed project or other input. The verdict above still holds, but the comparison of the designs does not apply.');
  el('changed').hidden=fits;
  el('explained').hidden=!fits;
  if(!fits)return;
  const map=designMap(page,run.request), good=map.filter(row=>row.right), both=(a,b)=>page.choices[a].flatMap(x=>page.choices[b].map(y=>({[a]:x,[b]:y})));
  const lucky=good.filter(({unsafe})=>unsafe.length).length, rows=both('window_check','artifact_check'), columns=both('switch','restore');
  text('lesson',`With these faults, ${good.length} of ${map.length} designs show${good.length===1?'s':''} readers only whole, right releases.`+(!lucky?'':lucky===1?' 1 of them makes an unsafe choice. It only had luck, because no fault put that choice to the test.':
    ` ${lucky} of them make at least one unsafe choice. They only had luck, because no fault put those choices to the test.`));
  const name=part=>Object.entries(part).map(([key,value])=>`${DESIGNS[key][value]} (${value})`).join(' · ');
  table(el('map'),['Checks',...columns.map(name)],rows.map(row=>[name(row),...columns.map(column=>{
    const cell=map.find(({design})=>Object.entries({...row,...column}).every(([key,value])=>design[key]===value));
    return make('td',cell.right?'✓ only whole, right releases':cell.verdict.replace('Readers saw ','').replace(/\.$/,''),(cell.right?'exact':'changed')+(cell.chosen?' now':''));
  })]));
}
/* The prediction belongs to the run. The form may already hold another one. */
function open(record,predicted=''){
  const scenes=tell(record); // It may fail for an edited program. The last story stays then.
  if(!scenes.length)throw Error('The program tells nothing.');
  run=record;
  told=scenes;
  guess=predicted;
  text('shown',`${local&&!run.files?'Recorded story · ':''}Faults: ${list([...FAULTS,...BEYOND].filter(name=>run.request[name]===true))||'none'} · Design: ${Object.keys(DESIGNS).map(name=>run.request[name]).join(', ')}`);
  Object.assign(el('step'),{max:told.length,disabled:false});
  el('scene').hidden=false;
  result();
  if(!picked)el('file').value='project/release.py';
  source();
  show(0);
}

/* Crash map */
const LOOKS={none:['○','nothing is released yet'],whole:['●','one whole release'],late:['◐','whole tables, but the pointer does not name their release yet'],wrong:['✗','a part of a release, a mixture, a table that is cut off, or tables that fit no release']};
const LATE='The tables are whole, but the pointer does not name their release yet.';
const NAMES={nothing:'none','window 1':'W1','window 2':'W2','a mixture of two releases':'mix','something else':'other','a changed artifact':'changed'};
const release=({release:number})=>number===null?'no release number':'release '+number;
function look({killed,successor},group){
  const same=other=>other.view===killed.view&&other.release===killed.release;
  // The first kill of a command comes before its first change, so it shows the state before the command.
  return killed.wrong?'wrong':killed.view==='nothing'?'none':same(group.cells[0].killed)||same(successor)?'whole':'late';
}
function choose(button,group,cell,kind){
  for(const other of document.querySelectorAll('button.cell'))other.setAttribute('aria-pressed',other===button);
  for(const other of button.closest('.lane').querySelectorAll('button.cell'))other.tabIndex=other===button?0:-1;
  const rows=make('table'), {killed,successor,repeated,left}=cell;
  table(rows,['After','Readers see','Pointer'],[['the kill',killed],['the successor',successor],['another repeat',repeated]].map(([moment,seen])=>
    [moment,make('td',(seen.wrong?'✗ ':seen.view==='nothing'?'○ ':seen===killed&&kind==='late'?'◐ ':'✓ ')+seen.told,seen.wrong?'bad':''),release(seen)]));
  el('kill').replaceChildren(make('strong',`${button.closest('.lane').dataset.name}, ${group.title}`),make('p',`Killed ${cell.place}.`),rows,
    ...(kind==='late'?[make('p',LATE)]:[]),
    make('p',left.length?'Left behind by the kill: '+left.join(', ')+'.':'The kill left no other file behind.'),
    ...(group.damaged&&killed.wrong?[make('p','Somebody had changed the served artifact before this command. The kill did not cause what readers saw.')]:[]));
  el('kept').scrollTop=0;
}
/* The details may have grown over the cell that was clicked. */
function uncover(button){
  const covered=button.getBoundingClientRect().bottom+8-el('kept').getBoundingClientRect().top;
  if(covered>0)scrollBy(0,covered);
}
function lanes(){
  el('legend').replaceChildren(...Object.entries(LOOKS).map(([kind,[symbol,meaning]])=>{
    const item=make('li');
    item.append(make('span',symbol,'cell '+kind),meaning);
    return item;
  }),make('li','Dashed border: killed in the middle of a write'),make('li','W1, W2: window 1, window 2 · r1: release 1'));
  let first=null;
  el('lanes').replaceChildren(...['pointer','copy'].map(name=>{
    const lane=make('div','','lane'), groups=crashMap(page,name), all=groups.flatMap(group=>group.cells.map(cell=>({group,cell,kind:look(cell,group)})));
    const count=(kind,damaged=false)=>all.filter(entry=>entry.kind===kind&&entry.group.damaged===damaged).length, healed=all.every(({cell})=>!cell.successor.wrong&&!cell.repeated.wrong);
    const parts=all.filter(({cell,group})=>cell.killed.part&&!group.damaged).length, cuts=all.filter(({cell})=>cell.killed.cut).length, mixed=count('wrong')-parts-cuts;
    lane.dataset.name={pointer:'One pointer',copy:'Copied tables'}[name];
    lane.setAttribute('role','group');
    lane.setAttribute('aria-label','Kills with the switch '+name);
    lane.append(make('h3',`${lane.dataset.name} (${name})`),make('p',`${all.length} kills. ${count('wrong')?`After ${parts} of them, readers saw only a part of the first release. After ${mixed}, they saw a mixture of two releases. After ${cuts} others, one table was cut off in the middle.`:'None of them left readers with a mixture.'}${count('late')?` After ${count('late')}, the tables were whole, but the pointer did not name their release yet.`:''}${healed?' The successor always finished the command, and readers then saw one whole release.':''}`));
    for(const group of groups){
      const cells=make('div','','cells');
      cells.append(...group.cells.map(cell=>{
        const kind=look(cell,group), {killed}=cell, button=make('button','',`cell ${kind} ${cell.kind}`);
        button.type='button';
        button.append(make('span',LOOKS[kind][0]),make('span',killed.part?'part':killed.cut?'cut':NAMES[killed.view]??'other'),make('span',killed.release===null?'–':'r'+killed.release));
        button.title=`Killed ${cell.place}. Readers see ${killed.told}, ${release(killed)}.${kind==='late'?' '+LATE:''}`;
        button.setAttribute('aria-label',`${group.title}. ${button.title}`);
        button.setAttribute('aria-pressed','false');
        button.tabIndex=-1;
        const chosen=()=>choose(button,group,cell,kind);
        button.onclick=()=>{chosen();uncover(button);};
        if(kind==='wrong'&&!killed.part&&!killed.cut&&!group.damaged)first??=chosen;
        return button;
      }));
      lane.append(make('h4',group.title),cells);
      if(group.damaged&&group.cells.some(({killed})=>killed.wrong))lane.append(make('p','Here ✗ was there before the kill: somebody had changed the served artifact, and this command repairs it.'));
    }
    if(!groups.some(({damaged})=>damaged))lane.append(make('p','The record has no repair for this switch.'));
    lane.querySelector('.cell').tabIndex=0;
    return lane;
  }));
  for(const lane of el('lanes').children)lane.onkeydown=event=>{
    const all=[...lane.querySelectorAll('button.cell')], here=all.indexOf(event.target);
    const target={ArrowRight:here+1,ArrowLeft:here-1,Home:0,End:all.length-1}[event.key];
    if(target===undefined||here<0||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
    event.preventDefault();
    const next=all[Math.min(Math.max(0,target),all.length-1)];
    next.click();
    next.focus();
  };
  first?.();
}

/* Your own change */
async function judge(){
  const turn=++judging, {name,manifest,files}=approved, body=el('edited').value, tables={...files,[EDITED]:body};
  delete tables[MANIFEST];
  const beside=el('fitting').checked?canonical(await describe(manifest.window,tables)):files[MANIFEST];
  const now={...tables,[MANIFEST]:beside}, ledger=files[MANIFEST];
  const [own,ledgers,digests]=await Promise.all([ownManifest({name,files:now}),approvedDigest({name,files:now,ledger}),
    Promise.all(Object.keys(files).map(async key=>[key,await digest(files[key]),await digest(now[key])]))]);
  if(turn!==judging)return; // A newer edit has its own answer.
  const same=body===files[EDITED];
  text('judged',same&&own.accepted&&ledgers.accepted?'Nothing has changed. Both checks accept the artifact.':
    own.accepted&&!ledgers.accepted?`own_manifest would release your change, because the manifest beside it fits. approved_digest names ${list(ledgers.changed)}.`:
      `Both checks refuse. The manifest beside the files is still the old one, so even own_manifest names ${list(own.changed)}. Tick the box above to write a fitting one.`);
  table(el('judges'),['Check','Decision','Reason'],[['own_manifest',own],['approved_digest',ledgers]].map(([check,{accepted,reason}])=>
    [check,make('td',accepted?'✓ accepts':'⊘ refuses',accepted&&!same?'bad':'good'),reason??(same?'Every byte is as before.':'The files fit the manifest beside them.')]));
  table(el('digests'),['File','Approved','Now'],digests.map(([key,before,after])=>
    [key,Object.assign(make('td',short(before)+'…'),{title:before}),Object.assign(make('td',(before===after?'= ':'≠ ')+after),{className:before===after?'':'bad'})]));
}
async function prepare(){
  const safe=recorded(page,{...Object.fromEntries(FAULTS.map(name=>[name,false])),...page.safe});
  const {reader,pointer}=tell(safe).find(({reader:{view}})=>view==='window 2');
  approved=await artifact(pointer.window,reader.tables);
  if(approved.name!==pointer.digest)throw Error('The digest of this browser differs from the recorded one.');
  const start=rows=>{el('edited').value=rows;return judge();};
  el('edited').oninput=el('fitting').onchange=judge;
  el('undo').onclick=()=>{el('fitting').checked=false;return start(approved.files[EDITED]);};
  // The same change as in the story above, which also writes a fitting manifest.
  el('tamper').onclick=()=>{el('fitting').checked=true;return start(approved.files[EDITED].split('\n').map(line=>line&&JSON.parse(line).event_id==='D'?canonical({...JSON.parse(line),points:5}):line).join('\n'));};
  await start(approved.files[EDITED]);
}

/* Runs */
function source(){
  const name=el('file').value, rows=entries=>entries.map(entry=>JSON.stringify(entry)).join('\n');
  text('source',file(name)??(name==='log'?log||'No log is available. The local runner keeps the log of the last run until it stops.':
    !run?'Run once to see this.':name==='manifest'?JSON.stringify(run.attempt.manifest,null,2):rows(run.datasets[name]??[])));
}
el('file').onchange=()=>{picked=true;source();};
async function api(path,body){
  const response=await fetch('/api/release'+path,body&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).catch(()=>{throw Error('The local runner does not answer.');});
  if(response.status===404&&!path)return null; // This server does not offer the exercise.
  const data=await response.json().catch(()=>({error:'The local runner gave no readable answer.'}));
  if(!response.ok||data.error)throw Error(data.error||'The local runner failed.');
  return data;
}
/* Say why the last run published nothing. After a restart of the runner only its history knows, without the log. */
function failure({last,runs}){
  const attempt=last?.attempt??runs?.[0];
  log=last?.attempt.log||'';
  return !attempt||attempt.manifest.status==='succeeded'?'':[attempt.reason||(
    attempt.manifest.status==='timed_out'?'The run exceeded its time limit.':'The run was cancelled.'),cause(log)].join(' ').trim();
}
function finished(project){
  const failed=failure(project);
  if(failed)throw Error(failed);
  return published(project);
}
/* The old story stays usable during a local run, so the sign of the run has a place of its own. */
function wait(active){
  busy=active;
  // A disabled button would drop the focus.
  for(const button of [el('run'),...el('more').querySelectorAll('button')])button.setAttribute('aria-disabled',active);
  text('run',active&&local?'Running…':'Run');
  text('running',run?'A run is active. Everything below is from the run before it.':'A run is active.');
  el('running').hidden=!active||!local;
}
async function present(note,result,predicted){
  const from=document.activeElement;
  wait(true);
  text('told',note);
  try{
    open(await result(),predicted);
    // Do not pull away a visitor who has gone on to another part of the page.
    if([from,document.body].includes(document.activeElement)||el('story').contains(document.activeElement)){
      el('story').scrollIntoView({block:'nearest'});
      el('step').focus({preventScroll:true});
    }
  }catch(error){text('told','There is no new result. '+error.message);source();}
  finally{wait(false);}
}
el('controls').onsubmit=event=>{
  event.preventDefault();
  if(busy)return;
  const {elements}=el('controls'), request=Object.fromEntries(CHOICES.map(name=>[name,elements[name].type==='checkbox'?elements[name].checked:elements[name].value]));
  present(local?'The program is running in a new container.':'',async()=>
    local?finished((await api('/run',{project:'rewards-release',cancel_after_rows:0,...request})).project):recorded(page,request),elements.prediction.value);
};
for(const button of el('more').querySelectorAll('button'))button.onclick=()=>{
  if(!busy)present('',async()=>recordedStories(page).find(({request})=>request[button.dataset.fault]));
};
/* A reload does not stop a run. Wait for its end, then show what it published. */
async function resumed(){
  while((await api('/progress')).active)await new Promise(resolve=>setTimeout(resolve,500));
  return finished((await api('')).projects[0]);
}

async function start(){
  page=await(await fetch('./release.json')).json();
  const {evidence,checks,sources,choices}=page, date=evidence.generated_utc.slice(0,10), {dependencies:{python,machine},limits}=evidence.designs[0].attempt.manifest;
  text('recorded',`Recorded on ${date} on a local Docker engine · Python ${python} · ${machine} · ${limits.memory_mb} MB and ${limits.cpu_percent/100} CPU for each design`);
  el('checklist').replaceChildren(...Object.values(checks).map(label=>make('li','✓ '+label)));
  for(const [name,values] of Object.entries(choices))el('controls').elements[name].replaceChildren(...values.map(value=>new Option(`${DESIGNS[name][value]} (${value})`,value)));
  lanes();
  prepare().catch(error=>text('judged','The digests cannot be computed here. '+(globalThis.crypto?.subtle?error.message:'The browser needs https or localhost for that.')));
  // Only a server without this API means a recorded page. Any other failure must stay visible.
  const state=location.hostname==='127.0.0.1'&&location.pathname==='/release.html'?await api(''):null;
  local=state!==null;
  text('mode',local?'Local runner · every run starts a real container':'Recorded runs · this page replays captured results and starts no container');
  el('file').replaceChildren(...Object.keys(sources).map(name=>new Option(name,name)),
    ...Object.entries({timeline:'Events of this run',seen:'What readers found',manifest:'Run manifest',...(local&&{log:'Program log'})}).map(([value,label])=>new Option(label,value)));
  source();
  for(const button of [el('run'),...el('more').querySelectorAll('button')])button.disabled=false;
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
  const failed=failure(project);
  source();
  if(project.current||project.errors.snapshot)try{open(published(project));}
  catch(error){text('told','The last local result cannot be shown. '+error.message);return;}
  // The form holds the values of the failed run, and the story is older.
  if(failed)text('told',`There is no new result. ${failed}${run?' The story is from the run before it.':''}`);
}
start().catch(error=>{
  text('mode',page?'The local runner is unavailable. '+error.message:'The recorded runs are unavailable.');
  text('told','Nothing can be run.');
});
