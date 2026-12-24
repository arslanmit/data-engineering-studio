// Check what the warehouse page says about every recorded choice.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {SURPRISES,AWARDS,VERSIONS,CASES,outcome,recorded,arrived,teamAt,inspect,faults,moments,rows,contents,steps,decisions,original,points,answers,designMap,killMap,script,single,cause,day} from '../site/warehouse-story.js';

const read=path=>readFileSync(new URL('../'+path,import.meta.url),'utf8');
const lines=path=>read(path).trim().split('\n').map(line=>JSON.parse(line));
const evidence=JSON.parse(read('docs/evidence/warehouse.json')), {surprises}=JSON.parse(read('warehouse/project/choices.json'));
const raw={pages:lines('warehouse/project/input/raw_pages.jsonl'),moves:lines('warehouse/project/input/moves.jsonl')};
const all={late_award:true,contradiction:true,late_move:true,awards:'replace_players',versions:'rebuild'};
const load=request=>({...recorded(evidence,request),...arrived(raw,surprises,request)});
const choices=CASES.flatMap(values=>Object.keys(AWARDS).flatMap(awards=>Object.keys(VERSIONS).map(versions=>({...Object.fromEntries(SURPRISES.map((name,index)=>[name,values[index]])),awards,versions}))));

test('every recorded choice can be told and its picture shows every stored award',()=>{
  assert.equal(choices.length,96);
  for(const request of choices){
    const run=load(request), told=steps(run,run), name=JSON.stringify(request);
    assert.deepEqual(told.map(({build})=>build.build),[1,2,3,4],name);
    told.forEach((step,index)=>{
      assert.doesNotMatch(step.told,/undefined|NaN|null|  |\.\./,name);
      const beads=step.rows.flatMap(({awards})=>awards), stored=run.states[index].fct_award;
      assert.deepEqual(beads.map(({id})=>id).sort(),stored.map(({event_id})=>event_id).sort(),name);
      assert.ok([...beads,...step.missing,...step.quarantine].every(({column})=>column>=0&&column<step.columns.length),name);
      assert.equal(step.loads.length,run.pages.length,name);
    });
    const [,,backfill,refresh]=told, wrong=step=>step.missing.length>0||step.rows.some(({awards,broken})=>broken||awards.some(award=>award.wrong));
    assert.equal(wrong(backfill),run.verdict.backfill.wrong.length>0,name+' backfill');
    assert.equal(wrong(refresh),run.verdict.refresh.wrong.length>0,name+' refresh');
  }
});

test('sentences describe the safe design step by step',()=>{
  const run=load(all);
  assert.deepEqual(steps(run,run).map(({told})=>told),[
    'Build 1 reads loads 1 to 4 into an empty database. It stores A, B and C.',
    'The scheduler has skipped loads 5 to 7. Build 2 reads load 8. E is new. It leaves the awards of players 5 and 7 untouched.',
    'The backfill comes back for loads 5 to 7 and reads load 4 again. D is new. C is gone, because its deliveries contradict each other. A now counts for Elk, not for Fox. It leaves the awards of player 2 untouched.',
    'A full refresh reads loads 1 to 8 into an empty database.']);
  assert.deepEqual(steps(run,run)[1].loads.map(({state})=>state),['read','read','read','read','skipped','skipped','skipped','now']);
});

test('sentences name what an unsafe design does wrong',()=>{
  const told=(change,index=2)=>{const run=load({...all,...change});return steps(run,run)[index].told;};
  assert.match(told({awards:'merge'}),/D is new\. It leaves the awards of players 2 and 7 untouched\. C still counts, although the deliveries contradict each other\. A counts for Fox, but player 7 was in Elk at that moment\.$/);
  assert.match(told({awards:'newer'}),/No stored award changes\..* D is missing\./);
  assert.match(told({awards:'append',contradiction:false}),/C is now stored twice\./);
  assert.match(told({versions:'close_current'}),/A is now stored twice\..*The versions of player 7 no longer follow each other\.$/);
  assert.match(told({versions:'end_included'},0),/It stores A, B ×2 and C\. B counts for Fox, but player 7 was in Owl at that moment\.$/);
});

