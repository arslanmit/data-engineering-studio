// Check what the cluster page says about every recorded choice, in each language.
// The site build judges the recorded stories, so these tests ask it for its data. They need Python, but no cluster.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import test from 'node:test';
import {fileURLToPath} from 'node:url';
import * as story from '../site/cluster-story.js';
import {agenda,answers,beads,belongs,cause,command,designs,fileOf,guessed,moments,notes,original,plan,progress,recorded,remains,report,rights,secrets,sheets,steps,sum,things,tried,turning,verdict} from '../site/cluster-story.js';
import {LANGUAGES,OFFERED} from '../site/languages.js';

const root=fileURLToPath(new URL('..',import.meta.url)), local=root+'.venv/bin/python';
const python=code=>JSON.parse(execFileSync(process.env.PYTHON??(existsSync(local)?local:'python'),['-c',code],{cwd:root,encoding:'utf8',maxBuffer:2**26}));
const page=python('import json\nfrom scripts.build_site import cluster_page\nprint(json.dumps(cluster_page()))');
const runs=page.evidence.stories.map(({request})=>recorded(page,request)), at=request=>recorded(page,{...page.safe,...request});
const ODD=/undefined|NaN|\bnull\b|\[object|  |\.\.|,,|: \.|\{\}/;

/* Every sentence comes as {en, de, tr}. These tests read the English one. Its twins wait here for the last test. */
const twins=new Map();
const english=value=>{
  if(!value||typeof value!=='object')return value;
  if('en' in value&&'de' in value){twins.set(value.en,value);return value.en;}
  return Array.isArray(value)?value.map(english):Object.fromEntries(Object.entries(value).map(([name,part])=>[name,english(part)]));
};
const tell=(run,index)=>english(story.tell(run.steps,index,run)), lesson=run=>english(story.lesson(run));
/** Everything that the page shows of a run. A changed project may publish anything, and still nothing here may break or look odd. */
const everything=run=>[...run.steps.flatMap((step,index)=>[tell(run,index),english(sheets(step,run.steps[index-1])),...story.ENVIRONMENTS.flatMap(name=>{
  const now=step.rooms[name], before=run.steps[index-1]?.rooms[name];
  return [english(things(now,before)),english(notes(now,before)),beads(now,before)];
})]),english(verdict(run)),english(report(run)),english(moments(run)),english(tried(run.datasets)),english(remains(run)),english(plan(turning(run)))];
const words=part=>typeof part==='string'?[part]:part&&typeof part==='object'?Object.values(part).flatMap(words):[];
const change=(run,edit)=>{
  const datasets=structuredClone(run.datasets), result=structuredClone(run.result);
  edit(datasets,result);
  return {...run,datasets,result,steps:steps(datasets)};
};

test('every recorded story can be told, and its verdict is the one of the host',()=>{
  assert.equal(runs.length,21);
  const seen={};
  runs.forEach((run,number)=>{
    const {request,result:{found,right}}=run, name=JSON.stringify(page.evidence.stories[number].request), [production,staging]=report(run);
    assert.equal(page.ends[number].found,found,name);
    seen[found]=(seen[found]??0)+1;
    assert.equal(run.steps.length,request.incident==='state'?4:5,name);
    for(const text of [...words(everything(run)),lesson(run)])assert.doesNotMatch(text,ODD,name+text);
    assert.ok(lesson(run).length>60,name+': no lesson');
    assert.equal(english(verdict(run)).startsWith('✓'),right,name);
    assert.equal(production.ok,run.result.production_unharmed,name);
    assert.equal(staging.ok===false,!right&&found!=='lost'||found==='lost'&&request.incident==='restart',name+': staging is right or wrong for another reason');
    assert.equal(english(guessed(page,run,found)),' You predicted this.',name);
    assert.ok(answers(page,request.incident).some(([value])=>value===found),name+': nobody could predict this end');
    assert.ok(page.sources[fileOf(request)],name+': the file of the design is missing');
    assert.ok(original(run,page),name);
    assert.equal(turning(run).step,request.incident==='state'?3:4,name);
  });
  assert.deepEqual(seen,{both:2,refused:1,lost:7,nothing:1,staging:1,everything:1,kept:5,clean:1,rest:1,all:1});
});

test('one state for both removes production, and a state each does not touch it',()=>{
  const run=at({incident:'state',state:'one_state'});
  assert.equal(tell(run,2),'Somebody builds staging from the folder that both environments share. The list held production, but the code says staging. Terraform adds 4 objects and removes 4. '+
    'Gone in production: program, password, ledger, disk and worker. The ledger of production has lost A and B. Staging stands, and its ledger holds A and B: 16 points.');
  assert.equal(command(run.steps[2]),'cd environments/shared\nTF_VAR_environment=staging \\\n  terraform apply -auto-approve');
  const [sheet]=sheets(run.steps[2],run.steps[1]);
  assert.deepEqual(sheet.lines.map(({environment,change})=>environment+' '+change),[...Array(4).fill('production gone'),...Array(4).fill('staging new')]);
  assert.equal(english(secrets(sheet.passwords)),'It also holds the password of staging.');
  assert.equal(english(plan(turning(run))),'The plan: 4 to add, 0 to change, 4 to destroy.');
  const safe=at({incident:'state'});
  assert.match(tell(safe,2),/Terraform adds 4 objects\. Staging stands.*Production does not change\.$/);
  assert.equal(sheets(safe.steps[2],safe.steps[1]).length,2);
});

test('a slip costs production only where one key opens both lists',()=>{
  const refused=at({incident:'state',slip:true}), lost=at({incident:'state',state:'workspaces',slip:true}), switched=at({incident:'state',state:'workspaces'});
  assert.equal(tell(refused,2),'Somebody means to build staging, but is still in the folder of production. Terraform stops with an error, because this key may not open the state of the folder. Nothing changes in the two environments.');
  assert.match(english(plan(turning(refused))),/^There was no plan/);
  assert.equal(english(verdict(refused)),'✓ Terraform refused, and production did not notice.');
  assert.match(tell(lost,2),/still in the workspace “production”\. The list held production, but the code says staging\./);
  assert.doesNotMatch(command(lost.steps[2]),/workspace select/,'whoever forgets to switch does not give the command');
  assert.match(command(switched.steps[2]),/terraform workspace select -or-create=true staging/);
});

test('a thief opens what the worker may, and the names of the doors are known',()=>{
  const opened=choice=>tried(at({incident:'theft',rights:choice}).datasets).filter(({open})=>open).map(({label})=>english(label));
  assert.deepEqual(opened('none'),[]);
  assert.deepEqual(opened('edit'),['Read the password of staging','Start a program in staging','Delete the worker of staging']);
  assert.equal(opened('cluster_admin').length,9);
  for(const {label} of tried(runs.find(({request})=>request.incident==='theft').datasets))assert.notEqual(label.en,label.de,'a door has no twin');
});

test('the ledger directly after the restart shows the loss that the end hides',()=>{
  for(const run of runs.filter(({request})=>request.incident==='restart')){
    const [before,after,end]=moments(run), kept=run.result.found==='kept';
    assert.deepEqual([before,after,end].map(({awards})=>sum(awards)),kept?[16,16,25]:[16,0,17]);
    assert.equal(before.disk.length,run.request.ledger==='volume'?2:0);
  }
});

test('success of Terraform does not mean that something is gone',()=>{
  const run=at({incident:'teardown',teardown:'empty_state'}), step=turning(run);
  assert.equal(step.status,0);
  assert.match(tell(run,3),/Terraform reports success and removes nothing\. Nothing changes in the two environments\.$/);
  assert.deepEqual(remains(run).map(({label})=>english(label)),['program','password','ledger','disk','worker']);
  const byHand=at({incident:'teardown',teardown:'by_hand'}), staging=sheets(byHand.steps[3],byHand.steps[2])[1];
  assert.deepEqual(staging.lines.filter(({lost})=>lost).map(({label})=>english(label)),['worker'],'the state lists a worker that is not there');
  assert.deepEqual(remains(at({incident:'teardown'})),[]);
});

test('the answers fit the incident, and their numbers are the recorded ones',()=>{
  const texts=incident=>answers(page,incident).map(([,text])=>english(text));
  assert.deepEqual(texts('restart'),['All 25 points stay','Only 17 points left']);
  for(const incident of page.choices.incident){
    const known=new Set(page.ends.filter(end=>end.incident===incident).map(({found})=>found));
    assert.deepEqual(new Set(answers(page,incident).map(([value])=>value)),known,incident);
    // A list on a phone has room for about so many letters.
    for(const [,text] of answers(page,incident))for(const language of OFFERED)assert.ok(text[language].length<=21,text[language]);
  }
  assert.deepEqual(answers(page,'day'),[]);
});

test('the request holds every decision, and what does not belong is safe',()=>{
  const wild={incident:'theft',state:'one_state',slip:true,rights:'edit',ledger:'container',restart:'pod',teardown:'by_hand'};
  assert.deepEqual(story.told(page,wild),{...page.safe,incident:'theft',rights:'edit'});
  assert.deepEqual(Object.keys(story.told(page,wild)).sort(),Object.keys(page.choices).sort());
  assert.ok(belongs(page,'state','slip')&&!belongs(page,'theft','slip')&&!belongs(page,'day','slip'));
});

test('the table of designs marks one cell and shows each recorded end once',()=>{
  for(const run of runs){
    const {rows,columns,values,table}=designs(page,run.request), cells=table.flatMap(({cells})=>cells);
    assert.equal(cells.length,page.ends.filter(end=>end.incident===run.request.incident).length);
    assert.deepEqual(cells.filter(({chosen})=>chosen).map(({found})=>found),[run.result.found]);
    assert.equal(rows,page.belongs[run.request.incident][0]);
    assert.equal(values.length,columns?table[0].cells.length:0);
    for(const {words:text} of cells)assert.doesNotMatch(english(text),ODD);
  }
});

test('a deployer has the rights that the recorded day has used',()=>{
  const {verbs,rows,count,used,exact,equal}=rights(page);
  assert.deepEqual([count,used,exact,equal],[22,22,true,true]);
  assert.deepEqual(verbs,['get','list','create','update','patch','delete']);
  assert.equal(rows.flatMap(({cells})=>cells).filter(Boolean).length,22);
  assert.deepEqual(rows.map(({room,resource})=>room+' '+resource),['rewards configmaps','rewards secrets','rewards persistentvolumeclaims','rewards deployments','state secrets','state leases']);
  // A right that nobody uses, or that only one environment has, must not be called exact.
  const other=structuredClone(page);
  other.evidence.days[0].datasets.rights[0].used=false;
  assert.deepEqual([rights(other).exact,rights(other).equal],[false,false]);
});

test('a run says which step is on its way',()=>{
  const names=agenda(page,{...page.safe,incident:'restart'});
  assert.equal(names.length,5);
  assert.equal(english(progress(names,0)),'A new cluster starts. No step is finished yet.');
  assert.equal(english(progress(names,1)),'1 of 5 steps is finished. Now: Somebody builds production from its own folder.');
  // At the very end the runner counts the rows of the other tables as well.
  for(const finished of [5,6,40])assert.equal(english(progress(names,finished)),'Every step is finished. The cluster is being removed.');
  assert.equal(english(progress(agenda(page,{...page.safe,incident:'restart',ledger:'mine'}),3)),'3 steps are finished.');
});

test('a changed project is described by what it has published, and never by the exercise',()=>{
  const base=at({incident:'restart'}), last=5, staging=row=>row.environment==='staging', award=(event_id,points)=>({event_id,player:1,points});
  const cases={
    'more awards':[({seen})=>{for(const row of seen.filter(({step,worker})=>step===last&&worker))row.awards.push(award('D',3));},/A, B, C and D: 28 points/],
    'no awards at all':[({seen})=>{for(const row of seen)row.awards=row.disk=[];},/Nothing changes/],
    'an award without a name':[({seen})=>{for(const row of seen)row.awards=row.awards.map(({points})=>({points}));},/\?/],
    'points that are no number':[({seen})=>{for(const row of seen)row.awards=row.awards.map(entry=>({...entry,points:null}));},/0 points/],
    'no state':[datasets=>{delete datasets.states;},/The source offers/],
    'other objects':[({seen})=>{for(const row of seen)row.objects=[['Job','report',1],['CronJob','nightly',2]];},/The source offers/],
    'another copy':[({seen})=>{seen.filter(row=>row.step>=4&&staging(row)).forEach(row=>row.objects.forEach(entry=>{entry[2]=2;}));},/The source offers/],
    'no worker':[({seen})=>{for(const row of seen)row.worker=null;},/The source offers/],
    'another state':[({states})=>{for(const row of states){row.name='tfstate-mine';row.holds.push(['kubernetes_job_v1','elsewhere','report']);row.passwords=[];}},/The source offers/],
    'one step only':[datasets=>{for(const name of ['steps','seen','states'])datasets[name]=datasets[name].filter(({step})=>step===last);},/No program runs yet|The source/],
  };
  for(const [name,[edit,expected]] of Object.entries(cases)){
    const run=change(base,edit), said=words(everything(run));
    for(const text of said)assert.doesNotMatch(text,ODD,`${name}: ${text}`);
    assert.match(tell(run,run.steps.length-1),expected,name);
  }
  const copy=change(base,cases['another copy'][0]);
  assert.ok(things(copy.steps[3].rooms.staging,copy.steps[2].rooms.staging).every(({change})=>change==='copy'));
  assert.equal(original({...base,attempt:{manifest:{...base.attempt.manifest,code:{digest:'another'}}}},page),false);
  assert.equal(original({...base,request:{...base.request,ledger:'mine'}},page),false);
});

test('nobody calls an environment untouched, unchanged or clean when it is not',()=>{
  const shown=run=>report(run).map(row=>[english(row.shows),row.ok]), sentence=run=>tell(run,3);
  // A power cut stops both workers. Production has lost nothing, but its worker has started again.
  for(const ledger of ['volume','empty_dir','container'])
    assert.deepEqual(shown(at({incident:'restart',ledger,restart:'computer'}))[0],['3 awards, 25 points, the same objects, but its worker has started again',true]);
  assert.deepEqual(shown(at({incident:'restart',restart:'pod'}))[0],['3 awards, 25 points, the same objects',true]);
  // An object with the old name that is another one, and an account that nobody expects.
  const swapped=change(at({incident:'restart',restart:'pod'}),({seen})=>{for(const row of seen.filter(({step,environment})=>step>=4&&environment==='production'))row.objects.find(([kind])=>kind==='Secret')[2]=2;});
  assert.match(sentence(swapped),/Replaced in production: password\./);
  assert.doesNotMatch(sentence(swapped),/Production does not change|Nothing changes/);
  const guest=change(at({incident:'theft'}),({seen})=>{for(const row of seen.filter(({step,environment})=>step>=4&&environment==='production'))row.objects.push(['ServiceAccount','guest',1]);});
  assert.match(sentence(guest),/New in production: accounts or rights\./);
  // The teardown of staging is clean, although production ends in another way than the exercise knows.
  const harmed=change(at({incident:'teardown'}),(_,result)=>Object.assign(result,{found:'other',right:false,production_unharmed:false}));
  assert.deepEqual(shown(harmed)[1],['nothing left',true]);
  // Whoever holds a key has it in the room, and doors that never answer are no good sign.
  const held=run=>english(notes(run.steps[2].rooms.staging,run.steps[1].rooms.staging)).ended;
  assert.match(held(at({incident:'theft',rights:'edit'})),/holds a key/);
  assert.doesNotMatch(held(at({incident:'theft'})),/key/);
  const mute=change(at({incident:'theft'}),({doors})=>{for(const row of doors)row.status=0;});
  assert.match(tell(mute,3),/No door answers\./);
  // Nobody has taken what the source offered.
  const robbed=at({incident:'theft',rights:'cluster_admin'});
  assert.match(tell(robbed,4),/^The source offers the rest of the deliveries\. Nothing changes in the two environments\.$/);
  assert.deepEqual(tried({doors:[{who:'thief',door:'x',status:0},{who:'thief',door:'y',status:403}]}).map(({open,answered})=>[open,answered]),[[false,false],[false,true]]);
});

test('an end that the exercise does not know gets no claim',()=>{
  const run=change(at({incident:'restart'}),(_,result)=>Object.assign(result,{found:'other',right:false,production_unharmed:false}));
  assert.equal(english(verdict(run)),'✗ The story ended in another way than the exercise knows.');
  const harmed=change(at({incident:'theft'}),(_,result)=>Object.assign(result,{right:false,production_unharmed:false}));
  assert.equal(english(verdict(harmed)),'✗ No door has opened, but production is not as it was.');
  const twice=change(at({incident:'restart'}),(_,result)=>Object.assign(result,{found:'lost',right:false}));
  assert.equal(english(verdict(twice)),'✗ The awards are not the right ones.','25 points instead of 25 would be no sentence');
  assert.equal(english(tried({doors:[{who:'thief',door:'open a window',status:200},{who:'nobody',door:'x',status:401}]}))[0].label,'open a window');
});

test('the last line of a log names the reason',()=>{
  assert.equal(cause('$ terraform apply\nApply complete!\n\nThe workers did not come to rest.\n'),'The workers did not come to rest.');
  assert.equal(cause(''),'');
  assert.equal(cause(undefined),'');
});

test('each sentence has its twins, with the same numbers and names',()=>{
  assert.ok(twins.size>120,`only ${twins.size} sentences`);
  // The number of a pod or of a start is a word of its own in Turkish, so only the digits count.
  const numbers=text=>(text.match(/\d+/g)??[]).sort().join(), signs=text=>(text.match(/[✓✗]/g)??[]).join();
  for(const [text,own] of twins)for(const language of OFFERED){
    assert.ok(typeof own[language]==='string'&&(own[language]||!text),`"${text}" has no twin in ${language}`);
    assert.doesNotMatch(own[language],language==='de'?RegExp(ODD.source.replace('\\bnull\\b|','')):ODD,own[language]);
    assert.equal(numbers(own[language]),numbers(text),`${text} | ${own[language]}`);
    assert.equal(signs(own[language]),signs(text),own[language]);
  }
  assert.ok(OFFERED.every(language=>LANGUAGES[language]));
});
