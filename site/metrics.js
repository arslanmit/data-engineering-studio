import {OUTCOMES,answers,apart,arrivals,cause,check,day,decisions,designMap,grids,hidden,lesson,original,outcome,points,query,ratio,recorded,steps as judgedSteps,tables,told,totals,unlike,unlikeSums} from './metrics-story.js';
import {fault,glue,reason,said,t,write} from './lab-words.js';
import {reported} from './runner-words.js';

const el=id=>document.getElementById(id);
const make=(tag,words,name='')=>{
  const item=Object.assign(document.createElement(tag),{className:name});
  return words===undefined?item:write(item,words);
};
const tell=(id,words)=>write(el(id),words);
const CHOICES=['clock','split_refund','late_refund','day','refunds','export'], NAME='rewards-metrics', LABEL='./metrics.json';
const REFUNDS={award_day:t('On the day of its award','Am Tag der Belohnung','Ödülünün gününde'),arrival_day:t('On the day it arrives','Am Tag der Ankunft','Geldiği gün'),
  join_first:t('Joined part by part','Teil für Teil verknüpft','Parça parça bağlı'),drop_award:t('Removes its whole award','Löscht die ganze Belohnung','Ödülünü tümden siler')};
const DAYS={utc:t('UTC day','UTC-Tag','UTC günü'),session:t('Day of the session','Tag der Session','Oturumun günü')};
const MODES={replace:t('every row again','jede Zeile neu','her satır yeniden'),append:t('only new days','nur neue Tage','yalnızca yeni günler')};
const SHORT={right:t('Both right','Beide richtig','İkisi de doğru'),file:t('File wrong','Datei falsch','Dosya yanlış'),both:t('Both wrong, same','Beide falsch, gleich','İkisi yanlış, aynı'),
  apart:t('Both wrong, different','Beide falsch, verschieden','İkisi yanlış, farklı'),sql:t('SQL wrong','SQL falsch','SQL yanlış')};