test('explanations claim only what the run observed',()=>{
  for(const request of choices){
    const run=load(request), said=decisions(run).map(([,text])=>text).join(' '), seen=inspect(run.states[2],run.pages,run.moves), found=faults(seen).join(', '), name=JSON.stringify(request)+found;
    assert.doesNotMatch(said,/undefined|NaN/,name);
    assert.equal(/the stored row stays|so C stays|the first copy stays/.test(said),found.includes('C stays'),name);
    assert.equal(said.includes('C is stored twice'),found.includes('C ×2'),name);
    assert.equal(said.includes('D is from the day before'),found.includes('no D'),name);
    if(said.includes('Only the tests notice'))assert.ok(run.builds[2].failed_tests.includes('awards_match_the_deliveries'),name);
    assert.equal(said.includes('it counts twice'),found.includes('B ×2'),name);
    assert.equal(said.includes('overlaps the version of Fox'),found.includes('broken versions'),name);
    assert.equal(said.includes('nothing was closed or opened'),request.versions==='close_current'&&run.states.slice(1,3).every(({dim_player},index)=>dim_player.every(({build})=>build<index+2)),name);
    assert.equal(/selects no row for it/.test(said),request.awards==='newer'&&found.includes('C stays'),name);
    if(/cannot show the gap|so nothing is missing/.test(said)&&request.versions==='rebuild')assert.equal(outcome(run.verdict),'right',name);
  }
});

test('the team of a moment follows the moves that do not contradict each other',()=>{
  const move=(move_id,team,moved_at,load=1)=>({move_id,player:7,team,moved_at,load,ingested_at:''}), at=(moves,time)=>teamAt(7,time,moves);
  const moves=[move('M2','Owl','2026-01-05T10:01:00Z'),move('M1','Fox','2026-01-01T00:00:00Z')];
  assert.deepEqual(['2025-12-31T23:59:59Z','2026-01-05T10:00:59Z','2026-01-05T10:01:00Z'].map(time=>at(moves,time)),['Unknown','Fox','Owl']);
  assert.equal(at([...moves,{...moves[0],load:5,ingested_at:'later'}],'2026-01-06'),'Owl'); // A repeated move
  assert.equal(at([...moves,{...moves[0],team:'Elk',load:5}],'2026-01-06'),'Fox'); // A contradiction
  assert.equal(at([...moves,move('M9','Elk','2026-01-05T10:01:00Z')],'2026-01-06'),'Elk'); // Two moves in one moment
  assert.equal(teamAt(2,'2026-01-06',moves),'Unknown');
});

test('an award without a version and a version that ends before it starts are shown',()=>{
  const run=load(all), state=structuredClone(run.states[2]), columns=moments(run.pages,run.moves,run.states);
  state.fct_award[0].player_key='none';
  Object.assign(state.dim_player.find(({player,team})=>player===7&&team==='Owl'),{valid_to:'2026-01-05T09:00:00Z'});
  const seen=inspect(state,run.pages,run.moves), shown=rows(state,seen,columns,3);
  assert.deepEqual(shown.filter(({team})=>team===null).map(({player,awards})=>[player,awards.map(({id,wrong})=>id+wrong)]),[[7,['Atrue']]]);
  assert.deepEqual(shown.filter(({broken})=>broken).map(({team,awards})=>[team,awards.map(({id,wrong})=>id+wrong)]),[['Owl',['Btrue']]]);
  assert.deepEqual(faults(seen),['A for no team','broken versions']);
});

test('added and reordered builds keep their columns and their story',()=>{
  const run=load({...all,awards:'merge'}), order=[0,1,2,3,2], more={...run,builds:order.map(index=>run.builds[index]),states:order.map(index=>run.states[index])};
  assert.deepEqual(points(more),points(run));
  assert.deepEqual(answers(more),answers(run));
  assert.deepEqual(script(more),script(run));
  assert.match(steps(more,more)[4].told,/ No stored award changes\. /);
  const first=[3,0,1,2], early={...run,builds:first.map(index=>run.builds[index]),states:first.map(index=>run.states[index])};
  assert.deepEqual([points(early),answers(early)],[points(run),answers(run)]);
});

