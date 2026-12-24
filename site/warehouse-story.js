/* Turn the builds of one run into pictures, sentences and tables. Nothing here touches the document, so Node can test it. */
export const SURPRISES=['late_award','contradiction','late_move'];
export const AWARDS={replace_players:'Replace players with news',merge:'Merge delivered awards',newer:'Append newer awards',append:'Append delivered awards'};
export const VERSIONS={rebuild:'Built from all moves',close_current:'Current one closed',end_included:'End included'};
export const OUTCOMES={right:'Both builds are right',backfill:'Only the full refresh is right',refresh:'Only the backfill is right',both:'Both builds are wrong'};
const bad=({wrong,versions,keys,totals})=>[wrong,versions,keys,totals].some(found=>found.length);
export const outcome=({backfill,refresh})=>bad(refresh)?bad(backfill)?'both':'refresh':bad(backfill)?'backfill':'right';
/* Where the last build of the backfilled database and of the full refresh stand. A learner may add or reorder builds. */
const last=builds=>['backfill','refresh'].map(name=>builds.findLastIndex(({database})=>database===name));
export const list=names=>names.length<2?names.join():names.slice(0,-1).join(', ')+' and '+names.at(-1);
export const deliveries=pages=>pages.flatMap(({load,body})=>JSON.parse(body).deliveries.map(row=>({load,...row})));
const DAYS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
export const clock=time=>(time||'').slice(11,16);
export const day=time=>!time?'no day':/^\d{4}-\d\d-\d\d/.test(time)?`${DAYS[Number(time.slice(5,7))-1]} ${Number(time.slice(8,10))}`:String(time);
const span=loads=>{ // [4,5,6,7,9] reads "loads 4 to 7 and 9"
  if(!loads.length)return 'no load';
  const parts=[];
  for(const load of loads){
    const last=parts.at(-1);
    if(last&&last[1]===load-1)last[1]=load;else parts.push([load,load]);
  }
  return (loads.length===1?'load ':'loads ')+list(parts.flatMap(([from,to])=>to-from<2?(to>from?[from,to]:[from]):[`${from} to ${to}`]));
};
/* What a delivery says without its arrival time. */
const payload=({ingested_at,load,...row})=>JSON.stringify(Object.entries(row).sort());

/* Combinations of surprises, in the order in which the check has recorded them. */
export const CASES=[true,false].flatMap(a=>[true,false].flatMap(b=>[true,false].map(c=>[a,b,c])));
export function recorded({designs,tables},request){
  const design=designs.find(({request:r})=>r.awards===request.awards&&r.versions===request.versions);
  const number=CASES.findIndex(values=>values.every((value,index)=>value===request[SURPRISES[index]]));
  const steps=[0,1,2+2*number,3+2*number];
  return {request,attempt:design.attempt,verdict:design.verdicts[number],builds:steps.map(step=>design.builds[step]),
    states:steps.map(step=>Object.fromEntries(Object.entries(design.tables[step]).map(([name,index])=>[name,tables[index]])))};
}
/* The raw rows of a run. The loads of surprises that nobody chose never arrive. */
export function arrived({pages,moves},surprises,request){
  const missing=SURPRISES.filter(name=>!request[name]).map(name=>surprises[name]);
  return {pages:pages.filter(({load})=>!missing.includes(load)),moves:moves.filter(({load})=>!missing.includes(load))};
}

