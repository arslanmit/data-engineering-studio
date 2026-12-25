// Check what the release page says about every recorded choice, and that its digests are those of the program.
// The site build names what readers saw, so these tests ask it for its data. They need Python, but no container.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import test from 'node:test';
import {fileURLToPath} from 'node:url';
import {FAULTS,DESIGNS,TASKS,tell,verdict,recorded,recordedStories,published,original,beyond,designMap,crashMap} from '../site/release-story.js';
import {TABLES,MANIFEST,canonical,digest,describe,artifact,ownManifest,approvedDigest} from '../site/release-digest.js';

const root=fileURLToPath(new URL('..',import.meta.url)), local=root+'.venv/bin/python';
const python=(code,input='')=>JSON.parse(execFileSync(existsSync(local)?local:'python',['-c',code],{cwd:root,input,encoding:'utf8',maxBuffer:2**26}));
const page=python('import json\nfrom scripts.build_site import release_page\nprint(json.dumps(release_page()))');
const flags=[false,true], all=Object.fromEntries(FAULTS.map(name=>[name,true])), calm=Object.fromEntries(FAULTS.map(name=>[name,false]));
const choices=Object.entries(DESIGNS).reduce((found,[name,options])=>found.flatMap(entry=>Object.keys(options).map(value=>({...entry,[name]:value}))),
  flags.flatMap(a=>flags.flatMap(b=>flags.map(c=>({missing_loads:a,changed_artifact:b,crash:c})))));
