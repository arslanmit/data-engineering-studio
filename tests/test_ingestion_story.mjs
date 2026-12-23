// Check what the ingestion page says about every recorded choice.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {story,decisions,crashMap,lesson,outcome,original,compare,payload,statements,cause,times} from '../site/ingestion-story.js';

const read=path=>readFileSync(new URL('../'+path,import.meta.url),'utf8');
const evidence=JSON.parse(read('docs/evidence/ingestion.json'));
const feed=read('workspace_runner/fixtures/rewards/input/deliveries.jsonl').trim().split('\n').map(line=>JSON.parse(line));
const find=request=>evidence.matrix.find(({request:r})=>Object.entries(request).every(([name,value])=>r[name]===value));
const calm={rate_limit:false,repeated_page:false,crash:false,save_cursor:'after_data',dedupe_key:'event_id'};

test('every step can be told and the last one shows the published result',()=>{
  for(const run of evidence.matrix){
    const steps=story(run,feed), name=JSON.stringify(run.request), last=steps.at(-1);
    assert.equal(last.saved.join(),run.datasets.awards.map(row=>row.event_id).sort().join(),name);
    assert.equal(last.place,feed.length,name);
    assert.ok(last.database.startsWith(run.verdict.observed.points+' points'),name);
    const gaps=feed.map(row=>row.event_id).filter(id=>!last.saved.includes(id));
    assert.deepEqual([...new Set(gaps)],run.verdict.missing,name);
    for(const step of steps){
      assert.ok(['service','worker','database'].includes(step.lane),name);
      for(const text of [step.told,step.service,step.worker,step.database])assert.doesNotMatch(text,/undefined|NaN|null|  /,name);
    }
    assert.equal(steps.filter(step=>step.told.includes('What if the worker dies now?')).length,Number(run.request.crash),name);
    assert.equal(steps.filter(step=>step.told.startsWith('The worker is killed.')).length,Number(run.request.crash),name);
  }
});

test('the picture after a kill comes from the database and not from the worker',()=>{
  const run=structuredClone(find({...calm,crash:true})), {timeline}=run.datasets, killed=timeline.findIndex(row=>row.event==='found');
  timeline.splice(timeline.findLastIndex((row,index)=>index<killed&&row.event==='saved'),1); // It died before it could log this.
  const step=story(run,feed).find(({told})=>told.startsWith('The worker is killed.'));
  assert.deepEqual(step.saved,['A','B','C']);
});

test('sentences claim only what the run observed',()=>{
  for(const run of evidence.matrix){
    const said=decisions(run).map(([,text])=>text).join(' '), {missing,duplicated}=run.verdict, name=JSON.stringify(run.request);
    assert.doesNotMatch(said,/undefined|NaN/,name);
    assert.equal(said.includes('No worker died'),!run.request.crash,name);
    if(said.includes('no replay can repair this'))assert.ok(missing.includes('C'),name);
    if(said.includes('dropped B'))assert.ok(missing.includes('B'),name);
    if(said.includes('more than once'))assert.ok(duplicated.length>0&&said.includes(duplicated[0]),name);
    if(said.includes('correct total'))assert.ok(run.verdict.exactly_once,name);
    assert.equal(said.includes('429 cost 1.'),run.request.rate_limit,name);
  }
});

test('a changed program, feed or setting gets no ready-made explanation',()=>{
  const recorded=evidence.matrix[0], changed=change=>{
    const run=structuredClone(evidence.matrix[40]);
    change(run.attempt.manifest);
    return original(run,recorded);
  };
  assert.ok(evidence.matrix.every(run=>original(run,recorded)));
  assert.equal(changed(manifest=>{manifest.code.digest='sha256:0';}),false);
  assert.equal(changed(manifest=>{manifest.input.digest='sha256:0';}),false);
  assert.equal(changed(manifest=>{manifest.parameters.page_size=1;}),false);
});

