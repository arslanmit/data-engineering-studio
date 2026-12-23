/* Turn the rows of one run into steps, sentences and tables. Nothing here touches the document, so Node can test it. */
export const ORDERS={after_data:'After the data',with_data:'One transaction',before_data:'Before the data'};
export const OUTCOMES={exact:'Every award exactly once',missing:'An award is missing',duplicated:'An award counts more than once',both:'One award is missing and another counts more than once',wrong:'The result differs from the full pass'};
export const list=names=>names.length<2?names.join():names.slice(0,-1).join(', ')+' and '+names.at(-1);
export const times=names=>names.reduce((seen,name)=>({...seen,[name]:(Object.hasOwn(seen,name)?seen[name]:0)+1}),{});
export const outcome=({exactly_once,missing,duplicated})=>exactly_once?'exact':missing.length?duplicated.length?'both':'missing':duplicated.length?'duplicated':'wrong';
const seconds=ms=>(ms/1000).toFixed(2)+' s';
const verb=names=>names.length>1?'are':'is';
const place=cursor=>Number(cursor.split('-')[1]||0); // "after-2" names a place in the feed.

export function story({request:{save_cursor:order},datasets},feed){
  // Show the points that the database published. An award that it withdrew again came from the first version of its event.
  const points=Object.fromEntries([...[...feed].reverse(),...(datasets.awards||[])].map(row=>[row.event_id,row.points]));
  const conflicts=new Set((datasets.quarantine||[]).map(row=>row.event_id)), versions=new Map(); // of each event on saved pages
  let number=0, saved=[], cursor='', service='Waiting', worker='', held=[], page=[], killed=false, between=false, status=0, refused=null;
  const quarantined=id=>conflicts.has(id)&&!saved.includes(id)&&versions.get(id)?.size>1;
  const stateOf=(row,index)=>{
    const id=row.event_id, kept=versions.get(id);
    // A killed worker may have saved a page that it could not report any more. Then only the database knows the event.
    return saved.includes(id)&&(!kept||kept.has(payload(row)))?'stored':quarantined(id)&&kept.has(payload(row))?'quarantined':index<place(cursor)?'missing':'';
  };
  const still=()=>cursor?`The cursor still says ${cursor}.`:'There is still no cursor.';
  const steps=[];
  for(const row of datasets.timeline){
    const from=cursor||'the start of the feed';
    let lane=row.actor, state='active', told;
    if(row.event==='start'){
      worker=`Worker ${++number} continues at ${from}`;
      told=number===1?'Worker 1 starts. The database holds no cursor, so it begins at the start of the feed.':
        killed?`Worker ${number} takes over. It knows only what the database holds, so it continues at ${from}.`:
        `The next scheduled sync starts as worker ${number} and continues at ${from}.`;
      killed=false;
    }else if(row.event==='answer'&&row.status===200&&row.fault!=='cut_off'){
      const ids=list(row.deliveries), again=['repeated_page','older_page'].includes(row.fault), late=refused===null?'':` This request came ${seconds(row.at_ms-refused)} after the refusal.`;
      refused=null;
      held=row.deliveries;
      page=feed.slice(place(row.next_cursor)-held.length,place(row.next_cursor));
      service=`Request ${row.request}: ${ids||'an empty page'}${again?' again':''}`;
      worker=ids?`Worker ${number} holds ${ids} in memory`:`Worker ${number} has nothing to save`;
      told=!ids?`Request ${row.request} continues at ${from} and gets an empty page.`:
        again?`Request ${row.request} continues at ${from}, but the service sends ${ids} again.`:
        `Request ${row.request} returns ${ids}. The next cursor is ${row.next_cursor}.${late}`;
    }else if(row.event==='answer'){
      refused=row.at_ms;
      state='stopped';
      service=`Request ${row.request}: ${row.fault==='cut_off'?'broken off':'HTTP '+row.status}`;
      told=row.fault==='cut_off'?`The service breaks off its answer to request ${row.request}.`:`The service refuses request ${row.request} with HTTP ${row.status}${row.retry_after?` and asks the worker to wait ${row.retry_after} s`:''}.`;
    }else if(row.event==='wait'){
      worker=`Worker ${number} waits ${row.seconds.toFixed(2)} s`;
      told=`The worker waits ${row.seconds.toFixed(2)} s: ${row.retry_after?`the ${row.retry_after} s it was asked for and `:''}a random extra, so that many clients do not return together.`;
    }else if(row.event==='saved'){
      const moved='cursor' in row, move=row.cursor===cursor?'stays at':'moves to';
      let change='';
      lane='database';
      if(row.received){
        saved=saved.filter(id=>!row.withdrawn.includes(id)).concat(row.added);
        for(const delivery of page)versions.set(delivery.event_id,(versions.get(delivery.event_id)||new Set()).add(payload(delivery)));
        const aside=[...new Set(row.received)].filter(quarantined);
        const known=row.received.filter(id=>!row.added.includes(id)&&!aside.includes(id));
        change=` It adds ${list(row.added)||'nothing'}${known.length?` and recognizes ${list(known)} as ${known.length>1?'repeats':'a repeat'}`:''}.${aside.length?` It keeps ${list(aside)} in quarantine, because the deliveries contradict each other.`:''}`;
      }
      if(moved)cursor=row.cursor;
      worker=`Worker ${number} has saved ${row.received?moved?'both':'the page':'the cursor'}`;
      told=!row.received?`The cursor ${move} ${cursor}.${order==='before_data'?' The page is not saved yet.':''}`:
        moved?`One transaction saves the page and the cursor.${change} The cursor ${move} ${cursor}.`:
        `The page is saved.${change}${order==='after_data'?' '+still():''}`;
    }else if(row.event==='ended'){
      status=row.status; // Nothing to tell. If the worker died, the next row shows what it left.
      continue;
    }else if(row.event==='next'){
      lane='worker';
      between=true;
      worker=`Worker ${number} is between its two writes`;
      const content=`${list(held)||'The empty page'} ${verb(held)}`;
      told={after_data:`${content} saved. ${still()}`,
        with_data:`${content} written, but the transaction is still open. The cursor is its next write.`,
        before_data:`The cursor already says ${cursor}. ${content} only in memory.`}[order]+' What if the worker dies now?';
    }else if(row.event==='found'){
      // The supervisor read this from the database after the worker had died.
      lane='worker';
      state='stopped';
      killed=true;
      saved=row.awards.map(([id])=>id);
      cursor=row.cursor;
      worker=`Worker ${number} ${status===1?'gave up':'was killed (SIGKILL)'}`;
      told=!between?`${status===1?'The worker gives up':'The worker is killed'}. ${still()}`:{
        after_data:`The worker is killed. The page stays saved. ${still()}`,
        with_data:'The worker is killed. The database rolls the open transaction back, so neither the page nor the new cursor was saved.',
        before_data:`The worker is killed. The cursor stays at ${cursor}, and the page is gone.`}[order];
      between=false;
    }else if(row.event==='finish'){
      state='done';
      worker=`Worker ${number} is finished`;
      told=`Worker ${number} has reached the end of the feed.`;
    }else continue; // The other rows are there for the checks.
    steps.push({lane,state,told,service,worker,saved:[...saved].sort(),states:feed.map(stateOf),place:place(cursor),
      database:`${saved.reduce((sum,id)=>sum+points[id],0)} points · ${cursor?'cursor '+cursor:'no cursor'}`});
  }
  return steps;
}

