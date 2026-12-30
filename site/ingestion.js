import {story,decisions,crashMap,lesson,outcome,original,compare,payload,statements,cause,list,times,ORDERS,OUTCOMES} from './ingestion-story.js';
import {every,fault,glue,reason,said,t,write} from './lab-words.js';
import {reported} from './runner-words.js';

const el=id=>document.getElementById(id);
const make=(tag,words,name='')=>{
  const item=Object.assign(document.createElement(tag),{className:name});
  return words===undefined?item:write(item,words);
};
const tell=(id,words)=>write(el(id),words);
const CHOICES=['rate_limit','repeated_page','crash','save_cursor','dedupe_key'];
const NONE=t('none','keine','yok');
const STATES={stored:t('stored','gespeichert','kayıtlı'),quarantined:t('quarantined','in Quarantäne','karantinada'),missing:t('missing','fehlt','eksik'),'':t('not read','nicht gelesen','sırada')};
const MEASURES={awards:t('awards','Belohnungen','ödül'),players:t('players','Spieler','oyuncu'),points:t('points','Punkte','puan')};
const TABLES={awards:t('awards','Belohnungen','ödüller'),player_totals:t('player totals','Summen je Spieler','oyuncu toplamları'),quarantine:t('quarantine','Quarantäne','karantina')};
// The checks have their names in ingestion/acceptance.py, in English only.
const CHECKS={
  all_faults_together_lose_nothing:{de: 'Ein 429, eine wiederholte Seite und ein gestoppter Worker in einem Lauf: Nichts geht verloren', tr:'Aynı koşuda 429, tekrar gelen sayfa ve durdurulan işçi: hiçbir şey kaybolmuyor'},
  rate_limit_is_waited_out:{de: 'Nach einem 429 wartet der Worker so lange, wie der Dienst es verlangt', tr:'429’dan sonra işçi, servisin istediği süre kadar bekliyor'},
  repeated_page_is_counted_once:{de: 'Eine Seite, die zweimal ankommt, wird zweimal aufgehoben und einmal gezählt', tr:'İki kez gelen sayfa iki kez saklanıyor, bir kez sayılıyor'},
  crash_before_cursor_update_is_recovered:{de: 'Der Nachfolger eines gestoppten Workers macht beim gespeicherten Cursor weiter', tr:'Durdurulan işçinin yerine geçen, kayıtlı yer iminden devam ediyor'},
  every_statement_can_be_the_last:{de: 'Beide sicheren Entwürfe erholen sich von einem harten Stopp vor jeder ihrer SQL-Anweisungen', tr:'İki güvenli tasarım da hangi SQL deyiminden önce durdurulursa durdurulsun toparlanıyor'},
  every_choice_ends_as_predicted:{de: 'Alle 72 Kombinationen enden wie vorhergesagt, und die unsicheren Entwürfe fallen auf', tr:'72 seçimin hepsi beklendiği gibi bitiyor, güvensiz tasarımlar yakalanıyor'},
  next_sync_reads_only_what_is_new:{de: 'Der nächste Sync liest nur, was neu ist', tr:'Sıradaki eşitleme yalnızca yeni olanı okuyor'},
  kept_pages_rebuild_the_result:{de: 'DuckDB baut aus den aufgehobenen Seiten dasselbe Ergebnis wieder auf', tr:'DuckDB saklanan sayfalardan aynı sonucu yeniden kuruyor'},
  larger_feed_survives_random_kills:{de: 'Ein größerer Feed übersteht jede Art von Fehler und zufällige harte Stopps', tr:'Daha büyük bir kaynakta da sonuç her tür hataya ve rastgele durdurmalara rağmen doğru çıkıyor'},
  failed_sync_publishes_nothing:{de: 'Ein Sync, der aufgibt, lässt den letzten Snapshot stehen', tr:'Pes eden bir eşitleme son anlık görüntüyü yerinde bırakıyor'},
};
let page, run=null, steps=[], judged='', local=false, busy=false, merging=0, log='', loaded='';
// A local project keeps its own copy of the program, which the learner may have changed.
const file=name=>run?.files?.[name.replace('project/','')]??page.sources[name];
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));

function table(id,head,rows){
  const cell=(tag,scope,value)=>value instanceof Node?value:Object.assign(make(tag,value),scope&&{scope});
  el(id).replaceChildren(...[head,...rows].map((values,index)=>{
    const row=make('tr');
    row.append(...values.map((value,column)=>index?cell(column?'td':'th',!column&&'row',value):cell('th','col',value)));
    return row;
  }));
}

