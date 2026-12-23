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

const row=(event,facts)=>({at_ms:0,actor:'worker',event,...facts});
const steps=(timeline,{quarantine=[],rows=feed}={})=>story({request:calm,datasets:{timeline,quarantine}},rows);

test('sentences also fit pages of other sizes',()=>{
  const sent=row('answer',{request:1,status:200,deliveries:['C'],next_cursor:'after-1',has_more:false});
  assert.match(steps([sent,row('next')])[1].told,/^C is saved\. There is still no cursor\./);
  assert.equal(steps([{...sent,fault:'cut_off'}])[0].told,'The service breaks off its answer to request 1.');
  assert.match(steps([{...sent,fault:'older_page'}])[0].told,/but the service sends C again\.$/);
});

test('a death is told as it happened',()=>{
  const found=row('found',{awards:[],cursor:'after-2'}), ended=status=>row('ended',{status}), told=(...rows)=>steps(rows).at(-1).told;
  assert.equal(told(row('next'),ended(-9),found),'The worker is killed. The page stays saved. The cursor still says after-2.');
  assert.equal(told(ended(-9),found),'The worker is killed. The cursor still says after-2.');
  assert.equal(told(ended(1),found),'The worker gives up. The cursor still says after-2.');
  assert.equal(steps([ended(1),found])[0].worker,'Worker 0 gave up');
});

test('contradictory deliveries are shown in quarantine and not as missing or repeated',()=>{
  const rows=[feed[0],feed[1],{...feed[2],points:80},feed[3]], quarantine=[rows[0],rows[2]];
  const [first,second,third]=steps([row('saved',{received:['A','B'],added:['A','B'],withdrawn:[]}),
    row('saved',{received:['A','C'],added:['C'],withdrawn:['A']}),row('saved',{received:['A','C'],added:[],withdrawn:[]})],{quarantine,rows});
  assert.equal(first.told,'The page is saved. It adds A and B. There is still no cursor.');
  assert.equal(first.database,'16 points · no cursor'); // Nobody has seen the 80 points yet.
  assert.deepEqual([first.quarantined,second.quarantined,second.saved],[[],['A'],['B','C']]);
  assert.equal(second.told,'The page is saved. It adds C. It keeps A in quarantine, because the deliveries contradict each other. There is still no cursor.');
  assert.equal(third.told,'The page is saved. It adds nothing and recognizes C as a repeat. It keeps A in quarantine, because the deliveries contradict each other. There is still no cursor.');
});

const award=({ingested_at,...rest})=>rest;
const right={awards:[feed[1],feed[0],feed[3]].map(award),totals:[{player:7,awards:2,points:16},{player:5,awards:1,points:9}],quarantine:[]};

test('a merge is judged by its rows and not by its totals',()=>{
  assert.deepEqual(compare(right,feed),{right:true,told:'A, B and C, each once.'});
  const told=(changes,rows=feed)=>{const judged=compare({...right,...changes},rows);assert.equal(judged.right,false);return judged.told;};
  const [b,a,c]=right.awards;
  // Two awards for A and none for B also make 3 awards, 2 players and 25 points.
  assert.equal(told({awards:[a,a,c]}),'A ×2 and C. The feed holds A, B and C.');
  assert.equal(told({awards:[]}),'nothing. The feed holds A, B and C.');
  assert.equal(told({awards:[{...a,points:7},{...b,points:9},c]}),'A, B and C, but with other values for A and B than the feed.');
  assert.equal(told({totals:[right.totals[0],{player:5,awards:1,points:8}]}),'A, B and C, each once, but the player totals do not fit.');
  assert.equal(told({totals:right.totals.slice(1)}),'A, B and C, each once, but the player totals do not fit.');
  assert.equal(told({quarantine:[a]}),'A, B and C, each once, but the quarantine does not fit.');
  const contradicted=[...feed,{...feed[0],points:9}], quarantine=[{...a,points:9},a];
  const rest={awards:[b,c],totals:[{player:7,awards:1,points:8},right.totals[1]],quarantine};
  assert.deepEqual(compare(rest,contradicted),{right:true,told:'B and C, each once.'});
  for(const wrong of [[],[a],[...quarantine,{...a,points:10}]])
    assert.equal(told({...rest,quarantine:wrong},contradicted),'B and C, each once, but the quarantine does not fit.');
  assert.equal(told(right,contradicted),'A, B and C. The feed holds B and C.');
  assert.deepEqual(compare({awards:[],totals:[],quarantine:[]},[]),{right:true,told:'no award, and the feed holds none.'});
});

test('unusual event IDs are names like any other',()=>{
  const rename=(rows,names)=>rows.map(row=>({...row,event_id:names[row.event_id]})), names={A:'constructor',B:'A,B',C:'__proto__'};
  assert.equal(compare({...right,awards:rename(right.awards,names)},rename(feed,names)).right,true);
  const [b,,c]=right.awards;
  assert.equal(compare({...right,awards:[{...b,event_id:'A,B'},c]},feed).right,false);
  assert.deepEqual({...times(['constructor','constructor'])},{constructor:2});
});

test('the order of the names in a delivery means nothing',()=>{
  const turned=Object.fromEntries(Object.entries(feed[2]).reverse());
  assert.equal(compare(right,[feed[0],feed[1],turned,feed[3]]).right,true);
  assert.equal(payload(turned),payload(feed[0]));
  for(const [name,value] of Object.entries(feed[0]))if(name!=='ingested_at')assert.notEqual(payload({...feed[0],[name]:value+1}),payload(feed[0]),name);
});

test('a script is split only where a statement ends',()=>{
  assert.equal(statements(read('ingestion/project/increment.sql')).length,5);
  assert.deepEqual(statements("SELECT ';' ; -- a; b\n/* c; */ SELECT 2;; -- only; words").map(part=>part.trim()),["SELECT ';'",'-- a; b\n/* c; */ SELECT 2']);
  assert.deepEqual(statements(' '),[]);
  assert.equal(statements('SELECT 1 AS "a;b"; SELECT 2').length,2);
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