/* One [choice, consequence] pair for each decision. A sentence may only claim what this run observed. */
export function decisions({request:{save_cursor:order,dedupe_key:key,crash,rate_limit,repeated_page},datasets,verdict}){
  const {missing,duplicated,exactly_once}=verdict, calm='No worker died, so the order had no effect. ';
  const said=[['Cursor: '+ORDERS[order].toLowerCase(),(crash?{
    after_data:'The page was saved and the cursor was not, so the next worker read A and C a second time. A crash can repeat a page but never skip one. Choose this order when the merge recognizes repeats.',
    with_data:'The kill undid the page and the cursor together, so the next worker read A and C as if for the first time. Choose this when the cursor can live in the same database as the data.',
    before_data:'The cursor had already passed A and C when the worker died. No later sync asks for them, nothing reported an error, and C is not even in the raw pages, so no replay can repair this. Never save progress before the work it stands for.',
  }:{
    after_data:calm+'A crash would repeat a page.',
    with_data:calm+'A crash would undo both writes.',
    before_data:`No worker died, so this run cannot show the fault of this order.${exactly_once?' The correct total proves nothing.':''} Kill the worker and run again.`,
  })[order]],{
    event_id:['Key: event ID',missing.length?'The ID recognizes repeats. It cannot bring back an event that was never saved.':
      'A repeated delivery meets its own award and changes nothing, while A and B stay two awards. The producer must assign the ID once and keep it when it sends again.'],
    player_points:['Key: player and points','A and B are two real awards with the same player and amount, so the merge dropped B as a repeat. Business values cannot identify an event. B is still in the raw pages, so a replay with the event ID brings it back.'],
    none:['Key: none',duplicated.length?`Every saved delivery became an award, so ${list(duplicated)} ${duplicated.length>1?'count':'counts'} more than once. The producer repeats A even without a fault (33 points), so no cursor order can replace a key.`:
      'The repeat of A was on the lost page, so this run hides what the missing key costs.'],
  }[key]];
  const {timeline}=datasets, at=timeline.findIndex(row=>row.status===429), next=timeline.slice(at+1).find(row=>row.event==='answer');
  const costs=[rate_limit&&`the 429 cost ${seconds(next.at_ms-timeline[at].at_ms)}`,repeated_page&&'the repeated page cost one more request'].filter(Boolean);
  if(costs.length)said.push(['Service faults',`Here ${list(costs)}. Reading twice is harmless, so the worker may always ask again. Only writing twice needs a key.`]);
  return said;
}