test('the story follows a program that a learner has changed',()=>{
  const calm={...all,late_award:false,late_move:false,awards:'merge'}, told=(request,change)=>{
    const run=structuredClone(load(request));
    change(run);
    return steps(run,run).map(({told})=>told);
  };
  // A merge that also deletes withdrawn awards.
  const repaired=told(calm,({states})=>{states[2].fct_award=states[2].fct_award.filter(({event_id})=>event_id!=='C');})[2];
  assert.match(repaired,/C is gone, because its deliveries contradict each other\. It leaves the awards of players 2 and 7 untouched\./);
  // The latest delivery wins.
  const changed=told(calm,({states})=>{for(const state of states.slice(1,3))state.fct_award.find(({event_id})=>event_id==='C').points=90;});
  assert.match(changed[1],/C now has 90 points, not 9\./);
  assert.doesNotMatch(changed.join(),/No stored award changes\..*C now/);
  assert.match(told(calm,({states})=>{states[2].fct_award=states[2].fct_award.map((row,index)=>index?row:{...row,event_time:'2026-01-05T08:00:01Z'});})[2],/Stored awards have other values now\./);
  // A build that comes back for a load that has never arrived, and a second one in the other database.
  assert.match(told(calm,({builds})=>{Object.assign(builds[2],{first_load:5,last_load:5});})[2],/^Build 3 reads no load\./);
  assert.match(told(calm,({builds,states})=>{builds.push({...builds[3],build:5});states.push(states[3]);})[4],/^Build 5 reads loads 1 to 4, 6 and 8 again\./);
});

test('the box holds whatever a changed model stores',()=>{
  const run=structuredClone(load(all));
  for(const state of run.states)for(const table of ['dim_date','fct_award','team_points'])for(const row of state[table])row.date_key=row.date_key.replaceAll('-','');
  run.states[2].dim_player[0].player='two';
  const made=name=>script(run).find(line=>line.startsWith(`CREATE TABLE ${name} `));
  assert.match(made('backfill.fct_award'),/date_key VARCHAR, player INTEGER/);
  assert.match(made('backfill.dim_player'),/player VARCHAR/);
  assert.match(made('refresh.dim_player'),/player INTEGER.*valid_from TIMESTAMP/);
  assert.deepEqual([...new Set(points(run).rows.map(({date_key})=>day(date_key)))],['Jan 4','Jan 5','20260104','20260105']);
});

test('each combination of right and wrong builds has a name of its own',()=>{
  const calm={wrong:[],versions:[],keys:[],totals:[]}, wrong={...calm,wrong:['fct_award']}, asked={...calm,keys:['E']};
  assert.deepEqual([[calm,calm],[wrong,calm],[calm,wrong],[wrong,wrong],[asked,asked]].map(([backfill,refresh])=>outcome({backfill,refresh})),['right','backfill','refresh','both','both']);
});

test('an award keeps its place in the picture and its points in the box, whatever a changed model stores',()=>{
  const run=structuredClone(load(all));
  run.states[2].fct_award[0].event_time=null;
  run.states[2].quarantine[0].event_time=null;
  run.states[2].fct_award[1].points=4.5;
  const step=steps(run,run)[2], places=[...step.rows.flatMap(({awards})=>awards),...step.quarantine].map(({column})=>column);
  assert.equal(step.columns.at(-1),null);
  assert.ok(places.every(column=>column>=0&&column<step.columns.length));
  assert.ok(script(run).some(line=>line.startsWith('CREATE TABLE backfill.fct_award ')&&line.includes('points DOUBLE')));
  assert.ok(script(run).some(line=>line.startsWith('CREATE TABLE refresh.fct_award ')&&line.includes('points BIGINT')));
});