/* The team of a player at a moment, by the moves that do not contradict each other. */
export function teamAt(player,time,moves){
  const said=new Map();
  for(const row of moves)said.set(row.move_id,[...(said.get(row.move_id)||[]),row]);
  const sure=[...said.values()].filter(found=>new Set(found.map(payload)).size===1).map(([row])=>row);
  return sure.filter(row=>row.player===player&&row.moved_at<=time).sort((a,b)=>a.moved_at+a.move_id<b.moved_at+b.move_id?-1:1).at(-1)?.team??'Unknown';
}
/* Look at one state in the light of the raw rows that its database has read. */
export function inspect(state,pages,moves){
  const variants=new Map(), known=new Map(), stored=new Set();
  for(const row of deliveries(pages))variants.set(row.event_id,(variants.get(row.event_id)||new Set()).add(payload(row)));
  for(const version of state.dim_player)known.set(version.player_key,version);
  const awards=state.fct_award.map(award=>{
    const version=known.get(award.player_key), team=version?.team??null, right=teamAt(award.player,award.event_time,moves), place=award.event_id+' '+team, again=stored.has(place);
    stored.add(place);
    return {...award,team,right,again,misplaced:team!==right,contradicted:!variants.has(award.event_id)||variants.get(award.event_id).size>1,
      outside:!version||award.event_time<version.valid_from||award.event_time>=version.valid_to};
  });
  const missing=[...variants].filter(([id,found])=>found.size===1&&!awards.some(({event_id})=>event_id===id)).map(([id])=>id);
  const broken=[...new Set(state.dim_player.map(({player})=>player))].filter(player=>{
    const versions=state.dim_player.filter(version=>version.player===player).sort((a,b)=>a.valid_from<b.valid_from?-1:1);
    return versions.some((version,index)=>version.valid_from>=version.valid_to||index&&versions[index-1].valid_to!==version.valid_from);
  });
  return {awards,missing,broken,contradictions:new Set([...variants].filter(([,found])=>found.size>1).map(([id])=>id))};
}
const unique=names=>[...new Set(names)];
const counted=names=>{ // [A,B,B] reads "A and B ×2"
  const counts=new Map();
  for(const name of names)counts.set(name,(counts.get(name)||0)+1);
  return list([...counts].map(([name,count])=>count>1?`${name} ×${count}`:name));
};
const players=numbers=>`player${numbers.length>1?'s':''} ${list([...numbers].sort((a,b)=>a-b).map(String))}`;

/* Say in a few words what is wrong. */
export function faults({awards,missing,broken}){
  const names=awards.map(({event_id})=>event_id), twice=unique(names.filter((id,index)=>names.indexOf(id)!==index));
  return [...missing.map(id=>'no '+id),...unique(awards.filter(({contradicted})=>contradicted).map(({event_id})=>event_id+' stays')),
    ...twice.map(id=>`${id} ×${names.filter(name=>name===id).length}`),
    ...awards.filter(({misplaced,event_id})=>misplaced&&!twice.includes(event_id)).map(({event_id,team})=>`${event_id} for ${team??'no team'}`),
    ...(broken.length?['broken versions']:[])];
}

const teams=awards=>{
  const found={};
  for(const {event_id,team} of awards)(found[event_id]??=[]).push(team??'no team');
  return found;
};
const amounts=(awards,id)=>unique(awards.filter(({event_id})=>event_id===id).map(({points})=>String(points??'no'))).sort();
const facts=awards=>JSON.stringify(awards.map(({event_id,player,points,event_time,date_key,team})=>[event_id,player,points,event_time,date_key,team].join(' ')).sort());
function changes(before,now){
  const old=teams(before.awards), fresh=teams(now.awards), said=[];
  const names=unique([...Object.keys(old),...Object.keys(fresh)]).sort();
  const added=names.filter(id=>!old[id]);
  if(added.length)said.push(`${list(added)} ${added.length>1?'are':'is'} new.`);
  for(const id of names.filter(id=>!fresh[id]))said.push(now.contradictions.has(id)?`${id} is gone, because its deliveries contradict each other.`:`${id} is gone.`);
  for(const id of names.filter(id=>old[id]&&fresh[id])){
    const gained=unique(fresh[id]).filter(team=>!old[id].includes(team)), lost=unique(old[id]).filter(team=>!fresh[id].includes(team));
    if(fresh[id].length>old[id].length)said.push(`${id} is now stored ${fresh[id].length===2?'twice':fresh[id].length+' times'}.`);
    else if(gained.length&&lost.length)said.push(`${id} now counts for ${list(gained)}, not for ${list(lost)}.`);
    else if(fresh[id].length<old[id].length)said.push(`${id} is now stored only ${fresh[id].length===1?'once':fresh[id].length+' times'}.`);
    const was=amounts(before.awards,id), is=amounts(now.awards,id);
    if(String(was)!==String(is))said.push(`${id} now has ${list(is)} points, not ${list(was)}.`);
  }
  return said.join(' ')||(facts(before.awards)===facts(now.awards)?'No stored award changes.':'Stored awards have other values now.');
}
function complaints({awards,missing,broken}){
  const said=[], stays=unique(awards.filter(({contradicted})=>contradicted).map(({event_id})=>event_id));
  if(missing.length)said.push(`${list(missing)} ${missing.length>1?'are':'is'} missing.`);
  if(stays.length)said.push(`${list(stays)} still ${stays.length>1?'count':'counts'}, although the deliveries contradict each other.`);
  said.push(...unique(awards.filter(({misplaced,contradicted})=>misplaced&&!contradicted).map(({event_id,team,player,right})=>
    team===null?`${event_id} points to no version.`:`${event_id} counts for ${team}, but player ${player} was in ${right} at that moment.`)));
  if(broken.length)said.push(`The versions of ${players(broken)} no longer follow each other.`);
  return said.join(' ');
}