const STATES=['waiting','done','refused','killed','repeated'], ODD=/undefined|NaN|null|\[object|  |\.\./;
const find=(scenes,step)=>scenes.find(({steps})=>steps.includes(step));
const at=change=>tell(recorded(page,{...all,...page.safe,...change}));

function complete(run,name,states=STATES){
  const scenes=tell(run);
  assert.deepEqual(scenes.flatMap(({steps})=>steps),run.datasets.seen.map(({step})=>step),name+' leaves out a step');
  for(const scene of scenes){
    const said=scene.told.replace(/“[^”]*”/g,'').match(/[.!?](?= |$)/g)?.length??0;
    assert.ok(said>=1&&said<=3,`${name}: ${said} sentences in ${scene.told}`);
    assert.ok(scene.title.length>0&&scene.title.length<=60,`${name}: ${scene.title}`);
    assert.doesNotMatch(scene.title+scene.told,ODD,name);
    assert.equal(scene.loads.length,run.notes.flatMap(({loads})=>loads).length,name);
    assert.ok(scene.artifacts.every(({short})=>short.length===12),name);
    for(const row of scene.tasks)for(const task of TASKS)assert.ok(states.includes(row[task]),`${name}: ${task} is ${row[task]}`);
  }
  return scenes;
}

test('every recorded combination can be told, and its verdict fits what the readers saw',()=>{
  assert.equal(choices.length,128);
  const nouns={'incomplete window 2':'window 2 with gaps','a changed artifact':'changed points','a mixture of two releases':'a mixture of two releases'};
  for(const request of choices){
    const run=recorded(page,request), name=JSON.stringify(request), scenes=complete(run,name), told=verdict(run), {steps,restored,wrong_steps}=run.summary;
    assert.ok(run.datasets.seen.every(({content})=>content),name);
    const odd=[...new Set(steps.map(({view})=>view))].filter(view=>!page.whole.includes(view));
    assert.equal(told.startsWith('✓'),!odd.length&&restored,name+told);
    for(const [view,noun] of Object.entries(nouns))assert.equal(told.includes(noun),odd.includes(view),name+told);
    assert.equal(told.includes('although it was withdrawn'),!restored&&page.whole.includes(steps.at(-1).view),name+told);
    for(const {step,view,release} of steps){
      const scene=find(scenes,step);
      assert.equal(scene.reader.view,view,name);
      assert.equal(scene.pointer?.release??null,release,name);
      assert.equal(scene.reader.wrong,wrong_steps.includes(step)||!restored&&scene.command==='restore',name);
      if(scene.reader.wrong)assert.match(scene.told,/Readers (still )?see /,name);
    }
    // At the end, both windows are released, and every task has been performed.
    assert.ok(scenes.at(-1).tasks.every(row=>TASKS.every(task=>['done','repeated'].includes(row[task]))),name);
    assert.equal(scenes.at(-1).restore,'repeated',name);
    assert.ok(scenes.at(-1).loads.every(({state})=>state==='arrived'),name);
    assert.equal(scenes.some(({tasks})=>tasks.some(row=>row.publish==='killed')),request.crash,name);
    assert.equal(scenes.some(({kind})=>kind==='change'),request.changed_artifact,name);
    for(const scene of scenes.filter(({status})=>status===3))assert.ok(scene.told.includes(scene.reason),name);
  }
});

test('the safe design is told step by step',()=>{
  const scenes=at({});
  assert.deepEqual(scenes.map(({title})=>title),['The source closes window 1','Window 1 is packaged and approved','Readers get release 1',
    'A repeat changes nothing','The source closes window 2','Window 2 is refused','The late loads arrive','Window 2 is packaged and approved',
    'Somebody changes the artifact of window 2','The changed artifact is refused','The artifact is packaged again',
    'The process dies in the middle of the switch','The successor finishes the release','A repeat changes nothing',
    'Release 3 brings window 1 back','A repeat changes nothing']);
  assert.deepEqual(scenes[4].loads.map(({state})=>state),['arrived','arrived','arrived','arrived','missing','missing','missing','arrived']);
  assert.match(scenes[5].told,/“Window 2 is incomplete\. Missing loads: 5, 6, 7\. Changed loads: none\.” Nothing is packaged\. Readers keep window 1\.$/);
  assert.deepEqual(TASKS.map(task=>scenes[5].tasks[1][task]),['refused','waiting','waiting','waiting','waiting']);
  assert.deepEqual(scenes[8].artifacts[1].changed,['fct_award.jsonl','manifest.json']);
  assert.match(scenes[9].told,/has changed: fct_award\.jsonl, manifest\.json\.”/);
  assert.equal(scenes[9].tasks[1].publish,'refused');
  assert.deepEqual([scenes[10].artifacts[1].changed,scenes[10].tasks[1].package,scenes[10].tasks[1].publish],[[],'repeated','waiting']);
  assert.match(scenes[11].told,/just before it could change served\/current\.json\. Readers keep window 1\.$/);
  assert.match(scenes[14].told,/Readers see the whole window 1 again, byte for byte\.$/);
  assert.equal(scenes[14].ledger.length,2);
});

test('unsafe choices are blamed for what readers see',()=>{
  const told=change=>at(change).map(({told})=>told).join('\n');
  assert.match(told({window_check:'last_load'}),/window 2 with gaps, because last_load asked only for load 8 and never for loads 5 to 7\./);
  assert.match(told({artifact_check:'own_manifest'}),/changed points, because own_manifest compares/);
  assert.match(told({switch:'copy'}),/a mixture of two releases, because copy replaces one table after another\./);
  assert.match(told({restore:'repeat_build'}),/still see window 2, because the build ran in a warehouse that still holds the later rows\./);
  assert.match(told({window_check:'last_load'}),/window 2 with gaps again, because the release before was already wrong\./);
  // Without the fault, the same choice does no harm, so nothing is blamed.
  for(const change of [{window_check:'last_load'},{artifact_check:'own_manifest'},{switch:'copy'}])assert.doesNotMatch(told({...calm,...change}),/because/);
});

test('the recorded stories beyond the combinations can be told',()=>{
  const [everything,cut,previous]=recordedStories(page);
  assert.deepEqual(complete(everything,'all faults').map(({told})=>told),at({}).map(({told})=>told));
  const refused=complete(cut,'cut load').find(({status})=>status===3);
  assert.deepEqual(refused.loads.filter(({state})=>state==='changed').map(({load})=>load),[6]);
  assert.match(verdict(cut),/^✓/);
  assert.equal(complete(previous,'changed previous artifact').at(-1).restore,'refused');
  assert.match(verdict(previous),/^✓ .*refused to go back/);
});

test('a pointer that does not fit the tables is never called right',()=>{
  // The host marks the step, although its tables are whole.
  const unfit=(step,look,reason)=>run=>{
    const at=run.summary.steps.findIndex(entry=>entry.step===step);
    run.summary.steps[at].misfit=reason;
    run.summary.wrong_steps.push(step);
    run.summary.restored=at<run.summary.steps.length-1;
    Object.assign(run.datasets.seen[at],look);
  };
  for(const [change,reason,wanted] of [
    [{window:2,digest:'0'.repeat(64)},'window','The pointer names window 2, but the tables are those of window 1.'],
    [{digest:'0'.repeat(64)},'manifest','The pointer names window 1, but the manifest of its artifact does not describe the tables.'],
    [{release:null,digest:null,window:null},'window','No pointer names the tables of window 1.']]){
    const run=structuredClone(recorded(page,{...all,...page.safe})), last=run.datasets.seen.at(-2).step;
    unfit(last,change,reason)(run);
    const scene=find(complete(run,wanted),last);
    assert.equal(verdict(run),'✗ '+wanted);
    assert.ok(scene.told.includes(wanted),scene.told);
    assert.deepEqual([scene.title,scene.reader.wrong,scene.reader.after],[change.release===null?'The command releases nothing':'The pointer does not fit',true,'window 1, but the pointer does not fit']);
    unfit(run.datasets.seen.at(-1).step,change,reason)(run); // Then the last look is wrong as well.
    assert.equal(verdict(run),'✗ '+wanted);
    assert.match(tell(run).at(-1).told,/Readers still see window 1, but the pointer does not fit\.$/);
  }
});

test('a command that claims success is judged by what it leaves',()=>{
  const last=run=>run.datasets.seen.at(-1);
  const leave=(run,step,view,look)=>{
    const at=run.summary.steps.findIndex(entry=>entry.step===step);
    Object.assign(run.summary.steps[at],{view,misfit:'order',release:look.release});
    Object.assign(run.datasets.seen[at],look);
    run.summary.wrong_steps.push(step);
    run.summary.restored=false;
  };
  const cases={
    'a second try brings the bad release back':[run=>{
      const bad=run.datasets.seen.find(({release})=>release===2), {release,window,digest}=last(run);
      leave(run,last(run).step,'window 2',{content:bad.content,files:bad.files,manifest:bad.manifest,release:4,window:2,digest:bad.digest,previous:{release,window,digest},withdrew:3});
      return last(run).step;
    },'Release 4 does not bring the old window back',/Readers see window 2 again, although it was withdrawn\.$/,'✗ Readers saw window 2 although it was withdrawn.'],
    'the first release never happens':[run=>{
      const [prepared,{step}]=run.datasets.seen, {content,files,manifest}=prepared;
      leave(run,step,'nothing',{content,files,manifest,release:null,window:null,digest:null,previous:null,withdrew:null});
      return step;
    },'The command releases nothing',/A command reported success, but no pointer names a release\.$/,'✗ A command reported success, but no pointer names a release.'],
    'a repeat releases the same window again':[run=>{
      const {release,window,digest}=last(run);
      leave(run,last(run).step,'window 1',{release:release+1,previous:{release,window,digest}});
      return last(run).step;
    },'The pointer does not fit',/The pointer names window 1, but it is not the one that the command should leave\.$/,'✗ The pointer names window 1, but it is not the one that the command should leave.'],
  };
  for(const [name,[change,title,told,wanted]] of Object.entries(cases)){
    const run=structuredClone(recorded(page,{...calm,...page.safe})), step=change(run), scenes=complete(run,name), scene=find(scenes,step);
    assert.deepEqual([scene.title,scene.reader.wrong],[title,true],name);
    assert.match(scene.told,told,name);
    assert.equal(verdict(run),wanted,name);
    // The steps before it stay right.
    assert.ok(scenes.slice(0,scenes.indexOf(scene)).every(({reader})=>!reader.wrong),name);
  }
});

test('the story follows what has happened and not what a command reports',()=>{
  const told=(change,request={...calm,...page.safe})=>{const run=structuredClone(recorded(page,request));change(run);return complete(run,String(change));};
  const same=(run,step)=>{ // The command reports success, and everything stays as it was.
    const at=run.summary.steps.findIndex(entry=>entry.step===step), {step:_,phase,command,status,...before}=run.datasets.seen[at-1];
    Object.assign(run.datasets.seen[at],structuredClone(before),{status:0});
    Object.assign(run.summary.steps[at],{view:run.summary.steps[at-1].view,release:before.release,status:0});
    run.datasets.timeline=run.datasets.timeline.filter(entry=>entry.step!==step||!['file system','supervisor'].includes(entry.actor)||entry.event==='started');
    return at;
  };
  const of=(run,phase,command)=>run.datasets.seen.find(entry=>entry.phase===phase&&entry.command===command).step;
  let step;
  // The program may call its own words as the supervisor calls its notes.
  const loud=structuredClone(recorded(page,{...all,...page.safe})), quiet=tell(loud);
  loud.datasets.timeline=loud.datasets.timeline.flatMap(entry=>entry.event!=='started'?[entry]:[entry,
    {event:'change',change:'open',paths:['artifacts/x/dim_date.jsonl']},{event:'change',change:'rename',paths:['served/current.json']},
    {event:'packaged',window:1},{event:'refused',reason:'Changed loads: 5, 8',names:[5,8]}].map(said=>said===entry?entry:{...entry,actor:'release',...said}));
  assert.deepEqual(tell(loud),quiet);
  // Not even the first command has done something only because it says so.
  assert.equal(told(run=>{run.datasets.timeline=run.datasets.timeline.filter(entry=>entry.step!==1||entry.actor!=='file system');})
    .find(({steps})=>steps.includes(1)).title,'The command changes nothing');
  // A repeated restore reads the artifact that readers see already, so this is the one that has changed.
  const shelf=told(run=>{
    const at=run.summary.steps.length-1, {step}=run.summary.steps[at], names=['fct_award.jsonl','manifest.json'];
    run.datasets.seen[at].status=run.summary.steps[at].status=3;
    run.datasets.timeline.push({step,phase:'restore_again',actor:'supervisor',event:'refused',reason:'The artifact has changed.',names});
  }).at(-1).artifacts;
  assert.deepEqual(shelf.map(({window,changed})=>[window,changed]),[[1,['fct_award.jsonl','manifest.json']],[2,[]]]);
  // A release that never happened is no repeat.
  let scenes=told(run=>{
    step=of(run,'window_2','publish');
    for(const number of [step,step+1]){run.summary.steps[same(run,number)].misfit='order';run.summary.wrong_steps.push(number);}
  });
  assert.equal(find(scenes,step).title,'The command changes nothing');
  assert.match(find(scenes,step).told,/reports success, but it changed no file\. The pointer names window 1, but it is not the one/);
  assert.deepEqual([find(scenes,step).tasks[1].publish,find(scenes,step+1).tasks[1].publish],['waiting','waiting']); // Its repeat releases nothing either.
  // Neither is a restore that never happened.
  scenes=told(run=>{step=of(run,'restore','restore');const at=same(run,step);run.summary.steps[at].misfit='order';run.summary.wrong_steps.push(step);run.summary.restored=false;});
  assert.equal(find(scenes,step).title,'The command changes nothing');
  assert.match(find(scenes,step).told,/Readers still see window 2, although it was withdrawn\.$/);
  assert.equal(find(scenes,step).restore,'waiting');
  // An artifact without an entry in the ledger is not approved.
  scenes=told(run=>{step=of(run,'window_1','prepare');run.datasets.timeline=run.datasets.timeline.filter(({paths})=>!paths?.at(-1)?.startsWith('approved/'));});
  assert.equal(find(scenes,step).title,'Window 1 is packaged, but not approved');
  assert.deepEqual(TASKS.map(task=>find(scenes,step).tasks[0][task]),['done','done','done','waiting','waiting']);
  // A command that packages nothing has packaged nothing, whatever it reports.
  scenes=told(run=>{step=of(run,'window_2_early','prepare');same(run,step);},{...calm,missing_loads:true,...page.safe});
  assert.equal(find(scenes,step).title,'The command changes nothing');
  assert.deepEqual(TASKS.map(task=>find(scenes,step).tasks[1][task]),['waiting','waiting','waiting','waiting','waiting']);
});

test('the shelf shows what is gone',()=>{
  const run=structuredClone(recorded(page,{...calm,changed_artifact:true,...page.safe})), {step}=run.datasets.seen.filter(({phase,command})=>phase==='window_2'&&command==='prepare')[1];
  const [award]=run.datasets.timeline.filter(entry=>entry.step===step&&entry.event==='change'&&entry.paths.at(-1).endsWith('/fct_award.jsonl')&&entry.paths.at(-1).startsWith('artifacts/'));
  Object.assign(award,{change:'remove',paths:[award.paths.at(-1)]}); // The program deletes the changed file and writes no other.
  const scene=find(complete(run,'deleted file'),step), artifact=scene.artifacts.find(({window})=>window===2);
  assert.deepEqual(artifact.changed,['fct_award.jsonl']);
  assert.doesNotMatch(scene.told,/so the change is gone/);
  // The whole artifact of window 1 is gone after the second release.
  const other=structuredClone(recorded(page,{...calm,...page.safe})), last=other.datasets.seen.find(({phase})=>phase==='window_2_again').step, old=other.datasets.seen[1].digest.slice(0,12);
  other.datasets.timeline.push(...[['remove',`artifacts/${old}/dim_date.jsonl`],['rmdir',`artifacts/${old}`]].map(([change,path],index)=>(
    {step:last,phase:'window_2_again',actor:'file system',event:'change',number:index+1,change,paths:[path]})));
  assert.deepEqual(find(complete(other,'deleted artifact'),last).artifacts.map(({window})=>window),[2]);
});

test('odd values and crashes are told plainly',()=>{
  const run=structuredClone(recorded(page,{...calm,...page.safe}));
  Object.assign(run.datasets.seen[1],{window:'1'});
  Object.assign(run.summary.steps[1],{misfit:'window'});
  run.summary.wrong_steps.push(run.datasets.seen[1].step);
  assert.match(verdict(run),/The pointer names window "1", but the tables are those of window 1\./);
  const crashed=structuredClone(recorded(page,{...calm,...page.safe}));
  crashed.datasets.seen[4].status=crashed.summary.steps[4].status=1;
  assert.match(find(complete(crashed,'crash',[...STATES,'failed']),crashed.datasets.seen[4].step).told,/ended with status 1 and without a refusal\. The program log may say why\./);
});

test('the verdict needs the windows in their order',()=>{
  const run=structuredClone(recorded(page,{...calm,...page.safe}));
  for(const [index,step] of run.summary.steps.entries())step.view=index?'window 1':'window 2';
  assert.equal(verdict(run),'✗ Readers saw only whole windows, but in another order: window 2, window 1.');
});

test('a refusal is read from its names, and from its text only without them',()=>{
  const told=(story,change)=>{
    const run=structuredClone(recordedStories(page)[story]);
    for(const entry of run.datasets.timeline.filter(({event})=>event==='refused'))change(entry);
    return complete(run,'refusal').filter(({status})=>status===3)[0];
  };
  const changed=scene=>scene.loads.filter(({state})=>state==='changed').map(({load})=>load);
  assert.deepEqual(changed(told(1,entry=>{entry.reason='Load 6 did not match the source note.';})),[6]);
  assert.deepEqual(changed(told(1,entry=>{entry.reason='Changed loads: 5.';})),[6]);
  assert.deepEqual(changed(told(1,entry=>{delete entry.names;})),[6]);
  const early=told(0,entry=>{entry.reason='Some loads are not here. Changed loads: 8.';});
  assert.deepEqual([changed(early),early.loads.filter(({state})=>state==='missing').map(({load})=>load)],[[],[5,6,7]]);
  // The names also tell of a change that nobody announced.
  const run=structuredClone(recorded(page,{...calm,changed_artifact:true,...page.safe}));
  run.datasets.timeline=run.datasets.timeline.filter(({actor})=>actor!=='somebody');
  run.datasets.timeline.find(({event})=>event==='refused').reason='No.';
  const refused=complete(run,'names').find(({status})=>status===3);
  assert.deepEqual([refused.title,refused.artifacts[1].changed],['The changed artifact is refused',['fct_award.jsonl','manifest.json']]);
  const back=structuredClone(recordedStories(page)[2]);
  back.datasets.timeline=back.datasets.timeline.filter(({actor})=>actor!=='somebody');
  assert.deepEqual(complete(back,'names of a restore').at(-1).artifacts[0].changed,['fct_award.jsonl','manifest.json']);
});

test('a run with a fault beyond the combinations is not compared with them',()=>{
  const told=run=>beyond(run,recorded(page,run.request));
  assert.deepEqual(recordedStories(page).map(told),[[],['changed_load'],['changed_previous']]);
  assert.ok(choices.every(request=>!told(recorded(page,request)).length));
});

test('all designs are compared under the same faults',()=>{
  const map=designMap(page,{...all,...page.safe});
  assert.equal(map.length,16);
  assert.deepEqual(map.filter(({right})=>right).map(({unsafe,chosen})=>[unsafe,chosen]),[[[],true]]);
  // Without a fault, only the repeated build does harm.
  assert.ok(designMap(page,{...calm,...page.safe}).every(({right,unsafe})=>right===!unsafe.includes('restore')));
});

/* A project as the local runner describes it, after somebody has edited its program. */
function project(change=()=>{}){
  const {request,attempt,summary,datasets}=structuredClone(recorded(page,{...all,...page.safe}));
  const file=rows=>rows.map(row=>JSON.stringify(row)).join('\n')+'\n';
  const current={manifest:{...attempt.manifest,parameters:{...request,mode:'story'}},datasets,
    summary:{...summary,files:{'input/windows.jsonl':file(page.notes),'input/raw_pages.jsonl':file(page.pages)}}};
  change(current);
  return {current,errors:{}};
}
const judged=(current,step,view)=>{
  current.summary.steps.find(entry=>entry.step===step).view=view;
  current.summary.wrong_steps.push(step);
};

test('a fresh run of the original project reads like the recorded one',()=>{
  const run=published(project()), told=recorded(page,{...all,...page.safe});
  assert.deepEqual(tell(run),tell(told));
  assert.ok(original(run,told));
  assert.ok(!original(published(project(current=>{current.manifest.code={digest:'other'};})),told));
});

test('edited projects with unusual output can be told',()=>{
  const cut=(current,count)=>{current.datasets.seen.splice(count);current.summary.steps.splice(count);current.summary.restored=false;};
  const cases={
    'no timeline':[current=>{current.datasets.timeline=[];},/^✓/],
    'a silent program':[current=>{current.datasets.timeline=current.datasets.timeline.filter(({actor})=>actor!=='release');},/^✓/],
    'a refusal without a reason':[current=>{current.datasets.timeline=current.datasets.timeline.filter(({event})=>event!=='refused');},/^✓/],
    'a command that fails':[current=>{current.datasets.seen[4].status=current.summary.steps[4].status=1;},/^✓/],
    'no output at all':[current=>cut(current,0),/^✗ Readers never saw window 1 and window 2\.$/],
    'only the first window':[current=>cut(current,4),/^✗ Readers never saw window 2\.$/],
    'no restore':[current=>cut(current,11),/^✗ .* nobody went back to window 1\.$/],
    'a refused restore':[current=>{cut(current,12);current.datasets.seen[11].status=current.summary.steps[11].status=3;},/^✗ .*the restore did not bring window 1 back\.$/],
    'a damaged pointer':[current=>{judged(current,2,'something else');Object.assign(current.datasets.seen[1],{problem:'The pointer cannot be read.',release:null,digest:null,window:null});},/^✗ Readers saw something that fits no release\.$/],
    'a pointer without a digest':[current=>{for(const look of current.datasets.seen){delete look.digest;delete look.previous;delete look.files;}},/^✓/],
    'gaps in spite of the safe check':[current=>judged(current,10,'incomplete window 2'),/^✗ Readers saw window 2 with gaps\.$/],
    'changed points in spite of the safe check':[current=>judged(current,10,'a changed artifact'),/^✗ Readers saw changed points\.$/],
    'a mixture in spite of the pointer':[current=>judged(current,9,'a mixture of two releases'),/^✗ Readers saw a mixture of two releases\.$/],
    'another command and phase':[current=>{for(const entry of [current.datasets.seen[2],current.summary.steps[2]])Object.assign(entry,{command:'clean',phase:null});},/^✓/],
    'a third window':[current=>{current.summary.files['input/windows.jsonl']+='{"window":3,"loads":[{"load":9,"sha256":"00"}]}\n';},/^✓/],
  };
  for(const [name,[change,wanted]] of Object.entries(cases)){
    const run=published(project(change)), scenes=complete(run,name,[...STATES,'failed']);
    assert.match(verdict(run),wanted,name);
    if(name.includes('in spite'))assert.doesNotMatch(scenes.map(({told})=>told).join(),/because/,name);
  }
});

test('output of another program is refused with a reason',()=>{
  assert.throws(()=>published({current:null,errors:{}}),/Nothing is published yet/);
  assert.throws(()=>published({current:null,errors:{snapshot:'Broken.'}}),/Broken/);
  assert.throws(()=>published(project(current=>{current.summary=null;})),/something else/);
  assert.throws(()=>published(project(current=>{delete current.datasets.timeline;})),/something else/);
  assert.throws(()=>published(project(current=>{current.manifest.parameters.mode='every_fault';})),/mode "story"/);
  assert.throws(()=>published(project(current=>{current.summary.files['input/windows.jsonl']='{';})),/cannot be read/);
});

test('crash maps show every kill, and only the copy ever shows a mixture',()=>{
  for(const name of Object.keys(DESIGNS.switch)){
    const groups=crashMap(page,name), cells=groups.flatMap(({cells})=>cells), run=page.evidence.maps.find(({request})=>request.switch===name);
    assert.equal(cells.length,run.datasets.crash_map.length);
    assert.deepEqual(groups.map(({phase,command})=>phase+' '+command),['window_1 prepare','window_1 publish','window_2 prepare','window_2 publish',
      ...(name==='pointer'?['repair prepare','repair publish']:[]),'restore restore',
      'after_restore publish','withdraw_4 restore','withdraw_5 restore']);
    assert.ok(groups.every(({title,phase})=>!title.startsWith(phase)));
    for(const cell of cells){
      assert.doesNotMatch(cell.told,ODD);
      assert.equal(cell.kind,cell.change==='end'?'end':cell.half===null?'before':'half');
      assert.ok(!cell.successor.wrong&&!cell.repeated.wrong,cell.told);
      // Before the first release there is no second one to mix with.
      if(cell.killed.view==='a mixture of two releases')
        assert.equal(cell.killed.told,cell.killed.release===null?'only a part of the first release':cell.killed.view);
      if(cell.killed.cut)assert.deepEqual([cell.kind,cell.killed.told],['half','a table that is cut off in the middle']);
    }
    for(const {cells} of groups)assert.deepEqual(cells.filter(({kind})=>kind==='end').map(cell=>cells.indexOf(cell)),[cells.length-1]);
    const wrong=groups.filter(({cells})=>cells.some(({killed})=>killed.wrong));
    assert.deepEqual(wrong.map(({phase,command})=>phase+' '+command),name==='pointer'?['repair prepare']:['window_1 publish','window_2 publish','restore restore','after_restore publish','withdraw_4 restore','withdraw_5 restore']);
    assert.equal(cells.some(({killed})=>killed.cut),name==='copy');
    assert.ok(name==='copy'||wrong.every(({damaged})=>damaged)); // Somebody had changed that artifact, not the kill.
  }
});

test('the page computes the recorded digests of the recorded artifacts',async()=>{
  const built=new Map();
  let artifacts=0;
  for(const request of choices){
    const run=recorded(page,request);
    for(const {content,files,window,digest:name,problem} of run.datasets.seen){
      if(problem||Object.keys(files).length!==TABLES.length||!name)continue;
      const key=content+window;
      if(!built.has(key)){
        const rows=Object.fromEntries(TABLES.map(table=>[table,run.datasets.contents.filter(entry=>entry.content===content&&entry.table===table&&entry.row).map(({row})=>row)]));
        built.set(key,Object.values(rows).flat().some(row=>'unreadable' in row)?null:await artifact(window,rows));
      }
      const made=built.get(key);
      if(!made)continue;
      for(const table of TABLES)assert.equal(made.manifest.files[`${table}.jsonl`].sha256,files[table]);
      if(request.switch==='pointer'&&!run.summary.steps.some(({view})=>view==='a changed artifact')){
        assert.equal(made.name,name);
        artifacts++;
      }
    }
  }
  assert.ok(artifacts>0);
});

test('canonical JSON is what Python writes',async()=>{
  const odd={'z':1,'a':[true,false,null,-5,9007199254740991],'\u{1F600}':'\u{1F600}','\uFFFD':'ü\u007f\u2028','quote"\\/':'\b\f\n\r\t\u0001',nested:{b:{},a:[]},10:'ten',9:'nine'};
  const texts=['','a','a\n','a\r\nb\rc\n\n','\n'];
  const told=python(`import json, sys
from release.project.release import canonical, describe, digest
odd, texts = json.load(sys.stdin)
print(json.dumps([canonical(odd).decode(), digest(canonical(odd)), describe(7, {str(n): text.encode() for n, text in enumerate(texts)})]))`,JSON.stringify([odd,texts]));
  assert.deepEqual([canonical(odd),await digest(canonical(odd)),await describe(7,{...texts})],told);
  for(const value of [1.5,NaN,2**60,undefined])assert.throws(()=>canonical({value}));
});

test('both artifact checks answer like the program',async()=>{
  const cases=python(`import json, tempfile
from pathlib import Path
from release.lab import project_files
from release.project import release
from warehouse.lab import read_lines
tables = {name: [] for name in release.TABLES}
for row in read_lines(project_files()["input/tables.jsonl"]):
    if row["step"] == 3:
        tables[row["table"]].append(row["row"])
def fitting(folder, ledger):
    rows = (folder / "fct_award.jsonl").read_bytes().replace(b'"points":', b'"points":1', 1)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    manifest["files"]["fct_award.jsonl"]["sha256"] = release.digest(rows)
    (folder / "fct_award.jsonl").write_bytes(rows)
    (folder / "manifest.json").write_bytes(release.canonical(manifest))
changes = {
    "nothing": lambda folder, ledger: None, "fitting": fitting,
    "a table": lambda folder, ledger: (folder / "dim_date.jsonl").write_bytes(b"{}"),
    "a lost table": lambda folder, ledger: (folder / "dim_date.jsonl").unlink(),
    "another file": lambda folder, ledger: (folder / "notes.txt").write_bytes(b"x"),
    "a lost manifest": lambda folder, ledger: (folder / "manifest.json").unlink(),
    "half a manifest": lambda folder, ledger: (folder / "manifest.json").write_bytes(b'{"files'),
    "spaces in the manifest": lambda folder, ledger: (folder / "manifest.json").write_bytes(
        (folder / "manifest.json").read_bytes() + b" "),
    "no ledger": lambda folder, ledger: ledger.unlink(),
    "half a ledger": lambda folder, ledger: ledger.write_bytes(b'{"files'),
    "another ledger": lambda folder, ledger: ledger.write_bytes(b'{"window":2,"files":{}}'),
    "a space after the ledger": lambda folder, ledger: ledger.write_bytes(ledger.read_bytes() + b" "),
}
found = []
for change, apply in changes.items():
    with tempfile.TemporaryDirectory() as place:
        store = release.open_store(place)
        name, manifest = release.package(store, 2, tables)
        release.approve(store, name, manifest, tables)
        folder, ledger = store / "artifacts" / name, store / "approved" / f"{name}.json"
        apply(folder, ledger)
        reasons = {}
        for check in release.ARTIFACT_CHECKS:
            try:
                release.check_artifact(store, name, check)
                reasons[check] = None
            except release.Refused as refusal:
                reasons[check] = str(refusal)
        found.append({"change": change, "name": name, "reasons": reasons, "tables": tables,
                      "files": {path.name: path.read_text() for path in folder.iterdir()},
                      "ledger": ledger.read_text() if ledger.exists() else None})
print(json.dumps(found))`);
  assert.equal(cases.length,12);
  const [{tables,files,name}]=cases, made=await artifact(2,tables);
  assert.deepEqual([made.name,made.files],[name,files]);
  assert.ok(MANIFEST in files);
  for(const {change,reasons,...entry} of cases){
    const own=await ownManifest(entry), approved=await approvedDigest(entry);
    assert.deepEqual({own_manifest:own.reason,approved_digest:approved.reason},reasons,change);
    assert.deepEqual([own.accepted,approved.accepted],[reasons.own_manifest===null,reasons.approved_digest===null],change);
  }
  const {accepted,changed}=await approvedDigest(cases.find(({change})=>change==='fitting'));
  assert.deepEqual([accepted,changed],[false,['fct_award.jsonl','manifest.json']]);
  assert.ok((await ownManifest(cases.find(({change})=>change==='fitting'))).accepted);
});
