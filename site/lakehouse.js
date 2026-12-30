import {execute, cancel} from './duck-engine.js';
import {batches} from './lakehouse-batches.js';
import {reason, t, write} from './lab-words.js';

const el = id => document.getElementById(id);
const tell = (id,words) => write(el(id),words);
const lessons = {
  bronze:t('Raw arrivals retain retries. Batch 2 adds channel. Earlier records read as NULL after this additive schema change.',
    'Ham kayıtlar tekrarları da saklar. 2. parti kanal sütununu (channel) ekler. Şema böyle genişleyince eski kayıtlarda bu sütun NULL okunur.'),
  silver:t('Reject non-positive purchases. MERGE inserts only unseen event IDs. This assumes immutable purchases and a stable ID across retries.',
    'Tutarı pozitif olmayan satın almalar reddedilir. MERGE yalnızca daha önce görülmemiş olay kimliklerini ekler. Bu, satın almaların hiç değişmediğini ve tekrarlarda kimliğin aynı kaldığını varsayar.'),
  gold:t('Sum valid cents by player. Gold stays stale if the job stops after Silver. Replay must not inflate revenue.',
    'Geçerli sentler oyuncu başına toplanır. İş Silver’dan sonra durursa Gold eski kalır. Yeniden işlemek geliri şişirmemeli.')
};
/** A table of data. Its columns and values are English names, whatever language the page has. */
function table(id, columns, rows) {
  const data = document.createElement('table');
  data.lang = 'en';
  for (const [i,row] of [columns,...rows].entries()) {
    const tr = data.insertRow();
    for (const v of row) {
      const cell = document.createElement(i ? 'td' : 'th');
      cell.textContent = v ?? 'NULL';
      tr.append(cell);
    }
  }
  el(id).replaceChildren(data);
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
  el('version').add(write(new Option('',v),crash?t('v'+v+' · interrupted','v'+v+' · yarıda kaldı'):t('v'+v+' · committed','v'+v+' · commit edildi')));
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
  tell('lesson',lessons[layer]);
  table('preview',names,s[layer].map(r=>names.map((_,i)=>r[i])));
  for(const b of el('layers').children) b.setAttribute('aria-pressed',b.id===layer);
}
function clearResult() {
  attempt++;
  cancel();
  el('run').disabled=false;
  el('cancel').disabled=true;
  tell('feedback','');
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
    const value=document.createElement('b'), dollars=(s.gold.reduce((a,r)=>a+r[1],0)/100).toFixed(2);
    write(value,key==='gold'?t('$'+dollars,dollars.replace('.',',')+' $'):t(s[key].length+' rows',s[key].length+' satır'));
    b.append(value);
    b.onclick=()=>{ layer=key; preview(); };
    el('layers').append(b);
  }
  el('pipeline').classList.toggle('crash',s.crash);
  const place=s.cp+' / '+batches.length, retries=s.bronze.length-s.silver.length-s.rejected.length;
  tell('checkpoint',t('Checkpoint '+place+' · '+s.rejected.length+' rejected · '+retries+' retries','Kontrol noktası '+place+' · '+s.rejected.length+' ret · '+retries+' tekrar'));
  const before=past?t('Historical snapshot. Select latest to continue. ','Bu eski bir anlık görüntü. Devam etmek için en yenisini seç. '):t('','');
  const now=s.crash?t('Silver committed. Gold is stale. Replay batch '+(s.cp+1)+' from the previous checkpoint.','Silver commit edildi. Gold eski kaldı. '+(s.cp+1)+'. partiyi önceki kontrol noktasından yeniden işle.'):
    s.cp===1?t('Batch 1 committed. Inspect Silver, then interrupt the next batch.','1. parti commit edildi. Silver’a bak, sonra sıradaki partiyi yarıda kes.'):
    t('Gold reconciled. Channel added without rewriting old events. '+(s.cp===batches.length?'All batches processed.':''),'Gold yine Silver ile uyumlu. Kanal sütunu, eski olaylar yeniden yazılmadan eklendi. '+(s.cp===batches.length?'Bütün partiler işlendi.':''));
  tell('log',t(before.en+now.en,before.tr+now.tr));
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
  tell('challenge',on?t('End challenge','Soruyu bitir'):t('Interview challenge','Mülakat sorusu'));
  tell('clock','');
  deadline=on?Date.now()+120000:0;
  if(!on) return;
  function count() {
    const left=Math.ceil((deadline-Date.now())/1000);
    tell('clock',left>0?t(left+' s',left+' sn'):t('Time up · practice only','Süre doldu · yalnızca alıştırma'));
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
  tell('feedback',t('Running DuckDB…','DuckDB çalışıyor…'));
  try {
    const {columns,rows,elapsedMs}=await execute(setup(s),el('sql').value);
    if(token!==attempt) return;
    table('result',columns,rows);
    const pass=columns.join(',')==='player_id,revenue_cents' && JSON.stringify(rows)===JSON.stringify(aggregate(s.silver));
    const grade=!deadline?t('',''):Date.now()>deadline?t('Time expired · ','Süre doldu · '):pass?t('Correct · ','Doğru · '):t('Review grouping, aliases and order · ','Gruplamaya, sütun adlarına ve sıraya bak · ');
    const took=elapsedMs.toFixed(1);
    tell('feedback',t(grade.en+rows.length+' rows · '+took+' ms in DuckDB',grade.tr+rows.length+' satır · DuckDB’de '+took.replace('.',',')+' ms'));
  } catch(e) {
    if(token===attempt) tell('feedback',reason(e));
  } finally {
    if(token===attempt) { el('run').disabled=false; el('cancel').disabled=true; }
  }
};
el('sql').onkeydown=e=>{
  if((e.metaKey||e.ctrlKey)&&e.key==='Enter'){e.preventDefault();el('run').click();}
};
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));
// The names of the files stand in scripts/build_site.py, in English only.
const TABS={'SQL · Time travel':'SQL · Zaman yolculuğu','Scala · Join plans':'Scala · Birleştirme planları','PySpark · Skew':'PySpark · Dengesizlik'};
fetch('./notebooks.json').then(r=>r.json()).then(files=>{
  for(const [name,code] of Object.entries(files)){
    const b=write(document.createElement('button'),t(name,TABS[name]??name));
    b.onclick=()=>{
      el('source').textContent=code;
      for(const tab of el('tabs').children) tab.setAttribute('aria-pressed',tab===b);
    };
    el('tabs').append(b);
  }
  el('tabs').firstChild.click();
}).catch(()=>{
  el('source').replaceChildren(write(document.createElement('span'),t('Notebook examples unavailable. Reload to retry.','Defter örneklerine ulaşılamıyor. Yeniden denemek için sayfayı yenile.')));
});