/* The columns of the picture. Each one stands for a moment, so the distances are not to scale. */
export function moments(pages,moves,states){
  const times=[...deliveries(pages),...states.flatMap(({fct_award,quarantine})=>[...fct_award,...quarantine])].map(row=>row.event_time??null).sort();
  if(!times[0])return times.slice(0,1);
  const earliest=new Date(Date.parse(times[0])-864e5).toISOString().slice(0,19)+'Z';
  return [...new Set([...times,...moves.map(row=>row.moved_at).filter(time=>time>=earliest)])].sort();
}
export function rows(state,seen,columns,build){
  const place=time=>{const index=columns.findIndex(column=>column>=time);return index<0?columns.length:index;};
  const found=state.dim_player.map(version=>({player:version.player,team:version.team,start:version.valid_from,end:version.valid_to,
    from:place(version.valid_from),to:place(version.valid_to),fresh:version.build===build,key:version.player_key,broken:version.valid_from>=version.valid_to}));
  const lost=[...new Set(seen.awards.filter(award=>!found.some(({key})=>key===award.player_key)).map(({player})=>player))];
  found.push(...lost.map(player=>({player,team:null,from:0,to:0,key:null})));
  return found.map(row=>({...row,awards:seen.awards.filter(award=>row.key===null?!found.some(({key})=>key===award.player_key)&&award.player===row.player:award.player_key===row.key)
    .map(({event_id,points,event_time,misplaced,outside,again,contradicted,build:written})=>({id:event_id,points,column:place(event_time),
      wrong:misplaced||outside||again||contradicted,uncovered:outside&&!misplaced&&!again&&!contradicted,fresh:written===build}))}))
    // A version that ended before the first moment matters only if an award points to it.
    .filter(({to,awards,broken})=>to>0||awards.length||broken)
    .sort((a,b)=>a.player-b.player||(a.start<b.start?-1:1));
}

/* What each load brings, in one or two short lines. */
export function contents(pages,moves){
  const seen=new Map();
  return pages.map(({load,body})=>{
    const rows=JSON.parse(body).deliveries.map(row=>{
      const said=seen.get(row.event_id);
      seen.set(row.event_id,(said||new Set()).add(payload(row)));
      return {id:row.event_id,note:!said?`${row.points} points`:said.size>1?`now ${row.points} points`:'again'};
    });
    // Players who move into the same team in the same moment share a line.
    const groups=new Map();
    for(const {player,team,moved_at} of moves.filter(move=>move.load===load)){
      const key=team+moved_at;
      groups.set(key,{players:[...(groups.get(key)?.players||[]),player],team,since:moved_at});
    }
    return {load,awards:rows,moves:[...groups.values()].map(({players:who,team,since})=>({who:players(who),team,since}))};
  });
}