test('sentences also fit pages of other sizes and contradictions',()=>{
  const row=(event,facts)=>({at_ms:0,actor:'worker',event,...facts}), tell=(...timeline)=>story({request:calm,datasets:{timeline}},feed).map(({told})=>told);
  const sent=row('answer',{request:1,status:200,deliveries:['C'],next_cursor:'after-1',has_more:false});
  assert.match(tell(sent,row('next'))[1],/^C is saved\. There is still no cursor\./);
  assert.match(tell(row('found',{awards:[],cursor:''}))[0],/The page stays saved\. There is still no cursor\.$/);
  assert.equal(tell(row('saved',{received:['B','C'],added:['C'],withdrawn:['B']}))[0],
    'The page is saved. It adds C. It withdraws B, because the deliveries contradict each other. There is still no cursor.');
});

test('a merge is compared by its events and not by its totals',()=>{
  assert.deepEqual(compare(['C','B','A'],feed),{right:true,wanted:'A, B and C',got:'A, B and C'});
  // Two awards for A and none for B also make 3 awards, 2 players and 25 points.
  assert.deepEqual(compare(['A','A','C'],feed),{right:false,wanted:'A, B and C',got:'A ×2 and C'});
  assert.deepEqual(compare(['B','C'],[...feed,{...feed[0],points:9}]),{right:true,wanted:'B and C',got:'B and C'});
  assert.equal(compare([],feed).got,'nothing');
});

test('the order of the names in a delivery means nothing',()=>{
  const turned=Object.fromEntries(Object.entries(feed[2]).reverse());
  assert.equal(compare(['A','B','C'],[feed[0],feed[1],turned,feed[3]]).right,true);
  assert.equal(payload(turned),payload(feed[0]));
  for(const [name,value] of Object.entries(feed[0]))if(name!=='ingested_at')assert.notEqual(payload({...feed[0],[name]:value+1}),payload(feed[0]),name);
});

test('a script is split only where a statement ends',()=>{
  assert.equal(statements(read('ingestion/project/increment.sql')).length,5);
  assert.deepEqual(statements("SELECT ';' ; -- a; b\n/* c; */ SELECT 2;; -- only; words").map(part=>part.trim()),["SELECT ';'",'-- a; b\n/* c; */ SELECT 2']);
  assert.deepEqual(statements(' '),[]);
});

test('the cause of a failure is the first error in the log',()=>{
  assert.equal(cause('Traceback:\n  File "worker.py"\nsqlite3.OperationalError: near "INSRT": syntax error\nTraceback:\nRuntimeError: Worker 1 ended with status 1.\n'),'sqlite3.OperationalError: near "INSRT": syntax error');
  assert.equal(cause('a note\n'),'');
});

test('outcomes separate the four results',()=>{
  const seen=times(evidence.matrix.map(({verdict})=>outcome(verdict)));
  assert.deepEqual(seen,{exact:20,missing:30,duplicated:20,both:2});
  assert.equal(outcome({exactly_once:false,missing:[],duplicated:[]}),'wrong');
});

test('the crash map shows the gap of each order',()=>{
  const text=({rows})=>rows.map(({cells})=>cells.map(cell=>cell.text).join(' | '));
  const map=crashMap(evidence,{...calm,crash:true},feed);
  assert.deepEqual(text(map),['25 ✓ | 25 ✓ | 25 ✓','25 ✓ | 25 ✓ | 25 ✓','25 ✓ | Cannot happen | 17: no B','25 ✓ | 25 ✓ | 25 ✓','25 ✓ | Cannot happen | 16: no C']);
  assert.deepEqual(map.rows.map(({cells})=>cells.findIndex(cell=>cell.now)),[-1,-1,-1,-1,0]);
  assert.ok(map.total.every(count=>count>=30));
  assert.match(lesson(map,'event_id'),/after \d+ of \d+ kills/);
  const open=crashMap(evidence,{...calm,crash:true,save_cursor:'with_data'},feed);
  assert.equal(open.rows[3].cells[1].now,true);
  const none=crashMap(evidence,{...calm,dedupe_key:'none'},feed);
  assert.deepEqual(none.changed.map(Boolean),[true,false,true]);
  assert.equal(none.rows[2].cells[0].text,'49: A ×3, B ×2');
  assert.ok(none.rows.every(({cells})=>cells.every(cell=>!cell.now)));
});
