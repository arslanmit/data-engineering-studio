/* Turn one release run into scenes and sentences. Nothing here touches the document, so Node can test it.
   What the readers saw was named by the host. This file never judges tables itself. */
export const FAULTS=['missing_loads','changed_artifact','crash'];
/* Two more faults, which no combination has. */
export const BEYOND=['changed_load','changed_previous'];
export const DESIGNS={
  window_check:{source_note:'Compare every load with the note',last_load:'Ask only for the last load'},
  artifact_check:{approved_digest:'Compare with the ledger',own_manifest:'Believe the manifest beside it'},
  switch:{pointer:'Replace one pointer',copy:'Copy one table after another'},
  restore:{kept_artifact:'Point to the kept artifact',repeat_build:'Build the old window again'},
};
export const TASKS=['close','build','package','approve','publish'];
export const list=names=>names.length<2?names.join():names.slice(0,-1).join(', ')+' and '+names.at(-1);
export const short=name=>String(name).slice(0,12);
const REFUSED=3, KILLED=[-9,-25], NOTHING='nothing', MIXTURE='a mixture of two releases', OTHER='something else';
/* The names that release/reconcile.py gives to contents that no reader should see. */
const WRONG={'incomplete window 2':'window 2 with gaps','a changed artifact':'changed points',
  'a mixture of two releases':'a mixture of two releases','something else':'something that fits no release'};
const noun=view=>WRONG[view]??String(view);
/* The tables may be whole while the pointer is wrong. The host has named the reason, and this gives it words. */
function unfit({view,misfit},{release,window}){
  if(!misfit||view in WRONG)return '';
  if((release??null)===null)return view===NOTHING?'A command reported success, but no pointer names a release':`No pointer names the tables of ${view}`;
  // An edited program may name the window in any way.
  return `The pointer names ${typeof window==='number'?`window ${window}`:window?`window ${JSON.stringify(window)}`:'no window'}, but `+(misfit==='window'?`the tables are those of ${view}`:
    misfit==='manifest'?'the manifest of its artifact does not describe the tables':'it is not the one that the command should leave');
}
/* A restore must take the window away that readers saw before it. */
const withdrawn=seen=>seen[seen.findIndex(({command})=>command==='restore')-1]?.window;
const stays=({command,status,view},window)=>command==='restore'&&status===0&&view===`window ${window}`;
const upper=text=>text[0].toUpperCase()+text.slice(1);
const span=loads=>{ // [5,6,7,9] reads "loads 5 to 7 and 9"
  const parts=[];
  for(const load of loads){
    const last=parts.at(-1);
    if(last&&last[1]===load-1)last[1]=load;else parts.push([load,load]);
  }
  return (loads.length===1?'load ':'loads ')+list(parts.flatMap(([from,to])=>to-from<2?(to>from?[from,to]:[from]):[`${from} to ${to}`]).map(String));
};

/* Runs */

const unpack=({rows},entries)=>entries.map(([number,,step])=>({...(step===undefined?{}:{step}),...rows[number]}));
const summarize=({views},{views:seen,wrong_steps,restored,misfits},steps)=>({wrong_steps,restored,steps:steps.map(
  ({step,phase,command,status,release},index)=>({step,phase,command,status,release,view:views[seen[index]],misfit:misfits[step]??null}))});