test('an award whose version does not cover it is not called superfluous',()=>{
  const run=load({...all,awards:'merge',versions:'close_current'}), award=steps(run,run)[2].rows.flatMap(({awards})=>awards).find(({id})=>id==='B');
  assert.deepEqual([award.wrong,award.uncovered],[true,true]);
  assert.ok(choices.every(request=>{const run=load(request);return steps(run,run).every(({rows})=>rows.every(({awards,broken})=>awards.every(({uncovered})=>!uncovered||broken)));}));
});

test('empty values of a changed program are shown and stop nothing',()=>{
  for(const table of ['dim_player','fct_award','quarantine','team_points'])for(const column of Object.keys(load(all).states[2][table][0])){
    const run=structuredClone(load(all)), name=table+'.'+column;
    run.states[2][table][0][column]=null;
    const told=steps(run,run).flatMap(({told,columns})=>[told,...columns.map(day)]), sql=script(run);
    assert.doesNotMatch([...told,...sql,...points(run).rows.map(({date_key})=>day(date_key))].join(' '),/undefined|NaN/,name);
  }
});

test('loads tell what is new, repeated or contradicted',()=>{
  const [first,,third,,,sixth,seventh]=contents(raw.pages,raw.moves);
  assert.deepEqual(first.moves.map(({who,team})=>who+' '+team),['players 2 and 5 Owl','player 7 Fox']);
  assert.deepEqual([third,sixth,seventh].map(({awards})=>awards.map(({id,note})=>id+' '+note).join()),['A again','C now 90 points','C now 9 points']);
});

test('the points and the answers come from the recorded tables',()=>{
  const {rows:found,total}=points(load({...all,awards:'merge'}));
  assert.deepEqual(total,[26,35,26]);
  assert.deepEqual(found.map(({date_key,team,points})=>[date_key.slice(8),team,...points]),[['04','Owl',4,4,4],['05','Elk',8,0,8],['05','Fox',0,8,0],['05','Owl',14,23,14]]);
  const said=request=>answers(load(request)).map(([,...cells])=>cells.map(cell=>cell?(cell.ok?'✓':'✗'):'').join(''));
  assert.deepEqual(said(all),['✓','✓✓','✓✓','✓✓','✓✓']);
  assert.deepEqual(said({...all,awards:'merge'}),['✗','✓✓','✗✓','✗✓','✗✓']);
  assert.deepEqual(said({...all,versions:'close_current'}),['✗','✗✓','✓✓','✗✓','✗✓']);
  // Both builds agree and are wrong. Only the other questions show it.
  assert.deepEqual(said({...all,versions:'end_included'}),['✓','✓✓','✗✗','✗✗','✗✗']);
});

test('the map shows all designs under the same surprises',()=>{
  const map=chosen=>designMap(evidence,raw,surprises,{...all,...chosen}).map(({cells})=>cells.map(({wrong,total,faults})=>total+(wrong==='right'?' ✓':': '+faults.join(', '))));
  assert.deepEqual(map({})[0],['26 ✓','34: A ×2, B for Elk, broken versions','34: B ×2']);
  assert.deepEqual(map({}).map(([first])=>first),['26 ✓','35: C stays, A for Fox','31: no D, C stays, A for Fox','35: C stays, A for Fox']);
  const calm=map({late_award:false,contradiction:false,late_move:false});
  assert.deepEqual(calm,[['31 ✓','31 ✓','39: B ×2'],['31 ✓','31 ✓','39: B ×2'],['31 ✓','31 ✓','39: B ×2'],['40: C ×2','40: C ×2','48: B ×2, C ×2']]);
  const cells=designMap(evidence,raw,surprises,all).flatMap(({cells})=>cells);
  assert.equal(cells.filter(({chosen})=>chosen).length,1);
  assert.ok(cells.some(({wrong,agree})=>wrong==='both'&&agree));
});