/* Steps */
function show(index){
  const step=steps[index], last=index===steps.length-1;
  for(const lane of document.querySelectorAll('#flow li')){
    lane.dataset.state=lane.dataset.lane===step.lane?step.state:'';
    write(lane.querySelector('span'),step[lane.dataset.lane]);
  }
  feed(step);
  el('saved').replaceChildren(...Object.entries(times(step.saved)).map(([id,count])=>count>1?make('b',id+' ×'+count,'again'):make('b',id)));
  tell('told',last?glue(step.told,' ',judged):step.told);
  el('position').textContent=index+1+' / '+steps.length;
  el('step').value=index+1;
  write(el('step'),t(`${index+1} of ${steps.length}`,`Schritt ${index+1} von ${steps.length}`,`${index+1}. adım, toplam ${steps.length}`),'aria-valuetext');
  el('back').disabled=index===0;
  el('next').disabled=el('end').disabled=el('pending').hidden=last;
  el('result').hidden=el('verdict').hidden=!last;
}
function feed({states,place}){
  const items=(run?.feed||page.feed).map(({event_id,player,points},index)=>{
    const state=states[index]||'', item=make('li',undefined,state);
    item.append(make('b',event_id),...[t('player '+player,'Spieler '+player,'oyuncu '+player),t(points+' points',points+' Punkte',points+' puan'),STATES[state]].map(line=>make('span',line)));
    return item;
  });
  items.splice(place,0,write(make('li',undefined,'cursor'),t('Saved cursor','Gespeicherter Cursor','Kayıtlı yer imi'),'aria-label'));
  el('feed').replaceChildren(...items);
}
const at=()=>el('step').value-1;
const go=index=>run&&show(Math.min(Math.max(0,index),steps.length-1));
el('step').oninput=()=>go(at());
for(const [id,target] of Object.entries({back:()=>at()-1,next:()=>at()+1,end:()=>steps.length-1}))el(id).onclick=()=>{
  go(target());
  // A disabled button drops the focus. The slider takes it, so the keys keep working.
  if(el(id).disabled)el('step').focus({preventScroll:true});
};
document.addEventListener('keydown',event=>{
  const move={ArrowRight:1,ArrowLeft:-1}[event.key];
  if(!move||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||event.target.closest('input,select,textarea,pre,.wide'))return;
  go(at()+move);
});

/* Result */
function result(){
  const {request,verdict,datasets}=run, {expected,observed,missing,duplicated,wrong,different}=verdict, found=outcome(verdict), guess=el('controls').elements.prediction.value;
  const kept=new Set((datasets.raw_pages||[]).flatMap(({body})=>JSON.parse(body).deliveries.map(row=>row.event_id)));
  const sign=verdict.exactly_once?'✓':'✗', compared=!guess?'':guess===found?t(' You predicted this.',' Das hast du getippt.',' Tahminin tuttu.'):
    t(` You predicted: ${OUTCOMES[guess].en.toLowerCase()}.`,` Dein Tipp war: „${OUTCOMES[guess].de}“.`,` Tahminin şuydu: ${OUTCOMES[guess].tr.toLocaleLowerCase('tr')}.`);
  judged=glue(sign+' ',OUTCOMES[found],'.',compared);
  tell('verdict',judged);
  const gone=(inside,never)=>missing.map(id=>`${id} (${kept.has(id)?inside:never})`).join(', ');
  table('totals',[t('Measure','Kennzahl','Ölçü'),t('Expected','Erwartet','Beklenen'),t('Database','Datenbank','Veritabanı')],[...Object.entries(MEASURES).map(([name,label])=>[label,expected[name],observed[name]]),
    [t('missing','fehlt','eksik'),NONE,missing.length?every(code=>gone(t('in the raw pages','in den Rohseiten','ham sayfalarda var')[code],t('never saved','nie gespeichert','hiç kaydedilmedi')[code])):NONE],
    [t('counted more than once','mehrfach gezählt','birden çok kez sayılan'),NONE,list(duplicated,NONE)],[t('stored with other values','mit anderen Werten gespeichert','başka değerle saklanan'),NONE,list(wrong,NONE)],
    ...(found==='wrong'?[[t('tables that differ','abweichende Tabellen','farklı çıkan tablolar'),NONE,every(code=>list(different.map(name=>TABLES[name]?.[code]??name))[code])]]:[])]);
  const fits=original(run,page.evidence.matrix[0]);
  el('changed').hidden=fits;
  el('explained').hidden=!fits;
  if(!fits)return;
  el('decision').replaceChildren(...decisions(run).map(([choice,consequence])=>{
    const item=make('li');
    item.append(make('strong',glue(choice,'. ')),make('span',consequence));
    return item;
  }));
  const map=crashMap(page.evidence,request,page.feed), orders=Object.keys(ORDERS);
  tell('lesson',lesson(map,request.dedupe_key));
  table('map',[t('The worker dies','Absturz des Workers','İşçinin öldüğü an'),...Object.values(ORDERS)],map.rows.map(({label,cells})=>[label,...cells.map(({text,state,kills,now},index)=>
    make('td',glue(text,kills?t(` (${kills} kills)`,` (${kills} ${kills===1?'Stopp':'Stopps'})`,` (${kills} durdurma)`):'',now?t(' · killed here',' · hier gestoppt',' · burada durduruldu'):''),[state,orders[index]===request.save_cursor&&'chosen',now&&'now'].filter(Boolean).join(' ')))]));
}
function open(record){
  run=record;
  if(el('sql').value===loaded)reset();
  steps=story(run,run.feed||page.feed);
  // The lists hold the words of both choices, so they are asked again after each change of the language.
  const {request:r}=run, chosen=name=>[...el('controls').elements[name].options].find(({value})=>value===r[name])?.text??r[name];
  tell('shown',()=>[said(t('Cursor: ','Cursor: ','Yer imi: '))+chosen('save_cursor'),said(t('Key: ','Schlüssel: ','Anahtar: '))+chosen('dedupe_key'),
    r.rate_limit&&'429',r.repeated_page&&said(t('repeated page','wiederholte Seite','tekrar gelen sayfa')),r.crash&&said(t('kill','harter Stopp','durdurma'))].filter(Boolean).join(' · '));
  Object.assign(el('step'),{max:steps.length,disabled:false});
  el('merge').disabled=false;
  merging++; // Drop the answer of a merge that still uses the pages of another run.
  const {length}=run.datasets.raw_pages;
  tell('merged',t(`The run above kept ${length} pages.`,`Der Lauf oben hat ${length} ${length===1?'Seite':'Seiten'} aufgehoben.`,`Yukarıdaki koşu ${length} sayfa sakladı.`));
  result();
  source();
  show(0);
}