/* Find one of the 128 recorded combinations. It has the shape of a run that published() returns. */
export function recorded(page,request){
  const {evidence,cases,summaries,notes,pages}=page, names=Object.keys(DESIGNS);
  const number=evidence.designs.findIndex(({request:r})=>names.every(name=>r[name]===request[name]));
  const case_=cases.findIndex(faults=>FAULTS.every(name=>faults[name]===request[name])), run=evidence.designs[number];
  const mine=entries=>unpack(evidence,entries.filter(([,found])=>found===case_+1)), seen=mine(run.datasets.seen), known=new Set(seen.map(({content})=>content));
  const chosen=Object.fromEntries([...FAULTS,...names].map(name=>[name,request[name]]));
  return {request:chosen,attempt:run.attempt,notes,pages,summary:summarize(page,summaries.designs[number][case_],seen),
    datasets:{timeline:mine(run.datasets.timeline),seen,contents:unpack(evidence,run.datasets.contents).filter(({content})=>known.has(content))}};
}
/* The recorded stories that no combination shows: all faults, a cut load, and a changed previous artifact. */
export const recordedStories=page=>page.evidence.stories.map(({request,attempt,datasets},index)=>{
  const [timeline,seen,contents]=['timeline','seen','contents'].map(name=>unpack(page.evidence,datasets[name]));
  return {request:{...page.safe,...Object.fromEntries(FAULTS.map(name=>[name,false])),...request},attempt,notes:page.notes,pages:page.pages,
    summary:summarize(page,page.summaries.stories[index],seen),datasets:{timeline,seen,contents}};
});
const read=text=>text.split('\n').filter(line=>line.trim()).map(line=>JSON.parse(line));
/* Take a project from the local runner. An edited project may publish anything. */
export function published({current,errors}){
  if(!current)throw Error(errors?.snapshot||'Nothing is published yet.');
  if(!current.summary||!Array.isArray(current.datasets.timeline))throw Error(errors?.snapshot||'This program publishes something else.');
  const {manifest,summary:{files,...summary},datasets}=current, request=manifest.parameters;
  if((request.mode??'story')!=='story')throw Error('This page tells only runs with the mode "story".');
  let notes, pages;
  try{[notes,pages]=['windows','raw_pages'].map(name=>read(files[`input/${name}.jsonl`]));}catch{throw Error('The notes or the pages of the source cannot be read.');}
  if(!notes.every(note=>Array.isArray(note?.loads)))throw Error('The notes or the pages of the source cannot be read.');
  return {request,attempt:{manifest},notes,pages,summary,datasets,files};
}
/* The explanations fit the original project. Compare a run with a recorded one. */
export const original=({attempt:{manifest:run}},{attempt:{manifest:told}})=>run.code.digest===told.code.digest&&run.input.digest===told.input.digest;
/* Name the other parameters of a run that differ from the recorded combinations. */
export const beyond=({request},{attempt:{manifest:{parameters}}})=>BEYOND.filter(name=>(request[name]??false)!==parameters[name]);

/* Scenes */

function tablesOf(contents,content){
  const found={};
  for(const {table,row} of contents.filter(entry=>entry.content===content)){
    found[table]??=[];
    if(row!==null)found[table].push(row);
  }
  return found;
}
/* The timeline belongs to steps. What the source or somebody does after a command has the number of that command.
   The program may say anything in its own words, so nobody listens to them. */
function eventsOf(timeline,step){
  const here=timeline.filter(entry=>entry.step===step&&entry.actor!=='release'), outside=({actor})=>['source','somebody'].includes(actor);
  return {command:here.filter(entry=>!outside(entry)),after:here.filter(outside)};
}