// The checks have their names in metrics/acceptance.py, in English only.
const CHECKS={
  every_run_is_complete:{de:'Jeder Lauf enthält alle seine Builds, Berichte und Dateien',tr:'Her koşuda bütün derlemeler, raporlar ve dosyalar var'},
  both_reports_agree:{de:'SQL und die exportierte Datei stimmen an jedem Tag und in jeder Summe jeder Kohorte überein',tr:'SQL ile dışa aktarılan dosya her kohortun her gününde ve her toplamında aynı'},
  both_reports_match_the_raw_rows:{de:'Beide stimmen nach jedem Build mit einer Berechnung aus den Rohdaten überein',tr:'İkisi de her derlemeden sonra ham satırlardan yapılan hesaba uyuyor'},
  late_refund_changes_only_the_day_of_its_award:{de:'Eine späte Erstattung ändert den Tag ihrer Belohnung und sonst nichts',tr:'Geç gelen iade ödülünün gününü değiştiriyor, başka hiçbir şeyi değiştirmiyor'},
  days_do_not_follow_the_clock:{de:'Fünf Uhren exportieren dieselben Zeilen, denn ein Tag ist ein UTC-Tag',tr:'Beş farklı saatteki bilgisayar aynı satırları yazıyor, çünkü gün UTC günüdür'},
  every_design_ends_as_predicted:{de:'Alle 128 Kombinationen verlaufen Build für Build wie auf dem Papier vorhergesagt',tr:'128 birleşimin hepsi her derlemede kâğıt üzerinde beklendiği gibi gidiyor'},
  reconciliation_names_every_difference:{de:'Der Abgleich nennt genau die Zahlen, die sich unterscheiden',tr:'Karşılaştırma tam olarak farklı çıkan sayıları söylüyor'},
  every_wrong_report_is_noticed:{de:'Jeder falsche Bericht fällt auf, auch wenn beide denselben Fehler machen',tr:'Her yanlış rapor fark ediliyor, ikisi aynı hatayı yapsa bile'},
  larger_feeds_are_right_after_every_build:{de:'Größere Feeds mit allen Arten von Erstattungen stimmen nach jedem Build',tr:'Her tür iadeyi içeren daha büyük kaynaklar her derlemeden sonra doğru'},
  points_match_the_ingestion:{de:'Die Kohorten enthalten die Belohnungen und Punkte, die auch die Ingestion gezählt hat',tr:'Kohortlardaki ödül ve puanlar, veri alımı aşamasının saydıklarıyla aynı'},
  order_and_repetition_change_nothing:{de:'Eine andere Reihenfolge der Rohdaten und ein zweiter Start des Jobs ändern nichts',tr:'Ham satırların sırası ve işin ikinci kez başlaması hiçbir şeyi değiştirmiyor'},
  problem_publishes_nothing:{de:'Ein Unterschied oder ein fehlgeschlagener Test lässt den letzten Snapshot stehen',tr:'Bir fark ya da başarısız bir test son anlık görüntüyü yerinde bırakıyor'},
};
let page, run=null, judged='', local=false, busy=false, asking=0, picked=false, log='', loaded='';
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
  const {steps}=run, last=index===steps.length-1, {days,reports}=grids(steps,index);
  for(const report of reports)picture(report,days,last);
  arrived(index);
  tell('told',last?glue(told(steps,index),' ',judged):told(steps,index));
  el('position').textContent=index+1+' / '+steps.length;
  el('step').value=index+1;
  write(el('step'),t(`Build ${steps[index].build.build}, ${index+1} of ${steps.length}`,`Build ${steps[index].build.build}, ${index+1} von ${steps.length}`,`${steps[index].build.build}. derleme, ${index+1} / ${steps.length}`),'aria-valuetext');
  el('back').disabled=index===0;
  el('next').disabled=el('end').disabled=el('pending').hidden=last;
  el('result').hidden=el('verdict').hidden=!last;
}
function arrived(index){
  const {awards,refunds}=arrivals(run,run.steps,index), chip=(name,...lines)=>{
    const item=make('li',undefined,name);
    item.append(...lines.map((line,place)=>make(place?'span':'b',line)));
    return item;
  };
  el('arrived').replaceChildren(...awards.map(({event_id,player,points:value,event_time})=>chip('award-in',t('Award '+event_id,'Belohnung '+event_id,event_id+' ödülü'),
      t(`player ${player}, ${points(value).en}`,`Spieler ${player}, ${points(value).de}`,`oyuncu ${player}, ${points(value).tr}`),glue(day(event_time.slice(0,10)),' '+event_time.slice(11,19)))),
    ...refunds.map(({refund_id,event_id,points:value,state,waited})=>chip('refund-in',t('Refund '+refund_id,'Erstattung '+refund_id,refund_id+' iadesi'),
      t(`takes ${points(value).en} back from award ${event_id}`,`nimmt Belohnung ${event_id} ${points(value).de}`,`${event_id} ödülünden ${points(value).tr} geri alıyor`),
      ...(waited?[t('has waited and counts now','hat gewartet und zählt jetzt','bekledi ve artık sayılıyor')]:state==='counts'?[]:[t('does not count','zählt nicht','sayılmıyor')]))));
  if(!awards.length&&!refunds.length)el('arrived').append(chip('',t('Nothing that counts','Nichts, was zählt','Sayılan bir şey yok')));
}
function picture({name,cohorts},days,last){
  const target=el(name+'-report'), row=make('tr'), body=document.createElement('tbody'), top=document.createElement('thead');
  if(name==='file'&&!run.steps[el('step').value-1]?.file.rows&&!cohorts.some(({cells})=>cells.some(cell=>cell?.rows.length))){
    const problem=make('td',t('This file cannot be read.','Diese Datei ist nicht lesbar.','Bu dosya okunamıyor.'),'bad');
    row.append(problem);
    target.replaceChildren(row);
    return;
  }
  row.append(Object.assign(make('th',t('Cohort','Kohorte','Kohort')),{scope:'col'}),...days.map(date=>Object.assign(make('th',day(date,'short')),{scope:'col'})));
  top.append(row);
  body.append(...cohorts.map(({cohort,players,cells})=>{
    // A change of the language writes the words of an element again, so an element with words holds no other one.
    const line=make('tr'), head=Object.assign(make('th'),{scope:'row'});
    head.append(make('span',day(cohort)),make('small',players===undefined?cells.some(cell=>cell?.rows.length)?t('without day 0','ohne Tag 0','0. gün yok'):t('not here','nicht hier','burada yok'):t(`${players} ${players===1?'player':'players'}`,`${players} ${players===1?'Spieler':'Spieler'}`,`${players} oyuncu`)));
    line.append(head,...cells.map(cell=>{
      if(!cell)return make('td');
      const {rows:[found,...more],fresh,differs,wrong}=cell, item=make('td',undefined,[found?'':'none',fresh?'fresh':'',differs?'differs':'',last&&wrong?'wrong':''].filter(Boolean).join(' '));
      item.append(make('b',found?[found,...more].map(row=>String(row.net_points).replace('-','−')).join(' + '):'–'));
      if(found?.refunded_points&&!more.length)item.append(make('small',`${found.gross_points} − ${found.refunded_points}`));
      if(last&&wrong)item.append(make('i',t('✗ wrong','✗ falsch','✗ yanlış')));
      else if(differs)item.append(make('i',t('≠ differs','≠ anders','≠ farklı')));
      else if(fresh)item.append(make('i',t('new','neu','yeni')));
      return item;
    }));
    return line;
  }));
  target.replaceChildren(top,body);
}
function legend(){
  el('legend').replaceChildren(...[['','12',t('Points left. Below: earned minus refunded','Übrige Punkte. Darunter: verdient minus erstattet','Kalan puan. Altında: kazanılan eksi iade')],['fresh','12',t('new or changed in this build','neu oder geändert in diesem Build','bu derlemede yeni ya da değişmiş')],
    ['differs','≠',t('the two reports differ','die Berichte unterscheiden sich','iki rapor farklı')],['wrong','✗',t('not what the raw rows say, shown at the end','widerspricht den Rohdaten, sichtbar am Ende','ham satırlara uymuyor, en sonda görünür')]].map(([kind,sign,meaning])=>{
    const item=make('li');
    item.append(make('span',sign,'cell '+kind),make('span',meaning));
    return item;
  }));
}
const at=()=>el('step').value-1;
const go=index=>{
  if(!run)return;
  const target=Math.min(Math.max(0,index),run.steps.length-1);
  el('step').value=target+1;
  show(target);
};
el('step').oninput=()=>go(at());
for(const [id,target] of Object.entries({back:()=>at()-1,next:()=>at()+1,end:()=>run.steps.length-1}))el(id).onclick=()=>{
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
// Only the first letter, because SQL stays SQL.
const small=(text,locale)=>text[0].toLocaleLowerCase(locale)+text.slice(1);
const OUTCOME_NOTE=(found,guess)=>!guess?'':guess===found?t(' You predicted this.',' Das hast du getippt.',' Tahminin tuttu.'):
  t(` You predicted: ${small(OUTCOMES[guess].en,'en')}.`,` Dein Tipp war: „${OUTCOMES[guess].de}“.`,` Tahminin şuydu: ${small(OUTCOMES[guess].tr,'tr')}.`);
function result(guess){
  const last=run.steps.at(-1), found=outcome(last), {right:{cohort_day:right,cohort_total}}=last;
  judged=glue((found==='right'?'✓ ':'✗ '),OUTCOMES[found],'.',OUTCOME_NOTE(found,guess));
  tell('verdict',judged);
  // SQL reports its totals itself. Whoever reads the file has to add up its days.
  const reports=[cohort_total,last.total,last.file.rows&&totals(last.file.rows)], cohorts=[...new Set(reports.flatMap(rows=>(rows||[]).map(row=>row.cohort_day)))].sort();
  const cell=(rows,cohort,truth)=>{
    const [row,...more]=rows?.filter(({cohort_day})=>cohort_day===cohort)??[];
    // A cohort that the raw rows do not have is rightly not there.
    const lost=!row&&truth&&(!rows||truth.cohort_day);
    if(!row)return make('td',glue(lost?'✗ ':'',rows?t('not there','fehlt','yok'):t('not readable','nicht lesbar','okunamıyor')),lost?'bad':'');
    const each=ratio(row.net_points_per_player), fine=!truth||!unlike([row,...more],[truth]).length;
    const item=make('td',undefined,truth?fine?'good':'bad':'');
    item.append(make('span',glue(fine?'':'✗ ',...more.flatMap(other=>[points(other.net_points),' + ']),points(row.net_points))),
      make('small',more.length?t(`in ${more.length+1} rows`,`in ${more.length+1} Zeilen`,`${more.length+1} satırda`):t(`${each.en} per player`,`${each.de} je Spieler`,`oyuncu başına ${each.tr}`)));
    return item;
  };
  const truth=cohort=>cohort_total.find(({cohort_day})=>cohort_day===cohort)??{};
  table('totals',[t('Cohort','Kohorte','Kohort'),t('Raw rows','Rohdaten','Ham satırlar'),'SQL',t('File','Datei','Dosya')],
    cohorts.map(cohort=>[day(cohort),cell(reports[0],cohort),cell(reports[1],cohort,truth(cohort)),cell(reports[2],cohort,truth(cohort))]));
  const sums=unlikeSums(last.total,cohort_total).length, each=unlike(last.total,cohort_total).length, wrong=[last.sql,last.file.rows].map(rows=>rows?apart(rows,right).length:right.length), count=(number,one,many)=>number===1?one:many;
  tell('cells',glue(!wrong[0]&&!wrong[1]?right.length===1?t('The only cell is right in both reports.','Das einzige Feld stimmt in beiden Berichten.','Tek hücre iki raporda da doğru.'):t(`All ${right.length} cells are right in both reports.`,`Alle ${right.length} Felder stimmen in beiden Berichten.`,`${right.length} hücrenin hepsi iki raporda da doğru.`):
    glue(t(`Wrong cells: ${wrong[0]} in SQL and ${wrong[1]} in the file.`,`Falsche Felder: ${wrong[0]} in SQL und ${wrong[1]} in der Datei.`,`Yanlış hücre sayısı: SQL’de ${wrong[0]}, dosyada ${wrong[1]}.`),
      hidden(last)?t(' A total looks right here although some of its days are wrong.',' Eine Summe sieht hier richtig aus, obwohl einige ihrer Tage falsch sind.',' Burada bir toplam doğru görünüyor, ama bazı günleri yanlış.'):''),
    !wrong[0]&&sums?t(` But SQL reports wrong totals for ${sums} ${count(sums,'cohort','cohorts')}.`,` Aber SQL meldet für ${sums} ${count(sums,'Kohorte','Kohorten')} falsche Summen.`,` Ama SQL ${sums} kohort için yanlış toplam veriyor.`):
      !wrong[0]&&each?t(` But SQL reports wrong points per player for ${each} ${count(each,'cohort','cohorts')}.`,` Aber SQL meldet für ${each} ${count(each,'Kohorte','Kohorten')} falsche Punkte je Spieler.`,` Ama SQL ${each} kohort için oyuncu başına yanlış puan veriyor.`):''));
  table('answers',[t('Question','Frage','Soru'),t('What this run finds','Was dieser Lauf findet','Bu koşunun bulduğu')],answers(last).map(([question,{ok,text}])=>[question,make('td',glue(ok?'✓ ':'✗ ',text),ok?'good':'bad')]));
  tell('lesson',lesson(run));
  const fits=!local||original(run,page);
  el('changed').hidden=fits;
  el('explained').hidden=!fits;
  if(!fits)return;
  el('decision').replaceChildren(...decisions(run).map(([choice,consequence])=>{
    const item=make('li');
    item.append(make('strong',glue(choice,'. ')),make('span',consequence));
    return item;
  }));
  const map=designMap(page,run.request), cells=map.flatMap(row=>row.cells), good=cells.filter(cell=>cell.found==='right').length, silent=cells.filter(cell=>cell.found==='both').length;
  tell('overview',glue(t(`${good} of ${cells.length} designs ${count(good,'is','are')} right this time.`,`Diesmal ${count(good,'stimmt','stimmen')} ${good} von ${cells.length} Entwürfen.`,`Bu kez ${cells.length} tasarımdan ${good} tanesi doğru.`),
    silent?t(` In ${silent} wrong ${count(silent,'one','ones')}, both reports agree.`,` In ${silent} ${count(silent,'falschen','falschen')} sind beide Berichte gleich.`,` Yanlışların ${silent} tanesinde iki rapor birbirini tutuyor.`):'',
    t(' Only the design with the UTC day, refunds on the day of the award and every row again is right with every event.',' Nur der Entwurf mit UTC-Tag, Erstattung am Tag der Belohnung und jeder Zeile neu stimmt bei jedem Ereignis.',' Bütün olaylarda yalnızca UTC gününü alan, iadeyi ödülünün gününde sayan ve her satırı yeniden yazan tasarım doğru kalıyor.')));
  table('map',[t('A refund','Eine Erstattung','İade'),...Object.keys(page.choices.day).flatMap(zone=>page.choices.export.map(mode=>glue(DAYS[zone],', ',MODES[mode])))],
    map.map(({refunds,cells})=>[REFUNDS[refunds]??refunds,...cells.map(({found,chosen})=>make('td',glue(found==='right'?'✓ ':'✗ ',SHORT[found]),[found==='right'?'exact':'changed',chosen&&'now'].filter(Boolean).join(' ')))]));
}
function open(record,predicted=''){
  run=record;
  const {request:r}=run, chosen=name=>[...el('controls').elements[name].options].find(({value})=>value===r[name])?.text??r[name];
  // The lists hold the words of their choices, so they are asked again after each change of the language.
  tell('shown',()=>[chosen('clock'),chosen('day'),chosen('refunds'),chosen('export')].join(' · '));
  Object.assign(el('step'),{max:run.steps.length,disabled:false});
  el('ask').disabled=false;
  if(el('sql').value===loaded)reset();else forget();
  result(predicted);
  if(!picked)el('file').value='project/'+(Object.values(page.choices.refunds[r.refunds]||{})[0]||Object.values(page.choices.day[r.day]||{})[0]||'models/metrics/cohort_day.sql');
  source();
  go(0);
}

/* The own definition in the browser */
function forget(){
  asking++; // Drop the answer to an older question.
  el('found').replaceChildren();
  if(run)tell('answered',t('The tables of the run above are ready.','Die Tabellen des Laufs oben sind bereit.','Yukarıdaki koşunun tabloları hazır.'));
}
function reset(){
  const files=run?.files??Object.fromEntries(Object.entries(page.sources).map(([name,body])=>[name.replace('project/',''),body]));
  el('sql').value=query(files,page.choices,run?{...run.request,build:run.steps.at(-1).build.build}:{day:'utc',refunds:'award_day'});
  loaded=el('sql').value;
  el('zones').hidden=(run?.request.day??'utc')==='utc';
  forget();
}
el('reset').onclick=reset;
el('ask').onclick=async()=>{
  const turn=++asking, right=run.steps.at(-1).right.cohort_day;
  el('found').replaceChildren();
  tell('answered',t('Loading DuckDB and asking…','Lädt DuckDB und fragt …','DuckDB yükleniyor ve soruluyor…'));
  let words, answer={columns:[],rows:[]};
  try{
    const {execute}=await import('./duck-engine.js').catch(error=>{throw fault(error.message,'Der Browser konnte die Datei nicht laden, die DuckDB startet.','Tarayıcı, DuckDB’yi başlatan dosyayı yükleyemedi.');});
    if(turn!==asking)return; // A second click can overtake the first one while the engine loads.
    // A comment in front of a query is no other statement.
    const own=el('sql').value.replace(/^(?:\s|--[^\n]*(?:\n|$)|\/\*[^]*?\*\/)+/,'');
    // Text looks the same in every browser. DuckDB would send a day as a number.
    answer=await execute(tables(run),`SELECT COLUMNS(*)::VARCHAR FROM (${own.trim().replace(/;$/,'')}\n) ORDER BY ALL`,false,500);
    const {ok,text}=check(answer,right);
    words=glue(ok?'✓ ':'✗ ',text);
  }catch(error){words=glue(t('DuckDB stopped: ','DuckDB hat abgebrochen: ','DuckDB durdu: '),reason(error));}
  if(turn!==asking)return;
  tell('answered',words);
  // The names of the columns and the values belong to the query, so they stay as they are in each language.
  if(answer.rows.length)el('found').replaceChildren(...[answer.columns,...answer.rows].map((values,index)=>{
    const row=document.createElement('tr');
    row.append(...values.map(value=>Object.assign(document.createElement(index?'td':'th'),{textContent:value??'NULL'})));
    return row;
  }));
};

/* Runs */
function source(){
  const name=el('file').value, code=file(name)??(name==='log'?log||null:!run?null:name==='csv'?run.steps.map(({build,file:{text}})=>`# build ${build.build}\n${text}`).join('\n'):
    name==='rows'?run.steps.flatMap(({build,sql})=>sql.map(row=>`build ${build.build} · ${JSON.stringify(row)}`)).join('\n'):JSON.stringify(run.attempt.manifest,null,2));
  el('source').replaceChildren(code??make('span',name==='log'?t('No log is available. The local runner keeps the log of the last run until it stops.','Es gibt kein Log. Der lokale Runner behält das Log des letzten Laufs, bis er beendet wird.','Günlük yok. Yerel ortam, son koşunun günlüğünü kapanana kadar saklar.'):
    t('Run once to see this.','Starte einen Lauf, dann siehst du es hier.','Bunu görmek için bir kez çalıştır.')));
}
el('file').onchange=()=>{picked=true;source();};
const problem=(message,rest='')=>fault(glue(typeof message==='string'?reported(message):message,rest&&' '+rest));
async function api(path,body){
  const response=await fetch('/api/metrics'+path,body&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).catch(()=>{throw fault('The local runner does not answer.','Der lokale Runner antwortet nicht.','Yerel ortam yanıt vermiyor.');});
  if(response.status===404&&!path)return null; // This server does not offer the exercise.
  const data=await response.json().catch(()=>{throw fault('The local runner gave no readable answer.','Die Antwort des lokalen Runners ist nicht lesbar.','Yerel ortamın yanıtı okunamadı.');});
  if(data.error)throw problem(data.error);
  if(!response.ok)throw fault('The local runner failed.','Im lokalen Runner ist ein Fehler aufgetreten.','Yerel ortam hata verdi.');
  return data;
}
/* Say why the last run published nothing. After a restart of the runner only its history knows, without the log. */
function failure({last,runs}){
  const attempt=last?.attempt??runs?.[0];
  log=last?.attempt.log||'';
  return !attempt||attempt.manifest.status==='succeeded'?null:problem(attempt.reason||
    (attempt.manifest.status==='timed_out'?t('The run exceeded its time limit.','Der Lauf hat sein Zeitlimit überschritten.','Koşu süre sınırını aştı.'):t('The run was cancelled.','Der Lauf wurde abgebrochen.','Koşu iptal edildi.')),cause(log));
}
function finished(project){
  const failed=failure(project);
  if(failed)throw failed;
  return published(project);
}
function published({current,errors}){
  if(!current)throw errors.snapshot?problem(errors.snapshot):fault('Nothing is published yet.','Es ist noch nichts veröffentlicht.','Henüz yayımlanan bir şey yok.');
  if(!current.summary)throw errors.snapshot?problem(errors.snapshot):fault('This program publishes something else.','Dieses Programm veröffentlicht etwas anderes.','Bu program başka bir şey yayımlıyor.');
  const {manifest,summary:{files,fct_award,arrived,refund,...found},datasets}=current;
  if(manifest.parameters.mode!=='story')throw fault('This run told several stories or used several clocks, and the page shows only one of each. Set mode to story in parameters.json.','Dieser Lauf hat mehrere Geschichten erzählt oder mehrere Uhren benutzt, und die Seite zeigt nur je eine. Setze mode in parameters.json auf story.','Bu koşu birden çok hikâye anlattı ya da birden çok saat kullandı, sayfa ise her birinden yalnızca birini gösterir. parameters.json içinde mode değerini story yap.');
  return {request:manifest.parameters,attempt:{manifest},files,fct_award,arrived,refund,steps:judgedSteps(datasets,found)};
}
/* The old story stays usable during a local run, so the sign of the run has a place of its own. */
function wait(active){
  busy=active;
  // A disabled button would drop the focus.
  el('run').setAttribute('aria-disabled',active);
  tell('run',active&&local?t('Running…','Läuft …','Çalışıyor…'):t('Run','Ausführen','Çalıştır'));
  tell('running',run?t('A run is active. Everything below is from the run before it.','Ein Lauf ist aktiv. Alles darunter stammt noch vom Lauf davor.','Bir koşu sürüyor. Aşağıdaki her şey bir önceki koşudan.'):
    t('A run is active.','Ein Lauf ist aktiv.','Bir koşu sürüyor.'));
  el('running').hidden=!active||!local;
}
const NONE=t('There is no new result. ','Es gibt kein neues Ergebnis. ','Yeni bir sonuç yok. ');
async function present(note,result,predicted){
  const from=document.activeElement;
  wait(true);
  tell('told',note);
  try{
    open(await result(),predicted);
    // Do not pull away a visitor who has gone on to another part of the page.
    if([from,document.body].includes(document.activeElement)||el('story').contains(document.activeElement)){
      el('story').scrollIntoView({block:'nearest'});
      el('step').focus({preventScroll:true});
    }
  }catch(error){
    tell('told',glue(NONE,reason(error)));
    source();
  }
  finally{wait(false);}
}
el('controls').onsubmit=event=>{
  event.preventDefault();
  if(busy)return;
  const {elements}=el('controls'), request=Object.fromEntries(CHOICES.map(name=>[name,elements[name].type==='checkbox'?elements[name].checked:elements[name].value]));
  present(local?t('dbt is building in a new container. This takes about ten seconds.','dbt baut in einem neuen Container. Das dauert etwa zehn Sekunden.','dbt yeni bir kapsayıcıda derliyor. Bu yaklaşık on saniye sürer.'):'',async()=>
    local?finished((await api('/run',{project:NAME,cancel_after_rows:0,...request})).project):recorded(page,request),elements.prediction.value);
};
/* A reload does not stop a run. Wait for its end, then show what it published. */
async function resumed(){
  while((await api('/progress')).active)await new Promise(resolve=>setTimeout(resolve,500));
  return finished((await api('')).projects[0]);
}

async function start(){
  page=await(await fetch(LABEL)).json();
  const {evidence,checks,sources}=page, date=evidence.generated_utc.slice(0,10), {dependencies:{python,machine,packages},limits}=evidence.designs[0].attempt.manifest;
  tell('recorded',t(`Recorded on ${date} on a local Docker engine · Python ${python} · dbt ${packages['dbt-core']} · DuckDB ${packages.duckdb} · ${machine} · ${limits.memory_mb} MB and ${limits.cpu_percent/100} CPU per run`,
    `Aufgezeichnet am ${date} mit einer lokalen Docker Engine · Python ${python} · dbt ${packages['dbt-core']} · DuckDB ${packages.duckdb} · ${machine} · ${limits.memory_mb} MB und ${limits.cpu_percent/100} CPU je Lauf`,
    `${date} tarihinde yerel bir Docker’da kaydedildi · Python ${python} · dbt ${packages['dbt-core']} · DuckDB ${packages.duckdb} · ${machine} · koşu başına ${limits.memory_mb} MB bellek ve ${limits.cpu_percent/100} CPU`));
  el('checklist').replaceChildren(...Object.entries(checks).map(([name,label])=>make('li',glue('✓ ',{en:label,...CHECKS[name]}))));
  legend();
  reset();
  // Only a server without this API means a recorded page. Any other failure must stay visible.
  const state=location.hostname==='127.0.0.1'&&location.pathname==='/metrics.html'?await api(''):null;
  local=state!==null;
  tell('mode',local?t('Local runner · every run starts dbt in a real container','Lokaler Runner · jeder Lauf startet dbt in einem echten Container','Yerel ortam · her koşu dbt’yi gerçek bir kapsayıcıda başlatır'):
    t('Recorded runs · this page replays captured results and starts no container','Aufgezeichnete Läufe · diese Seite zeigt gespeicherte Ergebnisse und startet keinen Container','Kaydedilmiş koşular · bu sayfa saklanan sonuçları gösterir, kapsayıcı başlatmaz'));
  const shown={csv:t('File after each build','Die Datei je Build','Derlemelere göre dosya'),rows:t('Rows of the SQL report','Zeilen des SQL-Berichts','SQL raporunun satırları'),manifest:t('Run manifest','Manifest des Laufs','Koşunun manifest’i'),
    ...(local&&{log:t('Program log','Log des Programms','Programın günlüğü')})};
  el('file').replaceChildren(...Object.keys(sources).map(name=>new Option(name.replace(/^project\/(models\/metrics\/)?/,''),name)),...Object.entries(shown).map(([value,label])=>write(new Option('',value),label)));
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
    control.dispatchEvent(new Event('change',{bubbles:true})); // The picture above offers one of these choices too.
  }
  const failed=failure(project);
  source();
  if(project.current||project.errors.snapshot)try{open(published(project));}
  catch(error){
    tell('told',glue(t('The last local result cannot be shown. ','Das letzte lokale Ergebnis lässt sich nicht anzeigen. ','Son yerel sonuç gösterilemiyor. '),reason(error)));
    return;
  }
  // The form holds the values of the failed run, and the story is older.
  if(failed)tell('told',glue(NONE,reason(failed),run?t(' The story is from the run before it.',' Die Schritte stammen noch vom Lauf davor.',' Aşağıdaki adımlar bir önceki koşudan.'):''));
}
start().catch(error=>{
  tell('mode',page?glue(t('The local runner is unavailable. ','Der lokale Runner ist nicht verfügbar. ','Yerel ortam kullanılamıyor. '),reason(error)):t('The recorded runs are unavailable.','Die aufgezeichneten Läufe sind nicht verfügbar.','Kaydedilmiş koşulara ulaşılamıyor.'));
  tell('told',t('Nothing can be run.','Im Moment lässt sich nichts ausführen.','Şu an hiçbir şey çalıştırılamıyor.'));
});