/* The merge in the browser */
const RESULT=`SELECT 'award' AS from_table, event_id, player, points, event_time, schema_version, source_partition, NULL AS awards FROM award
UNION ALL BY NAME SELECT 'player_total' AS from_table, player, awards, points FROM player_total
UNION ALL BY NAME SELECT DISTINCT 'quarantine' AS from_table, event_id, player, points, event_time, schema_version, source_partition
  FROM delivery JOIN conflict USING (event_id)`;
function reset(){
  el('sql').value=file('project/increment.sql');
  loaded=el('sql').value; // The box changes line ends.
}
el('reset').onclick=reset;
el('merge').onclick=async()=>{
  const turn=++merging, {raw_pages}=run.datasets, key=run.request.dedupe_key;
  const literal=value=>typeof value==='number'?value:"'"+String(value).replaceAll("'","''").replaceAll('\0',"'||chr(0)||'")+"'";
  const script=statements(file('project/schema.sql'));
  for(const {load,body} of raw_pages){
    JSON.parse(body).deliveries.forEach((row,index)=>{
      const values={load,position:index+1,...row,payload_digest:payload(row)};
      script.push(`INSERT INTO delivery (${Object.keys(values)}) VALUES (${Object.values(values).map(literal)})`);
    });
    const values={load,dedupe_key:literal(key)};
    script.push(...statements(el('sql').value.replace(/\$(load|dedupe_key)\b/g,(_,name)=>values[name])));
  }
  tell('merged',t('Loading DuckDB and merging…','Lädt DuckDB und führt die Seiten zusammen …','DuckDB yükleniyor ve sayfalar birleştiriliyor…'));
  let told;
  try{
    const {execute}=await import('./duck-engine.js').catch(error=>{throw fault(error.message,'Der Browser konnte die Datei nicht laden, die DuckDB startet.','Tarayıcı, DuckDB’yi başlatan dosyayı yükleyemedi.');});
    const {columns,rows}=await execute(script,RESULT,false,20000), part=name=>rows.filter(([table])=>table===name).map(row=>
      Object.fromEntries(columns.map((column,index)=>[column,row[index]]).filter(([column,value])=>column!=='from_table'&&value!==null)));
    const {right,told:found}=compare({awards:part('award'),totals:part('player_total'),quarantine:part('quarantine')},run.feed||page.feed);
    const sign=right?'✓':'✗';
    told=t(`${sign} ${raw_pages.length} pages gave ${found.en}`,`${sign} ${raw_pages.length} ${raw_pages.length===1?'Seite ergab':'Seiten ergaben'} ${found.de}`,`${sign} ${raw_pages.length} sayfadan çıkan: ${found.tr}`);
  }catch(error){
    told=glue(t('DuckDB stopped: ','DuckDB hat abgebrochen: ','DuckDB durdu: '),reason(error));
  }
  if(turn===merging)tell('merged',told);
};

