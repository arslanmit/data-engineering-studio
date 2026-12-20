import {execute, cancel} from './duck-engine.js';

const el = id => document.getElementById(id);
const batches = [
  [[1,11,300],[2,12,500],[2,12,500],[3,11,-10]],
  [[4,11,250,'web'],[1,11,300,'ios']],
  [[5,12,200,'ios'],[6,13,400,'web']]
];
const lessons = {
  bronze:'Raw arrivals retain retries. Batch 2 adds channel. Earlier records read as NULL after this additive schema change.',
  silver:'Reject non-positive purchases. MERGE inserts only unseen event IDs. This assumes immutable purchases and a stable ID across retries.',
  gold:'Sum valid cents by player. Gold stays stale if the job stops after Silver. Replay must not inflate revenue.'
};
function table(id, columns, rows) {
  const t = document.createElement('table');
  for (const [i,row] of [columns,...rows].entries()) {
    const tr = t.insertRow();
    for (const v of row) {
      const cell = document.createElement(i ? 'td' : 'th');
      cell.textContent = v ?? 'NULL';
      tr.append(cell);
    }
  }
  el(id).replaceChildren(t);
}
function aggregate(rows) {
  const totals = new Map();
  for (const [,player,cents] of rows) totals.set(player,(totals.get(player)||0)+cents);
  return [...totals].sort(([a],[b])=>a-b);
}
let history, layer='silver', attempt=0, timer, deadline;
const current = () => history[Number(el('version').value)];
function snapshot(cp, crash) {
  // Landing is keyed by batch. Reprocessing does not append a second landing.
  const bronze = batches.slice(0,cp+1).flat();
  const rejected = bronze.filter(r=>r[2]<=0);
  const unique = new Map();
  for (const row of bronze) if(row[2]>0 && !unique.has(row[0])) unique.set(row[0],row);
  const silver = [...unique.values()];
  const gold = crash ? history.at(-1).gold : aggregate(silver);
  history.push({bronze,silver,gold,rejected,crash,cp:crash?cp:cp+1});
  const v = history.length-1;
  el('version').add(new Option('v'+v+(crash?' · interrupted':' · committed'),v));
  el('version').value=v;
  render();
  [...el('layers').children].slice(0,crash?2:3).forEach((b,i)=>{
    b.style.animationDelay=i*410+'ms';
    b.classList.add('active');
  });
}
function fields(s,key) {
  if(key==='gold') return ['player_id','revenue_cents'];
  const names=['event_id','player_id','cents'];
  if(s.bronze.some(r=>r.length===4)) names.push('channel');
  return names;
}
function preview() {
  const s=current(), names=fields(s,layer);
  el('lesson').textContent=lessons[layer];
  table('preview',names,s[layer].map(r=>names.map((_,i)=>r[i])));
  for(const b of el('layers').children) b.setAttribute('aria-pressed',b.id===layer);
}
function clearResult() {
  attempt++;
  cancel();
  el('run').disabled=false;
  el('cancel').disabled=true;
  el('feedback').textContent='';
  el('result').replaceChildren();
}
function render() {
  clearResult();
  const s=current(), past=s!==history.at(-1);
  el('layers').replaceChildren();
  for(const key of Object.keys(lessons)) {
    const b=document.createElement('button');
    b.id=key;
    b.textContent=key.toUpperCase();
    const value=document.createElement('b');
    value.textContent=key==='gold'?'$'+(s.gold.reduce((a,r)=>a+r[1],0)/100).toFixed(2):s[key].length+' rows';
    b.append(value);
    b.onclick=()=>{ layer=key; preview(); };
    el('layers').append(b);
  }
  el('pipeline').classList.toggle('crash',s.crash);
  el('checkpoint').textContent='Checkpoint '+s.cp+' / '+batches.length+' · '+s.rejected.length+' rejected · '+(s.bronze.length-s.silver.length-s.rejected.length)+' retries';
  el('log').textContent=(past?'Historical snapshot. Select latest to continue. ':'')+
    (s.crash?'Silver committed. Gold is stale. Replay batch '+(s.cp+1)+' from the previous checkpoint.':
    s.cp===1?'Batch 1 committed. Inspect Silver, then interrupt the next batch.':
    'Gold reconciled. Channel added without rewriting old events. '+(s.cp===batches.length?'All batches processed.':''));
  el('recover').disabled=past||!s.crash;
  el('next').disabled=el('fail').disabled=past||s.crash||s.cp===batches.length;
  preview();
}
el('version').onchange=render;
el('next').onclick=el('recover').onclick=()=>snapshot(current().cp,false);
el('fail').onclick=()=>snapshot(current().cp,true);
el('reset').onclick=()=>{
  history=[];
  el('version').replaceChildren();
  snapshot(0,false);
};
el('reset').click();

// Only fixed synthetic fixture values enter setup. The editor runs in a separate worker.
function setup(s) {
  return ['bronze','silver','gold','rejected'].map(key=>{
    const names=fields(s,key);
    const values=s[key].map(row=>'('+names.map((_,i)=>row[i]==null?'NULL':
      typeof row[i]==='string'?"'"+row[i]+"'":row[i]).join(',')+')');
    return 'CREATE TABLE '+key+' AS SELECT * FROM (VALUES '+values.join(',')+') AS t('+names.join(',')+');';
  }).join('\n');
}
function challenge(on) {
  clearResult();
  clearInterval(timer);
  el('task').hidden=!on;
  el('challenge').textContent=on?'End challenge':'Interview challenge';
  el('clock').textContent='';
  deadline=on?Date.now()+120000:0;
  if(!on) return;
  function count() {
    const left=Math.ceil((deadline-Date.now())/1000);
    el('clock').textContent=left>0?left+' s':'Time up · practice only';
    if(left<=0) clearInterval(timer);
  }
  count();
  timer=setInterval(count,500);
}
el('challenge').onclick=()=>challenge(el('task').hidden);
el('sql').oninput=clearResult;
el('cancel').onclick=cancel;
el('run').onclick=async()=>{
  clearResult();
  const token=attempt, s=current();
  el('run').disabled=true;
  el('cancel').disabled=false;
  el('feedback').textContent='Running DuckDB…';
  try {
    const {columns,rows,elapsedMs}=await execute(setup(s),el('sql').value);
    if(token!==attempt) return;
    table('result',columns,rows);
    const pass=columns.join(',')==='player_id,revenue_cents' && JSON.stringify(rows)===JSON.stringify(aggregate(s.silver));
    const grade=!deadline?'':Date.now()>deadline?'Time expired · ':pass?'Correct · ':'Review grouping, aliases and order · ';
    el('feedback').textContent=grade+rows.length+' rows · '+elapsedMs.toFixed(1)+' ms in DuckDB';
  } catch(e) {
    if(token===attempt) el('feedback').textContent=e.message;
  } finally {
    if(token===attempt) { el('run').disabled=false; el('cancel').disabled=true; }
  }
};
el('sql').onkeydown=e=>{
  if((e.metaKey||e.ctrlKey)&&e.key==='Enter'){e.preventDefault();el('run').click();}
};
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));
fetch('./notebooks.json').then(r=>r.json()).then(files=>{
  for(const [name,code] of Object.entries(files)){
    const b=document.createElement('button');
    b.textContent=name;
    b.onclick=()=>{
      el('source').textContent=code;
      for(const tab of el('tabs').children) tab.setAttribute('aria-pressed',tab===b);
    };
    el('tabs').append(b);
  }
  el('tabs').firstChild.click();
}).catch(()=>{el('source').textContent='Notebook examples unavailable. Reload to retry.';});
