// Check what the metrics page says about every recorded choice, in each language.
// The site build works out what both reports had to show, so these tests ask it for its data. They need Python, but no container.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import test from 'node:test';
import {fileURLToPath} from 'node:url';
import * as story from '../site/metrics-story.js';
import {CASES,OUTCOMES,apart,arrivals,between,cause,check,day,designMap,grids,hidden,later,original,outcome,points,query,ratio,recorded,steps,tables,totals,unlike} from '../site/metrics-story.js';
import {OFFERED} from '../site/languages.js';

const root=fileURLToPath(new URL('..',import.meta.url)), local=root+'.venv/bin/python';
const python=code=>JSON.parse(execFileSync(existsSync(local)?local:'python',['-c',code],{cwd:root,encoding:'utf8',maxBuffer:2**26}));
const page=python('import json\nfrom scripts.build_site import metrics_page\nprint(json.dumps(metrics_page()))');
const {choices}=page, requests=choices.clock.flatMap(clock=>CASES.flatMap(([split_refund,late_refund])=>Object.keys(choices.day).flatMap(day=>
  Object.keys(choices.refunds).flatMap(refunds=>choices.export.map(mode=>({clock,split_refund,late_refund,day,refunds,export:mode}))))));
const safe={clock:'istanbul',split_refund:true,late_refund:true,day:'utc',refunds:'award_day',export:'replace'}, at=change=>recorded(page,{...safe,...change});
const ODD=/undefined|NaN|null|\[object|  |\.\./;

/* Every sentence comes as {en, de, tr}. These tests read the English one. Its twins wait here for the last test. */
const twins=new Map();
const english=value=>{
  if(!value||typeof value!=='object')return value;
  if('en' in value&&'de' in value){twins.set(value.en,value);return value.en;}
  return Array.isArray(value)?value.map(english):Object.fromEntries(Object.entries(value).map(([name,part])=>[name,english(part)]));
};
const [told,answers,lesson,decisions]=['told','answers','lesson','decisions'].map(name=>(...input)=>english(story[name](...input)));

test('every recorded choice can be told, and its verdict is the one of the host',()=>{
  assert.equal(requests.length,128);
  const seen={};
  for(const request of requests){
    const run=recorded(page,request), name=JSON.stringify(request), last=run.steps.at(-1), found=outcome(last);
    assert.equal(run.steps.length,4,name);
    assert.equal(page.outcomes.find(row=>Object.entries(request).every(([key,value])=>row[key]===value)).found,found,name);
    seen[found]=(seen[found]??0)+1;
    run.steps.forEach((step,index)=>{
      const text=told(run.steps,index);
      assert.doesNotMatch(text,ODD,name);
      assert.equal(text.includes('The file says the same.'),!step.file.differences.length,name);
      assert.equal(/changes|disappear/.test(text),index>0&&[...run.steps[index-1].sql].some(row=>!step.sql.some(now=>now.cohort_day===row.cohort_day&&now.day_number===row.day_number&&now.net_points===row.net_points&&now.awards===row.awards)),name+text);
    });
    // The page compares the reports itself. The reconciliation of the project names the same days and cohorts.
    const {days,cohorts}=between(last), named=last.file.differences.map(({cohort_day,day_number})=>day_number===null?cohort_day:`${cohort_day}/${day_number}`);
    assert.deepEqual(new Set([...days,...cohorts]),new Set(named),name);
    assert.deepEqual(unlike(last.total,totals(last.sql)),[],name+': no design of the exercise reports other totals than its days');
    const [compare,...tests]=answers(last);
    assert.equal(compare[1].ok,!last.file.differences.length,name);
    // One more test fails with some designs. No question asks for it, because the others have found the mistake already.
    assert.equal(tests.filter(([,{ok}])=>!ok).length,last.build.failed_tests.filter(test=>test!=='each_day_shows_its_awards').length,name);
    assert.equal(answers(last).every(([,{ok}])=>ok),found==='right',name+': a wrong report must be noticed, and a right one never');
    assert.doesNotMatch(lesson(run),/Only the questions.*Another test/,name+': it is not only the questions if another test finds the mistake as well');
    assert.doesNotMatch([lesson(run),...decisions(run).flat(),...answers(last).flat().map(part=>part.text??part)].join(' '),ODD,name);
  }
  assert.deepEqual(seen,{right:51,file:29,both:29,apart:19});
});

test('the safe design is told build by build',()=>{
  const run=at({});
  assert.deepEqual(run.steps.map((_,index)=>told(run.steps,index)),[
    'Build 1 reads loads 1 to 8. Both reports begin here. The file says the same.',
    'Build 2 reads load 9. In SQL, only new days are added. The file says the same.',
    'Build 3 reads load 10. In SQL, only new days are added. The file says the same.',
    'Build 4 reads load 11. SQL changes a day that it has shown before: the cohort of 4 January has 0 instead of 4 points left from 4 January. The file says the same.']);
  assert.match(lesson(run),/Nothing is noticed, and nothing is wrong/);
  assert.deepEqual(totals(run.steps.at(-1).file.rows),run.steps.at(-1).right.cohort_total);
  assert.deepEqual(run.steps.at(-1).total.map(row=>[row.cohort_day,row.players,row.net_points,row.net_points_per_player]),[['2026-01-04',1,8,8],['2026-01-05',2,30,15],['2026-01-07',1,7,7]]);
});

test('SQL can report a wrong total although each of its days is right',()=>{
  const run=at({}), wrong=(last,change)=>({...last,total:last.total.map((row,index)=>index?row:{...row,...change})});
  for(const change of [{net_points:13},{players:2}]){
    const last=wrong(run.steps.at(-1),change);
    assert.equal(outcome(last),'sql',JSON.stringify(change));
    assert.equal(answers(last)[0][1].text,'The same on every day, but the totals of 1 cohort differ');
    const all=[...run.steps.slice(0,3),last];
    assert.match(lesson({...run,steps:all}),/this time SQL is wrong and not the file/);
    assert.match(told(all,3),/The file has the same days, but SQL reports other totals for 1 cohort\.$/);
  }
  // Nobody compares the points per player with the file, because it does not hold them.
  for(const each of [4,null]){
    const last=wrong(run.steps.at(-1),{net_points_per_player:each});
    assert.deepEqual([outcome(last),answers(last)[0][1].text],['sql','The same on every day and in every total']);
    assert.match(told([...run.steps.slice(0,3),last],3),/The file says the same\.$/);
  }
  const {steps:late}=at({refunds:'arrival_day'});
  assert.deepEqual([outcome(late.at(-1)),outcome(wrong(late.at(-1),{net_points:13}))],['both','apart']);
  assert.equal(outcome({...run.steps.at(-1),total:[]}),'sql');
  // A second row for the same cohort is wrong, whatever the first one says.
  const {total}=run.steps.at(-1), twice=[{...total[0],net_points:12},...total];
  assert.deepEqual([outcome({...run.steps.at(-1),total:twice}),outcome({...run.steps.at(-1),total:[...total,total[0]]})],['sql','sql']);
  // Two sides that divide for themselves may differ in the last digit of a ratio, and in nothing else.
  const third=[{cohort_day:'2026-01-04',players:3,awards:3,gross_points:10,refunded_points:0,net_points:10,net_points_per_player:10/3}];
  assert.deepEqual([unlike(third,[{...third[0],net_points_per_player:3.3333333333333335+4e-16}]),unlike(third,[{...third[0],net_points_per_player:3.33}])],[[],['2026-01-04']]);
});

test('the page compares two reports as the project does',()=>{
  // Small tables. A day or a total of SQL can be missing, stand there twice or hold no number.
  const cases=python(`import json, random
from metrics.reconcile import NUMBERS, differences
rng, cases = random.Random(7), []
def changed(rows):
    kind, place = rng.choice(["same", "same", "lost", "equal", "other", "number", "empty"]), rng.randrange(len(rows))
    row, metric = rows[place], rng.choice(NUMBERS)
    other = {**row, metric: None if kind == "empty" else (row[metric] or 0) + 1}
    return [*rows[:place], *{"same": [row], "lost": [], "equal": [row, row], "other": [other, row]}.get(kind, [other]), *rows[place + 1:]]
for _ in range(400):
    file = [{"cohort_day": f"2026-01-0{cohort}", "day_number": day, **{metric: rng.randrange(3) for metric in NUMBERS}}
            for cohort in (4, 5) for day in range(3) if rng.random() < .7] or [{"cohort_day": "2026-01-04", "day_number": 0, **dict.fromkeys(NUMBERS, 1)}]
    totals = []
    for cohort in sorted({row["cohort_day"] for row in file}):
        rows = [row for row in file if row["cohort_day"] == cohort]
        first = [row["players"] for row in rows if row["day_number"] == 0]
        totals.append({"cohort_day": cohort, **{metric: sum(row[metric] for row in rows) for metric in NUMBERS}, "players": sum(first) if first else None})
    report = {"cohort_day": changed(file), "cohort_total": changed(totals)}
    names = {row["cohort_day"] if row["day_number"] is None else f"{row['cohort_day']}/{row['day_number']}" for row in differences(report, file)}
    cases.append({"report": report, "rows": file, "names": sorted(names)})
print(json.dumps(cases))`);
  for(const {report:{cohort_day,cohort_total},rows,names} of cases){
    const {days,cohorts}=between({sql:cohort_day,total:cohort_total,file:{rows}});
    assert.deepEqual([...days,...cohorts].sort(),names,JSON.stringify([cohort_day,cohort_total,rows]));
  }
  const quiet=cases.filter(({names})=>!names.length).length;
  assert.ok(quiet>50&&quiet<350,`${quiet} of 400 pairs of reports agree`);
});

test('a name that stands there twice counts once',()=>{
  const change=(index,edit)=>{const run=structuredClone(at({}));edit(run.steps[index]);return run;};
  for(const place of [0,1]){
    const run=change(3,step=>step.total.splice(place,0,{...step.total[0],net_points:12})), last=run.steps[3];
    assert.deepEqual([outcome(last),story.unlikeSums(last.total,last.right.cohort_total),answers(last)[0][1].text],['sql',['2026-01-04'],'The same on every day, but the totals of 1 cohort differ']);
    assert.match(told(run.steps,3),/SQL reports other totals for 1 cohort\.$/);
  }
  // The comparison puts each number of SQL beside the one of the file, so it overlooks an equal row. A test of the project does not.
  const equal=change(3,step=>{step.total.push(step.total[0]);step.build.failed_tests=['unique_cohort_total_cohort_day'];}), {build}=equal.steps[3];
  assert.deepEqual([outcome(equal.steps[3]),answers(equal.steps[3])[0][1].text],['sql','The same on every day and in every total']);
  assert.match(told(equal.steps,3),/The file says the same\.$/);
  assert.equal(lesson(equal),'Only another test of the project finds a problem: unique_cohort_total_cohort_day.');
  build.failed_tests.push('cohorts_add_up');
  assert.equal(lesson(equal),'Comparing the two reports finds nothing, although SQL has a mistake that the file does not have. The questions about the star schema find it. Another test of the project fails as well: unique_cohort_total_cohort_day.');
  build.failed_tests.shift();
  assert.match(lesson(equal),/Only the questions about the star schema find it\.$/);
  // The table shows both rows of a day, and the sentence says the same.
  const split=change(2,({sql})=>sql.push({...sql.find(row=>row.cohort_day==='2026-01-05'),net_points:99})), [,cohort]=grids(split.steps,2).reports[0].cohorts;
  assert.deepEqual([apart(split.steps[2].sql,split.steps[2].right.cohort_day),cohort.cells.find(cell=>cell).rows.map(row=>row.net_points)],[['2026-01-05/0'],[22,99]]);
  assert.match(told(split.steps,2),/the cohort of 5 January has 22 \+ 99 instead of 22 points left from 5 January\. The file differs from SQL in 1 cell\.$/);
});

test('the table and the sentences write the same numbers',()=>{
  const change=edit=>{const run=structuredClone(at({}));edit(run.steps[3].sql,run.steps[3].sql[0]);return run;}, head=run=>grids(run.steps,3).reports[0].cohorts[0].players;
  // An empty value is not 0, and a row that stands there twice does not double the players.
  for(const [edit,players] of [[()=>{},1],[(_,row)=>{row.players=null;},'–'],[rows=>rows.push(rows[0]),1],[rows=>rows.push({...rows[0],players:3}),'1 + 3'],[rows=>rows.shift(),undefined]])
    assert.equal(head(change(edit)),players);
  for(const [points,text] of [[null,'–'],[-3,'−3']]){
    const run=change((_,row)=>{row.net_points=points;});
    assert.equal(story.left(grids(run.steps,3).reports[0].cohorts[0].cells[0].rows),text);
    assert.ok(told(run.steps,3).includes(`has ${text} instead of 4 points left from 4 January.`));
  }
  assert.equal(story.left([]),'–');
});

test('two reports that lost the same first day agree',()=>{
  const run=structuredClone(at({})), last=run.steps[3], [first]=last.sql;
  for(const rows of [last.sql,last.file.rows])rows.shift();
  Object.assign(last.total[0],{players:null,net_points_per_player:null},Object.fromEntries(['awards','gross_points','refunded_points','net_points'].map(name=>[name,last.total[0][name]-first[name]])));
  last.build.failed_tests=['cohorts_add_up'];
  // Nobody knows the size of that cohort any more, and an unknown number is not 0.
  assert.deepEqual(totals(last.file.rows)[0],last.total[0]);
  assert.deepEqual([outcome(last),answers(last)[0][1].text,grids(run.steps,3).reports.map(({cohorts:[{players}]})=>players)],['both','The same on every day and in every total',[undefined,undefined]]);
  assert.match(lesson(run),/^Comparing the two reports finds nothing, because both read the same definition.*Only the questions/);
});

test('unsafe choices are blamed for what they do, and only then',()=>{
  const said=change=>{const run=at(change);return decisions(run).map(([,text])=>text).join(' ')+' '+lesson(run);};
  for(const [change,words,surprise] of [
    [{day:'session'},/In Istanbul it is already 02:59:30 on 5 January/,{clock:'utc'}],[{refunds:'arrival_day'},/4 January keeps 4 points/,{late_refund:false}],
    [{refunds:'join_first'},/Award H meets two refunds/,{split_refund:false}],[{refunds:'drop_award'},/player 5 now starts on 6 January/,{late_refund:false}],[{export:'append'},/the late refund does not change it any more/,{late_refund:false}]]){
    assert.match(said(change),words);
    assert.doesNotMatch(said({...change,...surprise}),words);
    assert.match(said({...change,...surprise}),/this mistake does not show/);
  }
  assert.match(said({refunds:'arrival_day'}),/Comparing the two reports finds nothing/);
  // One mistake can stay hidden while another one shows, so no sentence about one choice speaks for the whole report.
  for(const request of requests)assert.doesNotMatch(decisions(recorded(page,request)).map(([,text])=>text).join(' '),/nobody notices/);
  // On the clock of Istanbul, award D stands on 5 January in the file.
  assert.match(said({day:'session',export:'append'}),/5 January is long written/);
  assert.match(said({export:'append'}),/4 January is long written/);
  // On the clock of Istanbul the file is complete, and still not what SQL shows.
  assert.match(said({day:'session'}),/but with the days of its own computer/);
  assert.match(said({day:'session',clock:'utc'}),/No row of the file is older than this build/);
  assert.match(said({export:'append'}),/The comparison is enough here/);
  assert.match(said({export:'append',refunds:'drop_award'}),/repairing the file would not be enough/);
  // Both write the refund on 8 January, so a job that only adds new days misses nothing.
  assert.equal(outcome(at({refunds:'arrival_day',export:'append'}).steps.at(-1)),'both');
});

test('a total can hide wrong days',()=>{
  const last=at({refunds:'arrival_day'}).steps.at(-1);
  assert.deepEqual(last.total.map(row=>row.net_points),last.right.cohort_total.map(row=>row.net_points));
  assert.deepEqual(apart(last.sql,last.right.cohort_day).sort(),['2026-01-04/0','2026-01-04/4']);
  assert.ok(hidden(last)&&!hidden(at({}).steps.at(-1))&&!hidden(at({refunds:'join_first'}).steps.at(-1)));
  // Two totals for one cohort do not look right, even if both are.
  assert.ok(!hidden({...last,file:{...last.file,rows:null},total:[...last.total,last.total[0]]}));
});

test('both tables keep their rows and columns, and mark what is new, different and wrong',()=>{
  for(const request of requests){
    const {steps:all}=recorded(page,request), shape=index=>{const {days,reports}=grids(all,index);return JSON.stringify([days,reports.map(({cohorts})=>cohorts.map(({cohort})=>cohort))]);};
    for(let index=0;index<all.length;index++){
      assert.equal(shape(index),shape(0));
      const {reports}=grids(all,index), [sql,file]=reports.map(({cohorts})=>cohorts.flatMap(({cohort,cells})=>cells.map((cell,column)=>[`${cohort} ${column}`,cell])).filter(([,cell])=>cell));
      assert.equal(sql.filter(([,cell])=>cell.rows.length===1).length,all[index].sql.length);
      assert.equal(file.filter(([,cell])=>cell.rows.length===1).length,all[index].file.rows.length);
      assert.equal(sql.filter(([,cell])=>cell.differs).length,apart(all[index].sql,all[index].file.rows).length);
      assert.equal(sql.filter(([,cell])=>cell.wrong).length,apart(all[index].sql,all[index].right.cohort_day).length);
    }
  }
  const [{cohorts}]=grids(at({}).steps,3).reports, row=cohorts[0];
  assert.deepEqual(row.cells.map(cell=>cell&&[cell.number,cell.rows[0].net_points,cell.fresh]),[[0,0,true],null,[2,6,false],null,[4,2,true]]);
});

test('each build shows the awards and refunds of its loads',()=>{
  const run=at({}), names=index=>{const {awards,refunds}=arrivals(run,run.steps,index);return [awards.map(row=>row.event_id).join(''),refunds.map(row=>row.refund_id).join(' ')];};
  assert.deepEqual([0,1,2,3].map(names),[['ABDE',''],['GF','R1'],['JH','R2 R3'],['I','R5']]);
  assert.deepEqual(arrivals(at({split_refund:false,late_refund:false}),run.steps,2).refunds.map(row=>[row.refund_id,row.points]),[['R4',5]]);
});

test('all designs are compared under the same events',()=>{
  const map=designMap(page,{...safe,refunds:'join_first'}), cells=map.flatMap(row=>row.cells);
  assert.equal(cells.length,16);
  assert.deepEqual(cells.filter(({chosen})=>chosen).map(({found})=>found),['both']);
  assert.equal(cells.filter(({found})=>found==='right').length,1);
  assert.equal(designMap(page,{clock:'utc',split_refund:false,late_refund:false}).flatMap(row=>row.cells).filter(({found})=>found==='right').length,16);
});

test('a run on this computer reads like the recorded one',()=>{
  const fresh=python(`import json, tempfile
from unittest.mock import patch
from metrics import lab
from tests.metrics_support import local, pinned, removed
from workspace_runner import runs
from workspace_runner.lab import parameters_file
from workspace_runner.store import Workspace
with patch("workspace_runner.container.remove", removed), patch("workspace_runner.container.pin", pinned), tempfile.TemporaryDirectory() as root:
    project = Workspace(root).create("story", lab.project_files(), lab.LIMITS)
    settings = {**json.loads(lab.project_files()["parameters.json"]), "export": "append", "refunds": "join_first"}
    project.write("parameters.json", parameters_file(**settings))
    runs.execute(project, runner=local)
    manifest, source, datasets = project.snapshot()
    print(json.dumps({"manifest": manifest, "datasets": datasets, "summary": lab.MetricsLab.summary(None, source, datasets)}))`);
  const run={request:fresh.manifest.parameters,attempt:{manifest:fresh.manifest},steps:steps(fresh.datasets,fresh.summary)}, same=at({export:'append',refunds:'join_first'});
  assert.deepEqual(run.steps.map((_,index)=>told(run.steps,index)),same.steps.map((_,index)=>told(same.steps,index)));
  assert.deepEqual(run.steps.map(outcome),same.steps.map(outcome));
  assert.deepEqual([fresh.summary.fct_award,fresh.summary.refund],[same.fct_award,same.refund]);
  assert.ok(original(run,page));
  for(const part of ['code','input']){
    const other=structuredClone(run);
    other.attempt.manifest[part].digest='sha256:0';
    assert.equal(original(other,page),false);
  }
  for(const change of [{fault:'gross_total'},{clock:'kolkata'}]){
    const other=structuredClone(run);
    Object.assign(other.attempt.manifest.parameters,change);
    assert.equal(original(other,page),false,'somebody has set something that the form does not offer');
  }
});

test('changed programs are told as well',()=>{
  const change=edit=>{const run=structuredClone(at({}));edit(run.steps);return run;};
  const lost=change(all=>{all.at(-1).file={text:'nonsense',rows:null,problem:'Its columns are nonsense.',differences:[]};});
  assert.equal(outcome(lost.steps.at(-1)),'file');
  assert.match(told(lost.steps,3),/Nobody can read the file/);
  assert.equal(answers(lost.steps.at(-1))[0][1].text,'The file cannot be read');
  // The questions of the page do not ask for every test of the project.
  const warned=change(all=>{all.at(-1).build.failed_tests=['refunds_fit_their_awards'];});
  assert.equal(lesson(warned),'Both reports fit the raw rows. Only another test of the project finds a problem: refunds_fit_their_awards.');
  const shifted=change(all=>{const last=all.at(-1);for(const rows of [last.sql,last.file.rows]){rows[1].awards++;rows[2].awards--;}last.build.failed_tests=['each_day_shows_its_awards'];});
  assert.equal(lesson(shifted),'Only another test of the project finds a problem: each_day_shows_its_awards.');
  const besides=change(all=>{const last=all.at(-1);last.file.rows.pop();last.build.failed_tests=['refunds_fit_their_awards'];});
  assert.match(lesson(besides),/^The comparison is enough here.*Another test of the project fails as well: refunds_fit_their_awards\.$/);
  // The file does not hold the points per player, so the comparison cannot find a wrong ratio.
  const divided=change(all=>{const last=all.at(-1);last.total=last.total.map(row=>({...row,net_points_per_player:99}));last.build.failed_tests=['ratios_come_from_the_totals'];});
  assert.equal(outcome(divided.steps.at(-1)),'sql');
  assert.match(told(divided.steps,3),/The file says the same\./);
  assert.equal(lesson(divided),'Only another test of the project finds a problem: ratios_come_from_the_totals.');
  // A refund that waits for its award, and an award that counted only until another delivery contradicted it.
  const waiting=structuredClone(at({})), late=waiting.refund[0];
  for(const step of [0,1,2])waiting.steps[step].refund=waiting.steps[step].refund.map(row=>row.refund_id===late.refund_id?{...row,state:'no award'}:row);
  const chips=index=>arrivals(waiting,waiting.steps,index).refunds.map(({refund_id,state,waited})=>[refund_id,state,waited]);
  assert.deepEqual([chips(1),chips(2),chips(3)],[[['R1','no award',false]],[['R2','counts',false],['R3','counts',false]],[['R1','counts',true],['R5','counts',false]]]);
  const gone=structuredClone(at({}));
  gone.arrived=[...gone.fct_award,{...gone.fct_award[0],event_id:'Z',load:9}];
  assert.ok(arrivals(gone,gone.steps,1).awards.some(row=>row.event_id==='Z'));
  const again=change(all=>{all[3].sql=structuredClone(all[2].sql);});
  assert.match(told(again.steps,3),/SQL shows the same days as before\./);
  const lostDay=change(all=>{all[3].sql.shift();});
  assert.match(told(lostDay.steps,3),/SQL no longer shows 4 January in the cohort of 4 January\./);
  const nothing=change(all=>{all[3].sql=structuredClone(all[2].sql);all[3].sql[0].awards++;});
  assert.match(told(nothing.steps,3),/SQL changes a day that it has shown before: 4 January in the cohort of 4 January\. The points that are left stay the same\./);
  const both=change(all=>{all.at(-1).file.rows=null;all.at(-1).sql=[];});
  assert.equal(outcome(both.steps.at(-1)),'apart');
  assert.match(told(both.steps,3),/The cohorts of 4 January, 5 January and 7 January disappear from SQL/);
  const empty=change(all=>{for(const step of all){step.sql=[];step.file.rows=[];step.right.cohort_day=[];}});
  assert.deepEqual([outcome(empty.steps[0]),grids(empty.steps,0).days],['right',[]]);
  const hollow=change(all=>{all.at(-1).sql[0].net_points=null;});
  assert.equal(outcome(hollow.steps.at(-1)),'sql');
  assert.doesNotMatch(told(hollow.steps,3),ODD);
  const twice=change(all=>{all.at(-1).sql.push({...all.at(-1).sql[0],net_points:99});}), [first]=grids(twice.steps,3).reports[0].cohorts;
  assert.deepEqual([first.cells[0].rows.map(row=>row.net_points),first.cells[0].wrong,first.cells[0].differs,first.cells[2].wrong],[[0,99],true,true,false]);
  const odd=change(all=>{all.at(-1).sql.push({cohort_day:'soon',day_number:1,players:1,awards:1,gross_points:1,refunded_points:0,net_points:1,build:4});});
  assert.ok(grids(odd.steps,3).reports[0].cohorts.some(({cohort})=>cohort==='soon'));
  assert.deepEqual([day('soon').en,later('soon',3),later('2026-01-31',1),ratio(undefined).en,ratio(40/3).de,points(1).en,points(1).de],['soon','soon','2026-02-01','–','13,33','1 point','1 Punkt']);
});

test('the browser gets the definition of the run without dbt',()=>{
  const files=Object.fromEntries(Object.entries(page.sources).map(([name,body])=>[name.replace('project/',''),body]));
  for(const zone of Object.keys(choices.day))for(const refunds of Object.keys(choices.refunds)){
    const sql=query(files,choices,{day:zone,refunds,build:4});
    assert.doesNotMatch(sql,/\{\{|\}\}|time zone/,`${zone} ${refunds}`);
    assert.match(sql,/cast\(event_time as date\) as award_day/);
    assert.match(sql,/from fct_award/);
    assert.match(sql,/4 as build/);
  }
  assert.match(query(files,choices,{day:'utc',refunds:'join_first'}),/select event_id, points\n/);
  assert.match(query({...files,'macros/day_of.sql':"{% macro day_of(moment) -%}\n    date_trunc('day', {{ moment }})::date\n{%- endmacro %}"},choices,safe),/date_trunc\('day', event_time\)::date as award_day/);
  const script=tables(at({}));
  assert.equal(script.length,4);
  assert.match(script[1],/'D', 5, 4, '2026-01-04T23:59:30', '2026-01-04'/);
  assert.match(tables({fct_award:[{event_id:"it's",player:1,points:2,event_time:'2026-01-04T00:00:00Z',date_key:null}],refund:[]})[1],/'it''s', 1, 2, '2026-01-04T00:00:00', NULL/);
});

test('an own query is judged by its rows',()=>{
  const {right:{cohort_day:right}}=at({}).steps.at(-1), columns=['cohort_day','day_number',...story.METRICS], rows=right.map(row=>columns.map(name=>String(row[name])));
  const say=answer=>english(check(answer,right));
  assert.deepEqual(say({columns,rows:rows.toReversed()}),{ok:true,text:'Every one of the 7 rows is right.'});
  assert.equal(say({columns:[...columns,'more'].toReversed(),rows:rows.map(row=>[...row,'x'].toReversed())}).ok,true);
  assert.deepEqual(say({columns,rows:rows.slice(1)}),{ok:false,text:'1 row is not right yet.'});
  assert.deepEqual(say({columns,rows:[...rows,rows[0],rows[0]]}),{ok:false,text:'2 rows are not right yet.'});
  assert.equal(say({columns,rows:[]}).text,'7 rows are not right yet.');
  for(const nothing of [null,'','  ','0x0','false'])assert.equal(say({columns,rows:rows.map(row=>row.map(value=>value==='0'?nothing:value))}).ok,false,`${nothing} is no zero`);
  assert.equal(say({columns,rows:rows.map(row=>row.map((value,index)=>index?value+'.00':value))}).ok,true,'DuckDB writes decimals this way');
  assert.match(say({columns:columns.slice(2),rows:[]}).text,/These columns are missing: cohort_day, day_number\./);
});

test('the cause of a failure is the last error in the log',()=>{
  assert.equal(cause('Traceback\nKeyError: 1\nTraceback\nRuntimeError: Build 4 is not published.\n'),'RuntimeError: Build 4 is not published.');
  assert.equal(cause('no error here'),'');
});

test('every sentence of the tests above has a twin in each language, without an English word',()=>{
  english(OUTCOMES);
  assert.ok(twins.size>60,`only ${twins.size} sentences`);
  // Names of awards and tools are the same in each language, and engineers use some English words in German as well.
  const names='a b c d f g h i j sql utc dbt istanbul cohort_day day_number each_day_shows_its_awards refunds_fit_their_awards ratios_come_from_the_totals unique_cohort_total_cohort_day',more={de:'an build builds cast computer definition hat in join load loads problem session so test was',tr:'an on'};
  const words=text=>text.toLowerCase().match(/[\p{L}_]+/gu)??[];
  for(const code of OFFERED.slice(1)){
    const same=new Set(`${names} ${more[code]??''}`.split(' '));
    for(const [en,{[code]:twin=''}] of twins){
      assert.equal(Boolean(twin.trim()),Boolean(en),`"${en}" has no twin in "${code}"`);
      assert.doesNotMatch(twin,/undefined|NaN|\[object|  /,en);
      assert.deepEqual(words(twin).filter(word=>words(en).includes(word)&&!same.has(word)),[],`"${twin}" still has English words`);
    }
  }
});