export function steps({builds,states,request},{pages,moves}){
  const read={}, before={}, columns=moments(pages,moves,states), loads=pages.map(({load})=>load);
  return builds.map((build,index)=>{
    const range=loads.filter(load=>load>=build.first_load&&load<=build.last_load), known=read[build.database];
    const earlier=known?[...known]:[], newest=Math.max(0,...earlier);
    read[build.database]=new Set([...(build.full_refresh?[]:earlier),...range]);
    const now=read[build.database], seen=inspect(states[index],pages.filter(({load})=>now.has(load)),moves.filter(({load})=>now.has(load)));
    const skipped=loads.filter(load=>load<Math.max(...now)&&!now.has(load)), again=range.filter(load=>earlier.includes(load)), fresh=range.filter(load=>!earlier.includes(load));
    const who=build.database==='backfill'?'The backfill':`Build ${build.build}`;
    const said=!known?[build.database==='refresh'?`A full refresh reads ${span(range)} into an empty database.`:`Build ${build.build} reads ${span(range)} into an empty database. It stores ${counted(seen.awards.map(({event_id})=>event_id))||'no award'}.`]:
      [again.length?fresh.length?`${who} comes back for ${span(fresh)} and reads ${span(again)} again.`:`${who} reads ${span(again)} again.`:
        skipped.length&&range[0]>newest?`The scheduler has skipped ${span(skipped)}. Build ${build.build} reads ${span(range)}.`:`Build ${build.build} reads ${span(range)}.`,changes(before[build.database].seen,seen)];
    if(known){
      const held=(state,player)=>JSON.stringify(state.fct_award.filter(row=>row.player===player));
      const quiet=unique(states[index].fct_award.map(({player})=>player)).filter(player=>held(states[index],player)===held(before[build.database].state,player));
      if(quiet.length)said.push(`It leaves the awards of ${players(quiet)} untouched.`);
    }
    said.push(complaints(seen));
    before[build.database]={seen,state:states[index]};
    const place=time=>columns.indexOf(time), sent=new Map(deliveries(pages.filter(({load})=>now.has(load))).map(row=>[row.event_id,row]));
    return {build,told:said.filter(Boolean).join(' '),columns,rows:rows(states[index],seen,columns,build.build),
      missing:seen.missing.map(id=>({id,points:sent.get(id).points,column:place(sent.get(id).event_time)})),
      quarantine:states[index].quarantine.map(row=>({id:row.event_id,points:row.points,column:place(row.event_time)})),
      loads:contents(pages,moves).map(entry=>({...entry,state:range.includes(entry.load)?'now':now.has(entry.load)?'read':skipped.includes(entry.load)?'skipped':''}))};
  });
}

/* One [choice, consequence] pair for each decision. A sentence may only claim what this run observed. */
export function decisions({request:{late_award,contradiction,late_move,awards,versions}}){
  const consequences={
    replace_players:'A build deletes all awards of the players about whom its loads say anything, and inserts what is true now. This covers everything that a late award, a contradiction or a late move can change, and it can also remove. The price is that the history of each such player is computed again.',
    merge:'A merge updates and inserts. It never deletes, and it only looks at delivered awards.'+(contradiction?' C has lost its right to be there, so the model returns no row for it, and the stored row stays.':'')+
      (late_move?' A was not delivered again, so nobody asked again for the version that it belongs to.':'')+(contradiction||late_move?'':' Here nothing had to be removed or looked up again, so this run cannot show the gap.'),
    newer:'The build asks only for awards that are newer than the newest stored one, E at 10:08.'+(late_award?' D is from the day before. No later build will ask for it. The build itself reports no error. Only the tests notice.':'')+
      (contradiction?' C contradicts itself by now, so the build selects no row for it. It only appends, so C stays.':'')+(late_move?' The late move concerns only old awards, so they keep their old team.':'')+
      (late_award||contradiction||late_move?'':' Every award of this run came in order, so nothing is missing. The next late one will be.'),
    append:'The backfill reads load 4 a second time, as every retry does. '+(contradiction?'C contradicts itself by now, so it is not appended again, but the first copy stays.':'So C is stored twice.')+(late_move?' Nobody asks again for the version of A, so it keeps its old team.':''),
  }, intervals={
    rebuild:`All versions of a player are derived again from all moves, in the order in which they happened. ${late_move?'The late move lands in the right place and splits an old version.':'A late move would land in the right place.'} The end does not belong to a version, so B counts only for Owl, the team that player 7 joined in that very moment.`,
    close_current:late_move?'The late move closes the current version at 9:00, before that version has even begun, and opens a new one that overlaps the version of Fox. This way of working expects that moves arrive in order.':
      'Builds 1 and 4 found an empty database and derived all versions from all moves. The builds between them brought no move, so nothing was closed or opened, and this run does not test the design. A late move would break the versions.',
    end_included:`B was earned in the very moment in which player 7 changed the team. With BETWEEN it belongs to the old and to the new version, so it counts twice. The full refresh makes the same mistake, so a comparison of the two builds does not show it. The keys and the totals do.`,
  };
  return [['Awards: '+AWARDS[awards].toLowerCase(),consequences[awards]],['Versions: '+VERSIONS[versions].toLowerCase(),intervals[versions]]];
}