test('the kills leave every mixture between the old and the new tables',()=>{
  const {total,groups}=killMap(evidence);
  assert.equal(groups.reduce((sum,{kills})=>sum+kills,0),total);
  assert.ok(total>=30);
  const order=['quarantine','dim_player','fct_award','team_points'];
  assert.deepEqual(groups.map(({tables})=>order.filter(name=>tables[name]==='new').length),[0,1,2,3,4]);
});

test('a changed project gets no ready-made explanation',()=>{
  const told=evidence.designs[0], changed=change=>{const run=structuredClone(load(all));change(run.attempt.manifest);return original(run,told);};
  assert.ok(choices.every(request=>original(load(request),told)));
  assert.equal(changed(manifest=>{manifest.code.digest='sha256:0';}),false);
  assert.equal(changed(manifest=>{manifest.input.digest='sha256:0';}),false);
});

test('the script for the browser holds both warehouses and quotes every text',()=>{
  const run=structuredClone(load(all));
  run.states[2].dim_player[0].team="O'wl";
  const sql=script(run);
  assert.deepEqual(sql.filter(line=>line.startsWith('CREATE SCHEMA')),['CREATE SCHEMA ingestion','CREATE SCHEMA backfill','CREATE SCHEMA refresh']);
  assert.ok(sql.some(line=>line.includes("'O''wl'")));
  assert.ok(sql.every(line=>!/undefined|NaN|\[object/.test(line)));
});

test('one query is accepted however it is written, and nothing else',()=>{
  for(const [sql,query] of Object.entries({
    '/* a note; */ SELECT 1':'SELECT 1','SELECT 1; -- done;':'SELECT 1',"-- mine\n\nselect ';' as sign ;\n":"select ';' as sign",
    '(SELECT 1) UNION ALL SELECT 2':'(SELECT 1) UNION ALL SELECT 2','from backfill.dim_date':'from backfill.dim_date','VALUES (1)':'VALUES (1)',
    [`WITH "a;b" AS (SELECT '-- no note, it''s /* text */') FROM "a;b"`]:`WITH "a;b" AS (SELECT '-- no note, it''s /* text */') FROM "a;b"`,
    'SELECT 7 -- seven; or eight\n+ 1':'SELECT 7 \n+ 1','SELECT 1;;':'SELECT 1','/* a; /* b */ c; */ SELECT 1':'SELECT 1',
    'SELECT $$a; b -- c$$':'SELECT $$a; b -- c$$',"SELECT $a$ ' ; $$ $a$ -- d":"SELECT $a$ ' ; $$ $a$","SELECT E'it\\'s; /* fine'":"SELECT E'it\\'s; /* fine'"}))assert.equal(single(sql).trim().replace(/ +/g,' '),query,sql);
  // Every line stays where it was, because DuckDB names the line of an error.
  assert.equal(single('/* a\n b */\n-- c\n\nSELECT x').split('\n').indexOf('SELECT x'),4);
  assert.equal(single('/*'+'x\n'.repeat(1e5)+'*/ SELECT 1'+' '.repeat(1e5)).trim(),'SELECT 1'); // A slow pattern would freeze the page.
  for(const sql of ['','-- only a note','/* SELECT 1',"SELECT 'a' /* ' */ ; SELECT 2",'SELECT $$a$$; SELECT 2','SELECT 1; SELECT 2','DROP TABLE backfill.fct_award',';','selection'])assert.throws(()=>single(sql),/^Error: Use one SELECT or WITH statement\.$/,sql);
});

test('the cause of a failure is the first error in the log',()=>{
  assert.equal(cause('23:41:55  Failure in model dim_player\nRuntimeError: Build 3 stopped at dim_player. Binder Error\n'),'RuntimeError: Build 3 stopped at dim_player. Binder Error');
  assert.equal(cause('RuntimeError: Build 1 stopped at fct_award. Runtime Error in model fct_award\n  Parser Error: syntax error at or near "."\n  \n  LINE 18'),
    'RuntimeError: Build 1 stopped at fct_award. Runtime Error in model fct_award Parser Error: syntax error at or near "."');
  assert.equal(cause('a note\n'),'');
});