export function tell(run){
  const {request,notes,summary}=run, {seen,contents=[],timeline=[]}=run.datasets, scenes=[];
  const arrived=new Set(), cut=new Set(), closed=new Set(), artifacts=new Map(), ledger=new Map();
  const tasks=Object.fromEntries(notes.map(({window})=>[window,Object.fromEntries(TASKS.map(task=>[task,'waiting']))]));
  let restore='waiting', pointer=null, reader={view:NOTHING,wrong:false,content:null,files:{},tables:{},problem:null}, killed=false;
  const loadsOf=window=>notes.find(note=>note.window===window)?.loads.map(({load})=>load)??[];
  const missing=window=>loadsOf(window).filter(load=>!arrived.has(load));
  const known=name=>artifacts.get(name)??artifacts.set(name,{digest:name,short:short(name),window:null,loads:[],damaged:new Set(),change:null}).get(name);

  function mark(window,task,state){
    const row=tasks[window];
    if(row)row[task]=state==='done'&&['done','repeated','killed'].includes(row[task])?'repeated':state;
  }
  function scene(kind,steps,title,sentences,more={}){
    scenes.push({kind,steps,title,told:sentences.filter(Boolean).join(' '),phase:null,command:null,status:null,reason:null,...more,
      loads:notes.flatMap(({window,loads})=>loads.map(({load,sha256})=>({load,window,sha256,short:short(sha256),closed:closed.has(window),
        state:cut.has(load)?'changed':arrived.has(load)?'arrived':closed.has(window)?'missing':'waiting'}))),
      artifacts:[...artifacts.values()].map(({damaged,...rest})=>({...rest,changed:[...damaged].sort(),approved:ledger.has(rest.digest),
        current:pointer?.short===rest.short})),
      ledger:[...ledger.values()].map(entry=>({...entry})),pointer:pointer&&{...pointer},reader,
      tasks:notes.map(({window})=>({window,...tasks[window]})),restore});
  }

  /* Follow the announced changes of the file system instead of the words of the program. */
  function follow(events,window){
    const found={changes:0,made:[],repaired:[],noted:[],last:null,packaged:false};
    for(const {event,change,paths} of events){
      if(event!=='change'||!Array.isArray(paths))continue;
      found.changes++;
      const path=String(paths.at(-1)??''), [place,name='',file]=path.split('/'), gone=['remove','rmdir'].includes(change);
      found.last=path;
      if(gone&&place==='artifacts'){ // Taking a file away repairs nothing.
        if(!file)artifacts.delete(name);
        else if(/\.jsonl$|^manifest\.json$/.test(file))artifacts.get(name)?.damaged.add(file);
      }else if(place==='artifacts'&&name){
        found.packaged=true;
        if(!artifacts.has(name)){
          Object.assign(known(name),{window,loads:[...arrived].sort((a,b)=>a-b)});
          found.made.push(name);
        }else if(known(name).damaged.delete(file)&&!known(name).damaged.size){
          known(name).change=null;
          found.repaired.push(name);
        }
      }
      if(place==='approved'&&name){
        const digest=name.replace(/\.json$/,'');
        if(gone){ledger.delete(digest);continue;}
        if(!ledger.has(digest))found.noted.push(digest);
        ledger.set(digest,{digest,short:short(digest),window:artifacts.get(digest)?.window??window});
      }
    }
    return found;
  }

  function outside(events){
    const source=events.filter(({actor})=>actor==='source');
    if(source.length){
      const came=source.filter(({event})=>event==='arrived').flatMap(({loads})=>loads??[]), shut=source.filter(({event})=>event==='closed').map(({window})=>window);
      // The source closes window 1 without a word about its loads, because they are all there.
      const quiet=came.length?[]:shut.flatMap(loadsOf), windows=notes.filter(({loads})=>loads.some(({load})=>came.includes(load)||quiet.includes(load))).map(({window})=>window);
      const again=came.some(load=>arrived.has(load));
      for(const load of [...came,...quiet]){arrived.add(load);cut.delete(load);}
      for(const window of shut)closed.add(window);
      for(const window of windows)for(const task of TASKS)tasks[window][task]='waiting'; // New loads mean a new try.
      const loads=[...came,...quiet].sort((a,b)=>a-b), gaps=shut.flatMap(missing), damaged=request.changed_load&&source[0].phase==='window_2_early';
      scene('source',[],shut.length?`The source closes window ${list(shut.map(String))}`:again?'The loads arrive again':'The late loads arrive',[
        loads.length?`${upper(span(loads))} ${loads.length>1?'have':'has'} arrived.`:'No load has arrived.',
        shut.length&&`The note of the source names ${span(shut.flatMap(loadsOf))} with the SHA-256 of each page.`,
        gaps.length?`${upper(span(gaps))} ${gaps.length>1?'are':'is'} still missing.`:damaged?'One of the pages was cut off on its way.':
          !shut.length&&windows.every(window=>closed.has(window)&&!missing(window).length)&&'Now every load of the note is here.'],{phase:source[0].phase??null});
    }
    for(const {event,artifact,file,award,points,kind,phase=null} of events.filter(({actor})=>actor==='somebody')){
      if(event!=='changed'||!artifact)continue;
      const entry=known(artifact), fitting=kind==='fitting';
      for(const name of fitting?[file,'manifest.json']:[file])entry.damaged.add(String(name));
      entry.change={file:String(file),award:award??null,points:points??null,fitting};
      scene('change',[],entry.window?`Somebody changes the artifact of window ${entry.window}`:'Somebody changes an artifact',[
        fitting?`Award ${award} now has ${points} points in the artifact ${entry.short}, and a fitting manifest lies beside it.`:`${upper(String(file))} of the artifact ${entry.short} has changed.`,
        ledger.has(artifact)&&file!=='ledger'&&'The ledger still holds the manifest that was approved.'],{phase});
    }
  }

  const still=()=>reader.wrong?`Readers still see ${reader.after}.`:reader.view===NOTHING?'Readers still see nothing.':`Readers keep ${reader.view}.`;
  /* Say what readers see after a switch, and why this design let it happen. Other programs get no reason. */
  function sight(command,window,before){
    if(reader.misfit)return reader.misfit+'.';
    const same=reader.view===before.view;
    if(reader.stays)return `Readers ${same?'still ':''}see ${reader.view}${request.restore==='repeat_build'?', because the build ran in a warehouse that still holds the later rows':
      (same?'':' again')+', although it was withdrawn'}.`;
    if(!reader.wrong)return reader.view===NOTHING?'Readers see nothing.':`Readers see the whole ${reader.view}.`;
    const {view}=reader, gaps=missing(window);
    if(command==='restore'){
      return before?.view!==view&&scenes.some(({reader:{view:old}})=>old===view)?`Readers see ${noun(view)} again, because the release before was already wrong.`:`Readers see ${noun(view)}.`;
    }
    if(view===before.view&&before.wrong)return `Readers still see ${noun(view)}.`;
    if(view==='incomplete window 2'&&request.window_check==='last_load'&&gaps.length)return `Readers see window 2 with gaps, because last_load asked only for ${span(loadsOf(window).slice(-1))} and never for ${span(gaps)}.`;
    if(view==='a changed artifact'&&request.artifact_check==='own_manifest')return 'Readers see changed points, because own_manifest compares the files only with the manifest beside them, and somebody changed both.';
    if(view==='a mixture of two releases'&&request.switch==='copy')return 'Readers see a mixture of two releases, because copy replaces one table after another.';
    return `Readers see ${noun(view)}${reader.problem?', because the pointer cannot be read':''}.`;
  }

  outside(timeline.filter(entry=>entry.step===0||entry.step===undefined));
  const bad=withdrawn(seen);
  let merged=null;
  seen.forEach((look,index)=>{
    const {step,status}=look, command=String(look.command??'command'), phase=String(look.phase??''), {command:events,after}=eventsOf(timeline,step);
    const view=summary.steps[index].view, stuck=stays(summary.steps[index],bad), misfit=stuck?'':unfit(summary.steps[index],look), before=reader, old=pointer;
    const window=Number(/window_(\d+)/.exec(phase)?.[1]??NaN);
    const back=command==='restore';
    pointer=look.release===null||look.release===undefined?null:{release:look.release,window:look.window??null,digest:look.digest??null,
      short:look.digest?short(look.digest):null,previous:look.previous?{...look.previous,short:short(look.previous.digest)}:null,withdrew:look.withdrew??null};
    reader={view,wrong:stuck||summary.wrong_steps.includes(step),stays:stuck,misfit,
      after:stuck?`${view}, although it was withdrawn`:misfit&&view!==NOTHING?`${view}, but the pointer does not fit`:noun(view),content:look.content,files:look.files??{},
      tables:look.content===before.content?before.tables:tablesOf(contents,look.content),problem:look.problem??null};
    const done=follow(events,back?old?.previous?.window??null:Number.isNaN(window)?null:window), dead=KILLED.includes(status);
    const refusals=status===REFUSED?events.filter(({event})=>event==='refused'):[], reason=refusals.map(entry=>String(entry.reason)).join(' ')||null;
    // The names are for programs, and the text is for people. Only a record without names needs its text.
    const names=refusals.length&&refusals.every(entry=>Array.isArray(entry.names))?refusals.flatMap(entry=>entry.names):null;
    const files=names?.filter(name=>typeof name==='string'&&!['ledger','pointer'].includes(name));
    const same=(reader.content===before.content||before.content===null&&view===NOTHING)&&pointer?.release===old?.release, quiet=status===0&&same&&!done.changes;
    const state=status===0?'done':status===REFUSED?'refused':dead?'killed':'failed';
    const says=reason?`The program refuses: “${reason}”`:status===REFUSED?'The program refuses and gives no reason.':
      dead?`The process was killed${done.last?` just before it could change ${done.last}`:''}.`:`The command ended with status ${status} and without a refusal. The program log may say why.`;
    // A command may report success and do nothing. Only a repeat should.
    const again=quiet&&phase.endsWith('_again'), idle=quiet&&!again;
    const mine=entry=>entry.window===window, [made]=[...done.made,...done.repaired], broken=[...artifacts.values()].find(entry=>mine(entry)&&entry.damaged.size);
    const reached=status!==0?done.packaged?3:0:broken?2:(made?ledger.has(made):[...ledger.values()].some(mine))?4:made||[...artifacts.values()].some(mine)?3:0;

    if(idle&&(command==='prepare'||command==='publish'||back)){
      // Nothing has happened, so no task is done.
    }else if(command==='prepare'){
      TASKS.slice(0,reached).forEach(task=>mark(window,task,'done'));
      if(reached<4&&state!=='done')mark(window,TASKS[reached],state);
      if(reached===4&&tasks[window]?.publish==='refused')tasks[window].publish='waiting';
      // A named load that has arrived holds other bytes. The others are missing.
      for(const load of names?.filter(name=>arrived.has(name))??/Changed loads: ([\d, ]+)/.exec(reason??'')?.[1].match(/\d+/g)??[])cut.add(Number(load));
    }else if(command==='publish'){
      if(!again||tasks[window]?.publish!=='waiting')mark(window,'publish',state); // Nobody can repeat what never happened.
    }
    else if(back){
      if(state==='done'&&!quiet&&request.restore==='repeat_build')for(const task of ['build','package','approve'])mark(old?.previous?.window,task,'done');
      if(!again||restore!=='waiting')restore=state==='done'&&['done','repeated','killed'].includes(restore)?'repeated':state;
    }

    if(command==='publish'||back){
      const refused=back?artifacts.get((phase.endsWith('_again')&&(old?.withdrew??null)!==null?old:old?.previous)?.short):[...artifacts.values()].findLast(entry=>entry.window===window);
      for(const file of files??[])refused?.damaged.add(file);
    }
    const more={phase,command,status,reason}, name=Number.isNaN(window)?'The window':`Window ${window}`;
    if(again){
      if(merged===phase&&scenes.at(-1).phase===phase){ // Both commands of a repeated release share one scene.
        const {steps}=scenes.pop();
        scene('repeat',[...steps,step],'A repeat changes nothing',['The scheduler repeats commands that had already finished.','No file changes.',still()],more);
      }else scene('repeat',[step],'A repeat changes nothing',['The scheduler repeats a command that had already finished.','No file changes.',still()],more);
      merged=phase;
    }else if(idle&&(command==='prepare'||command==='publish'||back)){
      scene('command',[step],'The command changes nothing',['The command reports success, but it changed no file.',
        reader.stays||reader.misfit&&view!==NOTHING?sight(command,window,before):still()],more);
    }else if(command==='prepare'){
      const gaps=missing(window), last=span(loadsOf(window).slice(-1));
      if(state==='done')scene('command',[step],broken?'The artifact is still damaged':done.repaired.length?'The artifact is packaged again':reached<4?`${name} is packaged, but not approved`:`${name} is packaged and approved`,[
        gaps.length?request.window_check==='last_load'?`The check last_load asks only for ${last}, so nobody notices that ${span(gaps)} ${gaps.length>1?'are':'is'} missing.`:`The command accepts the window, although ${span(gaps)} ${gaps.length>1?'are':'is'} missing.`:
          loadsOf(window).length>0&&'All loads of the note have arrived.',
        broken?`The files ${list([...broken.damaged].sort())} of the artifact ${broken.short} are not the approved ones.`:done.repaired.length?`The artifact ${short(made)} is written again, so the change is gone.`:
          made?`The tables become the artifact ${short(made)}${done.noted.includes(made)?', and the ledger notes its manifest':reached<4?', but the ledger does not note its manifest':''}.`:'No new artifact was needed.',
        reader.wrong&&still()],more);
      else scene('command',[step],state==='refused'?`${name} is refused`:state==='killed'?'The process dies while it packages':'The command fails',[says,
        state==='refused'&&!done.packaged&&'Nothing is packaged.',still()],more);
    }else if(command==='publish'||back){
      const number=pointer?.release, whole=!reader.wrong;
      if(state==='done')scene('command',[step],!pointer?'The command releases nothing':reader.misfit?'The pointer does not fit':back?whole?`Release ${number} brings ${view} back`:`Release ${number} does not bring the old window back`:
        !whole?`Readers get ${noun(view)}`:killed?'The successor finishes the release':`Readers get release ${number}`,[
        killed&&!back&&'The scheduler starts the killed command again.',
        pointer?back&&request.restore==='repeat_build'?`The old window is built again, and the pointer names the result as ${pointer.window===null?'':`window ${pointer.window} in `}release ${number}.`:
          `The pointer now names release ${number} with the ${back?'kept ':''}artifact ${pointer.short??'of no name'}${pointer.window===null?'':` of window ${pointer.window}`}.`:'There is no pointer.',
        back&&whole&&scenes.some(({reader:{content}},at)=>content===reader.content&&at<scenes.length-1)?`Readers see the whole ${view} again, byte for byte.`:sight(command,window,before)],more);
      else scene('command',[step],state==='refused'?back?'The restore is refused':(files?files.length:[...artifacts.values()].some(({damaged})=>damaged.size))?'The changed artifact is refused':'The release is refused':
        state==='killed'?'The process dies in the middle of the switch':'The command fails',[says,same?still():sight(command,window,before)],more);
      killed=dead||killed&&state!=='done';
    }else scene('command',[step],state==='done'?`The command ${command} ends`:state==='refused'?`The command ${command} is refused`:`The command ${command} fails`,[
      state==='done'?'The program performed a command that this page does not know.':says,same?still():sight(command,window,before)],more);
    outside(after);
  });
  return scenes;
}