/* The explanations fit the original project. Compare a run with a recorded one. */
export function original({attempt:{manifest:run}},{attempt:{manifest:told}}){
  return run.code.digest===told.code.digest&&run.input.digest===told.input.digest;
}

/* The points of each team and day: on paper, after the backfill and after the full refresh. */
export function points({verdict,states,builds}){
  const columns=[verdict.expected,...last(builds).map(index=>states[index].team_points)], found=new Map();
  columns.forEach((rows,index)=>rows.forEach(({date_key,team,points})=>{
    const key=date_key+' '+team;
    if(!found.has(key))found.set(key,{date_key,team,points:[0,0,0]});
    found.get(key).points[index]+=points;
  }));
  const sorted=[...found.values()].sort((a,b)=>a.date_key<b.date_key?-1:a.date_key>b.date_key?1:a.team<b.team?-1:1);
  return {rows:sorted,total:[0,1,2].map(index=>sorted.reduce((sum,row)=>sum+row.points[index],0))};
}

/* What the questions of the check say about the last two builds. */
export function answers({verdict:{differ,backfill,refresh},builds}){
  const ask=(question,name,good)=>[question,...[backfill,refresh].map(found=>found[name].length?{ok:false,text:list(found[name].map(value=>typeof value==='number'?'player '+value:value==='teams'?'the sum of all teams':value))}:{ok:true,text:good})];
  const tests=last(builds).map(index=>builds[index].failed_tests).map(failed_tests=>failed_tests.length?{ok:false,text:failed_tests.join(', ')}:{ok:true,text:'all passed'});
  return [['Does the backfill end like the full refresh?',differ.length?{ok:false,text:`other rows in ${list(differ)}`}:{ok:true,text:'the same rows'},null],
    ask('Do the versions of each player follow each other and the moves?','versions','no gap, no overlap, no lost move'),
    ask('Does every award fit its keys?','keys','all of them'),
    ask('Do the totals match the ingestion?','totals','all of them'),
    ['What do the tests of the dbt project say?',...tests]];
}

/* All designs under the same surprises. */
export function designMap(evidence,raw,surprises,chosen){
  return Object.keys(AWARDS).map(awards=>({label:AWARDS[awards],cells:Object.keys(VERSIONS).map(versions=>{
    const request={...Object.fromEntries(SURPRISES.map(name=>[name,chosen[name]])),awards,versions}, run=recorded(evidence,request), {pages,moves}=arrived(raw,surprises,request);
    const seen=inspect(run.states[2],pages,moves), wrong=outcome(run.verdict);
    return {wrong,total:run.states[2].fct_award.reduce((sum,{points})=>sum+points,0),faults:faults(seen),agree:!run.verdict.differ.length,chosen:awards===chosen.awards&&versions===chosen.versions};
  })}));
}

/* Which mixture of old and new tables does a build leave if it dies? */
export function killMap({kills}){
  const died=kills.flatMap(part=>part.kills).filter(({exit_status})=>exit_status<0), groups=[];
  for(const {tables,killed_before} of died){
    const same=groups.find(group=>JSON.stringify(group.tables)===JSON.stringify(tables));
    if(same)same.kills++;else groups.push({tables,kills:1,first:killed_before});
  }
  return {total:died.length,groups};
}
/* Bring the tables of the last two builds and the raw rows into an empty DuckDB. */
const TYPES={player:'INTEGER',points:'BIGINT',build:'INTEGER',awards:'BIGINT',players:'BIGINT',load:'INTEGER',schema_version:'INTEGER',source_partition:'INTEGER',
  valid_from:'TIMESTAMP',valid_to:'TIMESTAMP',event_time:'TIMESTAMP',moved_at:'TIMESTAMP',ingested_at:'TIMESTAMP',date_key:'DATE',week_start:'DATE',month_start:'DATE'};
const COLUMNS={dim_player:['player_key','player','team','valid_from','valid_to','build'],dim_date:['date_key','week_start','month_start'],
  fct_award:['event_id','player_key','date_key','player','points','event_time','build'],quarantine:['event_id','player','points','event_time','schema_version','source_partition'],
  team_points:['date_key','team','awards','players','points'],delivery:['load','event_id','player','points','event_time','ingested_at','schema_version','source_partition'],
  move:['load','move_id','player','team','moved_at','ingested_at']};