/* Runs */
function source(){
  const name=el('file').value, code=file(name)??(name==='log'?log||null:!run?null:
    name==='rows'?run.datasets.timeline.map(row=>JSON.stringify(row)).join('\n'):JSON.stringify(run.attempt.manifest,null,2));
  el('source').replaceChildren(code??make('span',name==='log'?t('No log is available. The local runner keeps the log of the last run until it stops.','Es gibt kein Log. Der lokale Runner behält das Log des letzten Laufs, bis er beendet wird.','Günlük yok. Yerel ortam, son koşunun günlüğünü kapanana kadar saklar.'):
    t('Run once to see this.','Starte einen Lauf, dann siehst du es hier.','Bunu görmek için bir kez çalıştır.')));
}
el('file').onchange=source;
const told=(message,rest='')=>fault(glue(typeof message==='string'?reported(message):message,rest&&' '+rest));
async function api(path,body){
  const response=await fetch('/api/ingestion'+path,body&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).catch(()=>{throw fault('The local runner does not answer.','Der lokale Runner antwortet nicht.','Yerel ortam yanıt vermiyor.');});
  if(response.status===404&&!path)return null; // This server does not offer the exercise.
  const data=await response.json().catch(()=>{throw fault('The local runner gave no readable answer.','Die Antwort des lokalen Runners ist nicht lesbar.','Yerel ortamın yanıtı okunamadı.');});
  if(data.error)throw told(data.error);
  if(!response.ok)throw fault('The local runner failed.','Im lokalen Runner ist ein Fehler aufgetreten.','Yerel ortam hata verdi.');
  return data;
}
function published({current,last,errors}){
  const attempt=last?.attempt;
  log=attempt?.log||'';
  if(attempt&&attempt.manifest.status!=='succeeded')throw told(attempt.reason||
    (attempt.manifest.status==='timed_out'?t('The run exceeded its time limit.','Der Lauf hat sein Zeitlimit überschritten.','Koşu süre sınırını aştı.'):t('The run was cancelled.','Der Lauf wurde abgebrochen.','Koşu iptal edildi.')),cause(log));
  if(!current)throw errors.snapshot?told(errors.snapshot):fault('Nothing is published yet.','Es ist noch nichts veröffentlicht.','Henüz yayımlanan bir şey yok.');
  if(!current.summary||!current.datasets.timeline||!current.datasets.raw_pages)throw errors.snapshot?told(errors.snapshot):fault('This program publishes something else.','Dieses Programm veröffentlicht etwas anderes.','Bu program başka bir şey yayımlıyor.');
  const {manifest,summary,datasets}=current;
  return {request:manifest.parameters,attempt:{manifest},datasets,verdict:summary,feed:summary.feed,files:summary.files};
}
async function present(note,result){
  busy=true;
  tell('told',note);
  try{
    open(await result());
    el('story').scrollIntoView({block:'nearest'});
    el('step').focus({preventScroll:true});
  }catch(error){
    tell('told',glue(t('There is no new result. ','Es gibt kein neues Ergebnis. ','Yeni bir sonuç yok. '),reason(error)));
    source();
  }
  finally{busy=false;}
}
el('controls').onsubmit=event=>{
  event.preventDefault();
  if(busy)return;
  const {elements}=el('controls'), request=Object.fromEntries(CHOICES.map(name=>[name,elements[name].type==='checkbox'?elements[name].checked:elements[name].value]));
  present(local?t('Running in a new container. This takes a few seconds.','Läuft in einem neuen Container. Das dauert ein paar Sekunden.','Yeni bir kapsayıcıda çalışıyor. Bu birkaç saniye sürer.'):'',async()=>
    local?published((await api('/run',{project:'rewards-ingestion',cancel_after_rows:0,...request})).project):
      page.evidence.matrix.find(({request:r})=>CHOICES.every(name=>r[name]===request[name])));
};
/* A reload does not stop a run. Wait for its end, then show what it published. */
async function resumed(){
  while((await api('/progress')).active)await new Promise(resolve=>setTimeout(resolve,500));
  return published((await api('')).projects[0]);
}