/* One sentence about everything that readers saw. */
export function verdict({request,summary:{steps,wrong_steps,restored},datasets:{seen}}){
  const bad=withdrawn(seen), misfits=steps.map((step,index)=>stays(step,bad)?'':unfit(step,seen[index]));
  const odd=[...new Set(misfits.filter(Boolean))].map(text=>text+'.').join(' '), last=steps.findLast(({command})=>command==='restore');
  const found=[...new Set(steps.filter((step,index)=>!misfits[index]&&(wrong_steps.includes(step.step)||stays(step,bad))).map(step=>stays(step,bad)?`${step.view} although it was withdrawn`:noun(step.view)))];
  if(found.length||odd)return ['✗',found.length&&`Readers saw ${list(found)}.`,odd].filter(Boolean).join(' ');
  const views=steps.map(({view})=>view), never=['window 1','window 2'].filter(view=>!views.includes(view));
  if(never.length)return `✗ Readers never saw ${list(never)}.`;
  const refused=request.changed_previous&&last?.status===REFUSED, order=views.filter((view,index)=>view!==views[index-1]&&(index||view!==NOTHING));
  if((restored||refused)&&order.join()!==['window 1','window 2',...(restored?['window 1']:[])].join())return `✗ Readers saw only whole windows, but in another order: ${order.join(', ')}.`;
  if(restored)return '✓ Readers saw only whole windows: window 1, then window 2, and window 1 again after the restore.';
  if(refused)return '✓ Readers saw only whole windows, and the program refused to go back to the changed artifact.';
  return `✗ Readers saw only whole windows, but ${last?'the restore did not bring window 1 back':'nobody went back to window 1'}.`;
}