/* The type of a column, if its values fit. A changed model can store halves instead of whole numbers, or days in another
   form, and the box must show what is there. */
const SHAPES={DATE:/^\d{4}-\d\d-\d\d$/,TIMESTAMP:/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$/};
function fitting(column,rows){
  const type=TYPES[column]||'VARCHAR', values=rows.map(row=>row[column]).filter(value=>value!==null&&value!==undefined);
  if(type==='VARCHAR'||SHAPES[type])return values.every(value=>!SHAPES[type]||SHAPES[type].test(value))?type:'VARCHAR';
  return !values.every(value=>typeof value==='number')?'VARCHAR':values.every(Number.isInteger)?type:'DOUBLE';
}
export function script({builds,states,pages,moves}){
  const literal=(value,type)=>value===null||value===undefined?'NULL':type==='TIMESTAMP'?`TIMESTAMP '${value.replace('T',' ').replace('Z','')}'`:typeof value==='number'?String(value):`'${String(value).replaceAll("'","''")}'`;
  const fill=(schema,name,rows)=>{
    const columns=COLUMNS[name], types=columns.map(column=>fitting(column,rows)), found=[`CREATE TABLE ${schema}.${name} (${columns.map((column,index)=>`${column} ${types[index]}`).join(', ')})`];
    if(rows.length)found.push(`INSERT INTO ${schema}.${name} VALUES ${rows.map(row=>`(${columns.map((column,index)=>literal(row[column],types[index])).join(', ')})`).join(', ')}`);
    return found;
  };
  const [backfill,refresh]=last(builds).map(index=>states[index]);
  return ['CREATE SCHEMA ingestion',...fill('ingestion','delivery',deliveries(pages)),...fill('ingestion','move',moves),
    ...Object.entries({backfill,refresh}).flatMap(([name,state])=>[`CREATE SCHEMA ${name}`,...Object.entries(state).flatMap(([table,rows])=>fill(name,table,rows))])];
}
/* A piece of SQL: quoted text in each form that DuckDB knows, a comment to the end of its line, the start of a longer one, or a character. */
const PIECE=/\b[eE]'(?:[^'\\]|''|\\[^])*'|'(?:[^']|'')*'|"(?:[^"]|"")*"|\$(|[A-Za-z_]\w*)\$[^]*?\$\1\$|--[^\n\r]*|\/\*|[^]/y;
/* A long comment can hold others, so no pattern finds its end. Return 0 if it never ends. */
function closed(sql,at){
  const edge=/\/\*|\*\//g;
  edge.lastIndex=at;
  for(let depth=0,found;(found=edge.exec(sql));){
    depth+=found[0]==='/*'?1:-1;
    if(!depth)return edge.lastIndex;
  }
  return 0;
}
/* Blank out the comments and cut off the last semicolon, so that a query can stand inside another one. Quoted text stays
   as it is, and every line stays where it was, because DuckDB names the line of an error. */
export function single(sql){
  let query='', words='';
  for(let at=0;at<sql.length;){
    PIECE.lastIndex=at;
    const [found]=PIECE.exec(sql), end=found==='/*'?closed(sql,at):0, piece=end?sql.slice(at,end):found, comment=end||found.startsWith('--');
    query+=comment?piece.replace(/[^\n]/g,' '):piece;
    words+=comment?' ':piece.length>1?'""':piece;
    at+=piece.length;
  }
  const cut=text=>{
    let size=text.length;
    while(size&&/[\s;]/.test(text[size-1]))size--;
    return text.slice(0,size);
  };
  if(!/^[(\s]*(select|with|from|values)\b/i.test(words)||cut(words).includes(';'))throw Error('Use one SELECT or WITH statement.');
  return cut(query);
}
/* The first error in a log names the cause. dbt puts the reason on the line below. */
export const cause=log=>{
  const lines=log.split('\n'), at=lines.findIndex(line=>/^[\w.]+(Error|Exception): /.test(line));
  return at<0?'':[lines[at],...lines.slice(at+1,at+2).filter(line=>/^\s+\S/.test(line))].map(line=>line.trim()).join(' ');
};