/* The explanations fit the original program, feed and settings. Compare a run with a recorded one. */
export function original({attempt:{manifest:run}},{attempt:{manifest:recorded}}){
  const settings=({rate_limit,repeated_page,crash,save_cursor,dedupe_key,...rest})=>JSON.stringify(Object.entries(rest).sort());
  return run.code.digest===recorded.code.digest&&run.input.digest===recorded.input.digest&&settings(run.parameters)===settings(recorded.parameters);
}

/* What a delivery says without its arrival time. The worker ignores the order of the names as well. */
export const payload=({ingested_at,...row})=>JSON.stringify(Object.entries(row).sort());
/* Judge a merge by its rows, because two mistakes can still add up to the right total. */
export function compare({awards,totals,quarantine},feed){
  const versions=new Map(), players=new Map(), text=row=>JSON.stringify(Object.entries(row).sort());
  for(const row of feed)versions.set(row.event_id,(versions.get(row.event_id)||new Map()).set(payload(row),row));
  const wanted=[...versions.keys()].filter(id=>versions.get(id).size===1).sort(), got=awards.map(row=>row.event_id).sort();
  const names=`${list(Object.entries(times(got)).map(([id,count])=>count>1?`${id} ×${count}`:id))||'nothing'}`;
  if(JSON.stringify(got)!==JSON.stringify(wanted))return {right:false,told:`${names}. The feed holds ${list(wanted)||'no award'}.`};
  const changed=awards.filter(row=>!versions.get(row.event_id).has(payload(row))).map(row=>row.event_id).sort();
  if(changed.length)return {right:false,told:`${names}, but with other values for ${list(changed)} than the feed.`};
  for(const {player,points} of awards){
    const {awards:count=0,points:sum=0}=players.get(player)||{};
    players.set(player,{player,awards:count+1,points:sum+points});
  }
  if([...players.values()].map(text).sort().join()!==totals.map(text).sort().join())return {right:false,told:`${names}, each once, but the player totals do not fit.`};
  const contradicted=[...versions.values()].filter(found=>found.size>1).flatMap(found=>[...found.keys()]).sort();
  if(quarantine.map(payload).sort().join()!==contradicted.join())return {right:false,told:`${names}, each once, but the quarantine does not fit.`};
  return {right:true,told:got.length?`${names}, each once.`:'no award, and the feed holds none.'};
}
/* Split a script at each semicolon outside of comments and quotes. Drop parts that hold only comments. */
export const statements=sql=>(sql.match(/(?:--.*|\/\*[\s\S]*?\*\/|'(?:''|[^'])*'|"(?:""|[^"])*"|[^;])+/g)||[]).filter(part=>part.replace(/--.*|\/\*[\s\S]*?\*\//g,'').trim());
/* The first error in a log names the cause. The supervisor's own error follows it. */
export const cause=log=>log.split('\n').find(line=>/^[\w.]+(Error|Exception): /.test(line))||'';

/* Kill the worker before each of its statements. Group the kills by what they left behind. */
export function crashMap({matrix,maps},{save_cursor:chosen,dedupe_key:key,crash},feed){
  const orders=Object.keys(ORDERS), points=Object.fromEntries(feed.map(row=>[row.event_id,row.points]));
  const cell=(ids,base)=>{
    const seen=times(ids), total=ids.reduce((sum,id)=>sum+points[id],0), lost=Object.keys(points).filter(id=>!seen[id]);
    const wrong=[...(lost.length?['no '+list(lost)]:[]),...Object.keys(seen).filter(id=>seen[id]>1).map(id=>`${id} ×${seen[id]}`)];
    return {ids:ids.join(),text:total+(wrong.length?': '+wrong.join(', '):' ✓'),state:!wrong.length?'exact':base&&base.ids!==ids.join()?'changed':''};
  };
  const never=orders.map(order=>cell(matrix.find(({request:r})=>r.save_cursor===order&&r.dedupe_key===key&&!r.crash&&!r.repeated_page&&!r.rate_limit).datasets.awards.map(row=>row.event_id)));
  const kills=orders.map(order=>maps.find(({request:r})=>r.save_cursor===order&&r.dedupe_key===key&&!r.repeated_page).points);
  const count=(order,changed)=>kills[order].filter(({end})=>!changed||cell(end.awards.map(([id])=>id),never[order]).state==='changed').reduce((sum,{numbers})=>sum+numbers.length,0);
  const rows=[['Nothing is saved yet',0,false],['Between the two writes of page 1',0,true],['Page 1 and its cursor are saved',1,false],['Between the two writes of page 2',1,true]];
  // The story kills between two writes. In one open transaction, that leaves only page 1.
  const now=([,done,gap])=>crash&&done===1&&gap===(chosen!=='with_data');
  return {total:orders.map((_,order)=>count(order)),changed:orders.map((_,order)=>count(order,true)),
    rows:[{label:'Never',cells:never},...rows.map(row=>({label:row[0],cells:orders.map((name,order)=>{
      const here=kills[order].filter(({left})=>{
        const steps=[left.pages,place(left.cursor)/2];
        return Math.min(...steps)===row[1]&&(steps[0]!==steps[1])===row[2];
      });
      if(!here.length)return {text:'Cannot happen',state:'exact'};
      const all=here.reduce((sum,{numbers})=>sum+numbers.length,0);
      return {...cell(here[0].end.awards.map(([id])=>id),never[order]),kills:all,now:now(row)&&name===chosen};
    })}))]};
}
export function lesson({total,changed},key){
  const [after,,before]=total;
  return {
    event_id:`The check killed a worker before each of its SQL statements. Both safe orders always ended with the correct result. Cursor first lost a page after ${changed[2]} of ${before} kills. One transaction has no gap between its writes.`,
    player_points:'B is missing even without a kill, so no cursor order can repair a wrong key.',
    none:`Without a key, reading a page twice becomes visible: cursor after the data counted it twice after ${changed[0]} of ${after} kills. One transaction always ended like the run without a kill, but the repeat that the producer sent still counts.`,
  }[key];
}
