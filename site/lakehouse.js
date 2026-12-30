import {execute, cancel} from './duck-engine.js';
import {batches} from './lakehouse-batches.js';
import {glue, reason, t, write} from './lab-words.js';
import {money} from './studio-state.js';

const el = id => document.getElementById(id);
const tell = (id,words) => write(el(id),words);
const lessons = {
  bronze:t('Raw arrivals retain retries. Batch 2 adds channel. Earlier records read as NULL after this additive schema change.',
    'Bronze behält auch wiederholte Zustellungen. Batch 2 bringt die Spalte channel mit. Nach dieser Erweiterung des Schemas liefern ältere Zeilen dort NULL.',
    'Ham kayıtlar tekrarları da saklar. 2. parti kanal sütununu (channel) ekler. Şema böyle genişleyince eski kayıtlarda bu sütun NULL okunur.'),
  silver:t('Reject non-positive purchases. MERGE inserts only unseen event IDs. This assumes immutable purchases and a stable ID across retries.',
    'Käufe mit einem Betrag von null oder weniger werden abgelehnt. MERGE fügt nur Event-IDs ein, die noch nicht da sind. Das setzt voraus, dass sich Käufe nie ändern und ihre ID bei jeder Wiederholung gleich bleibt.',
    'Tutarı pozitif olmayan satın almalar reddedilir. MERGE yalnızca daha önce görülmemiş olay kimliklerini ekler. Bu, satın almaların hiç değişmediğini ve tekrarlarda kimliğin aynı kaldığını varsayar.'),
  gold:t('Sum valid cents by player. Gold stays stale if the job stops after Silver. Replay must not inflate revenue.',
    'Gold summiert die gültigen Cents je Spieler. Stoppt der Job nach Silver, bleibt Gold veraltet. Erneutes Verarbeiten darf den Umsatz nicht aufblähen.',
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
  el('version').add(write(new Option('',v),crash?t('v'+v+' · interrupted','v'+v+' · unterbrochen','v'+v+' · yarıda kaldı'):t('v'+v+' · committed','v'+v+' · committet','v'+v+' · commit edildi')));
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
    const value=document.createElement('b'), cents=s.gold.reduce((a,r)=>a+r[1],0);
    write(value,key==='gold'?()=>money(cents):t(s[key].length+' rows',s[key].length+(s[key].length===1?' Zeile':' Zeilen'),s[key].length+' satır'));
    b.append(value);
    b.onclick=()=>{ layer=key; preview(); };
    el('layers').append(b);
  }
  el('pipeline').classList.toggle('crash',s.crash);
  const place=s.cp+' / '+batches.length, retries=s.bronze.length-s.silver.length-s.rejected.length;
  tell('checkpoint',t('Checkpoint '+place+' · '+s.rejected.length+' rejected · '+retries+' retries','Checkpoint '+place+' · '+s.rejected.length+' abgelehnt · '+retries+(retries===1?' Wiederholung':' Wiederholungen'),'Kontrol noktası '+place+' · '+s.rejected.length+' ret · '+retries+' tekrar'));
  const before=past?t('Historical snapshot. Select latest to continue. ','Das ist ein früherer Snapshot. Wähle den neuesten, um weiterzumachen. ','Bu eski bir anlık görüntü. Devam etmek için en yenisini seç. '):'';
  const now=s.crash?t('Silver committed. Gold is stale. Replay batch '+(s.cp+1)+' from the previous checkpoint.','Silver ist committet. Gold ist veraltet. Verarbeite Batch '+(s.cp+1)+' ab dem vorigen Checkpoint erneut.','Silver commit edildi. Gold eski kaldı. '+(s.cp+1)+'. partiyi önceki kontrol noktasından yeniden işle.'):
    s.cp===1?t('Batch 1 committed. Inspect Silver, then interrupt the next batch.','Batch 1 ist committet. Sieh dir Silver an, dann unterbrich den nächsten Batch.','1. parti commit edildi. Silver’a bak, sonra sıradaki partiyi yarıda kes.'):
    t('Gold reconciled. Channel added without rewriting old events. '+(s.cp===batches.length?'All batches processed.':''),'Gold ist mit Silver abgeglichen. Die Spalte channel kam dazu, ohne alte Events neu zu schreiben. '+(s.cp===batches.length?'Alle Batches sind verarbeitet.':''),'Gold yine Silver ile uyumlu. Kanal sütunu, eski olaylar yeniden yazılmadan eklendi. '+(s.cp===batches.length?'Bütün partiler işlendi.':''));
  tell('log',glue(before,now));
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
  tell('challenge',on?t('End challenge','Aufgabe beenden','Soruyu bitir'):t('Interview challenge','Interviewaufgabe','Mülakat sorusu'));
  tell('clock','');
  deadline=on?Date.now()+120000:0;
  if(!on) return;
  function count() {
    const left=Math.ceil((deadline-Date.now())/1000);
    tell('clock',left>0?t(left+' s',left+' s',left+' sn'):t('Time up · practice only','Zeit ist um · nur noch zum Üben','Süre doldu · yalnızca alıştırma'));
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
  tell('feedback',t('Running DuckDB…','DuckDB läuft …','DuckDB çalışıyor…'));
  try {
    const {columns,rows,elapsedMs}=await execute(setup(s),el('sql').value);
    if(token!==attempt) return;
    table('result',columns,rows);
    const pass=columns.join(',')==='player_id,revenue_cents' && JSON.stringify(rows)===JSON.stringify(aggregate(s.silver));
    const grade=!deadline?'':Date.now()>deadline?t('Time expired · ','Zeit ist um · ','Süre doldu · '):pass?t('Correct · ','Richtig · ','Doğru · '):t('Review grouping, aliases and order · ','Prüfe Gruppierung, Spaltennamen und Reihenfolge · ','Gruplamaya, sütun adlarına ve sıraya bak · ');
    const took=elapsedMs.toFixed(1);
    tell('feedback',glue(grade,t(rows.length+' rows · '+took+' ms in DuckDB',rows.length+(rows.length===1?' Zeile':' Zeilen')+' · '+took.replace('.',',')+' ms in DuckDB',rows.length+' satır · DuckDB’de '+took.replace('.',',')+' ms')));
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
const TABS=Object.fromEntries([t('SQL · Time travel','SQL · Time Travel','SQL · Zaman yolculuğu'),t('Scala · Join plans','Scala · Join-Pläne','Scala · Birleştirme planları'),t('PySpark · Skew','PySpark · Skew','PySpark · Dengesizlik')].map(words=>[words.en,words]));
fetch('./notebooks.json').then(r=>r.json()).then(files=>{
  for(const [name,code] of Object.entries(files)){
    const b=write(document.createElement('button'),TABS[name]??name);
    b.onclick=()=>{
      el('source').textContent=code;
      for(const tab of el('tabs').children) tab.setAttribute('aria-pressed',tab===b);
    };
    el('tabs').append(b);
  }
  el('tabs').firstChild.click();
}).catch(()=>{
  el('source').replaceChildren(write(document.createElement('span'),t('Notebook examples unavailable. Reload to retry.','Die Notebook-Beispiele sind nicht verfügbar. Lade die Seite neu, um es noch einmal zu versuchen.','Defter örneklerine ulaşılamıyor. Yeniden denemek için sayfayı yenile.')));
});