async function start(){
  page=await(await fetch('./ingestion.json')).json();
  const {evidence,checks,sources}=page, day=evidence.generated_utc.slice(0,10), {dependencies:needs,limits}=evidence.matrix[0].attempt.manifest;
  tell('recorded',t(`Recorded on ${day} on a local Docker engine · Python ${needs.python} · ${needs.machine} · ${limits.memory_mb} MB and ${limits.cpu_percent}% of one CPU per choice`,
    `Aufgezeichnet am ${day} mit einer lokalen Docker Engine · Python ${needs.python} · ${needs.machine} · ${limits.memory_mb} MB und ${limits.cpu_percent}\u00a0% einer CPU je Kombination`,
    `${day} tarihinde yerel bir Docker’da kaydedildi · Python ${needs.python} · ${needs.machine} · her seçim için ${limits.memory_mb} MB bellek ve tek CPU’dan %${limits.cpu_percent} pay`));
  tell('map-origin',t(`Recorded on ${day}. Each kill had a new database and a successor that finished the feed. No other fault was on.`,
    `Aufgezeichnet am ${day}. Zu jedem harten Stopp gehörten eine neue Datenbank und ein Nachfolger, der den Feed zu Ende las. Andere Fehler waren ausgeschaltet.`,
    `${day} tarihinde kaydedildi. Her durdurma yeni bir veritabanıyla denendi ve durdurulan işçinin yerine geçen işçi kaynağı sonuna kadar okudu. Başka hiçbir hata eklenmedi.`));
  el('checklist').replaceChildren(...Object.entries(checks).map(([name,label])=>make('li',glue('✓ ',{en:label,...CHECKS[name]}))));
  el('reset').onclick();
  // Only a server without this API means a recorded page. Any other failure must stay visible.
  const state=location.hostname==='127.0.0.1'&&location.pathname==='/ingestion.html'?await api(''):null;
  local=state!==null;
  tell('mode',local?t('Local runner · every run starts a real container and measures its own times','Lokaler Runner · jeder Lauf startet einen echten Container und misst seine eigenen Zeiten','Yerel ortam · her koşu gerçek bir kapsayıcı başlatır ve kendi sürelerini ölçer'):
    t('Recorded runs · this page replays captured results and starts no container','Aufgezeichnete Läufe · diese Seite zeigt gespeicherte Ergebnisse und startet keinen Container','Kaydedilmiş koşular · bu sayfa saklanan sonuçları gösterir, kapsayıcı başlatmaz'));
  const shown={rows:t('Rows of this run','Zeilen dieses Laufs','Bu koşunun satırları'),manifest:t('Run manifest','Manifest des Laufs','Koşunun manifest’i'),...(local&&{log:t('Program log','Log des Programms','Programın günlüğü')})};
  el('file').replaceChildren(...Object.entries(shown).map(([value,label])=>write(new Option('',value),label)),
    ...Object.keys(sources).map(name=>new Option(name,name)));
  feed({states:[],place:0});
  source();
  el('run').disabled=false;
  if(local)restore(state.projects[0]);
  if(state?.active)present(t('A run is still active. Its result will appear here.','Ein Lauf ist noch aktiv. Sein Ergebnis erscheint hier.','Bir koşu hâlâ sürüyor. Sonucu burada görünecek.'),resumed);
}
function restore(project){
  // A value that was edited by hand gets its own option, so running does not replace it unnoticed.
  for(const name of project.parameters?CHOICES:[]){
    const control=el('controls').elements[name], value=project.parameters[name];
    if(control.type==='checkbox'){control.checked=value===true;continue;}
    if(![...control.options].some(option=>option.value===value))control.append(write(new Option('',value),glue(value,t(' (stored)',' (gespeichert)',' (kayıtlı)'))));
    control.value=value;
  }
  if(!project.current&&!project.errors.snapshot)return;
  // The last run may have failed. The result before it is still published.
  try{open(published({...project,last:null}));}
  catch(error){
    tell('told',glue(t('The last local result cannot be shown. ','Das letzte lokale Ergebnis lässt sich nicht anzeigen. ','Son yerel sonuç gösterilemiyor. '),reason(error)));
  }
  log=project.last?.attempt.log||'';
  source();
}
start().catch(error=>{
  tell('mode',page?glue(t('The local runner is unavailable. ','Der lokale Runner ist nicht verfügbar. ','Yerel ortam kullanılamıyor. '),reason(error)):t('The recorded runs are unavailable.','Die aufgezeichneten Läufe sind nicht verfügbar.','Kaydedilmiş koşulara ulaşılamıyor.'));
  tell('told',t('Nothing can be run.','Im Moment lässt sich nichts ausführen.','Şu an hiçbir şey çalıştırılamıyor.'));
});