/* All 16 designs under the same faults, in the recorded order. */
export function designMap(page,chosen){
  return page.evidence.designs.map(({request})=>{
    const design=Object.fromEntries(Object.keys(DESIGNS).map(name=>[name,request[name]])), told=verdict(recorded(page,{...chosen,...design}));
    return {design,right:told.startsWith('✓'),verdict:told,unsafe:Object.keys(DESIGNS).filter(name=>design[name]!==page.safe[name]),
      chosen:Object.keys(DESIGNS).every(name=>design[name]===chosen[name])};
  });
}

/* Crash map */

const PHASES={window_1:'Release window 1',window_2:'Release window 2',repair:'Repair the served artifact',restore:'Go back to window 1',
  after_restore:'Release window 2 again',withdraw_4:'Withdraw release 4',withdraw_5:'Withdraw release 5'};
const VERBS={open:'write',rename:'rename to',mkdir:'create',remove:'delete',rmdir:'delete'};
/* One group for each command, and in it one cell for each kill. */
export function crashMap(page,name){
  const index=page.evidence.maps.findIndex(({request})=>request.switch===name), groups=[];
  unpack(page.evidence,page.evidence.maps[index].datasets.crash_map).forEach((point,at)=>{
    const {phase,command,number,half,change,paths}=point, end=change==='end', target=String(paths.at(-1)??'');
    const [killed,successor,repeated]=['killed','successor','repeated'].map((moment,place)=>{
      const view=page.views[page.summaries.maps[index][at][place]];
      const {release}=point[moment], cut=moment==='killed'&&view===OTHER&&half!==null&&phase!=='repair';
      const part=(cut||view===MIXTURE)&&release===null; // Before the first release there is nothing to mix with.
      return {view,told:part?'only a part of the first release':cut?'a table that is cut off in the middle':noun(view),release,part,
        cut:cut&&!part,wrong:!page.whole.includes(view)};
    });
    let group=groups.find(entry=>entry.phase===phase&&entry.command===command);
    if(!group)groups.push(group={phase,command,title:`${PHASES[phase]??phase}: ${command}`,damaged:phase==='repair',cells:[]});
    const place=end?'at the very end':half===null?`before change ${number}: ${VERBS[change]??change} ${target}`:`in the middle of change ${number}: ${VERBS[change]??change} ${target}`;
    group.cells.push({number,kind:end?'end':half===null?'before':'half',half,change,paths,place,killed,successor,repeated,left:point.left,
      told:`A kill ${place}. Readers see ${killed.told}. After the successor they see ${successor.told}.`});
  });
  return groups;
}
