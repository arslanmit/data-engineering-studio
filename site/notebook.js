import {studio} from './session.js';
import {execute} from './duck-engine.js';
import {fault,glue,numbers,reason,report,t,write} from './lab-words.js';
import {explained,reported} from './runner-words.js';

const el=id=>document.getElementById(id);
const node=(tag,words)=>write(document.createElement(tag),words);
const tell=(id,words)=>write(el(id),words);
const LANGUAGES={duck:'DuckDB SQL',sql:'Spark SQL',pyspark:'PySpark',scala:'Scala'};
const sample={
  duck:'SELECT id % 3 AS team, SUM(id) AS points\nFROM range(12) AS t(id) GROUP BY team ORDER BY team',
  sql:'SELECT SUM(id) AS total FROM range(5)',
  pyspark:'spark.range(5).groupBy().sum("id").show()',
  scala:'spark.range(5).groupBy().sum("id").show()'
};
let local=false;
if(location.hostname==='127.0.0.1' && location.pathname==='/notebook.html'){
  try {local=(await (await fetch('/api/runtime')).json()).spark===true;} catch { /* static preview */ }
}
tell('runtime',local?t('Local runner · Spark + DuckDB','Lokaler Runner · Spark + DuckDB','Yerel ortam · Spark + DuckDB'):t('Browser · DuckDB only','Browser · nur DuckDB','Tarayıcı · yalnızca DuckDB'));
tell('scope',local?
  t('Run cell and Run all use independent containers. Use Run selected together for shared state.',
    '„Zelle ausführen“ und „Alle ausführen“ nehmen für jede Zelle einen eigenen Container. Sollen Zellen ihren Zustand teilen, nimm „Auswahl zusammen ausführen“.',
    '“Hücreyi çalıştır” ve “Hepsini çalıştır” her hücreye ayrı bir kapsayıcı açar. Hücreler durumu (state) paylaşsın istiyorsan “Seçilenleri birlikte çalıştır” düğmesini kullan.'):
  t('Run DuckDB here. Spark SQL, PySpark and Scala remain editable examples until opened with the local runner. Save explicitly to keep code in this browser.',
    'DuckDB läuft hier. Spark SQL, PySpark und Scala kannst du hier nur bearbeiten. Zum Ausführen öffne die Seite mit dem lokalen Runner. Dein Code bleibt nur in diesem Browser, wenn du ihn speicherst.',
    'DuckDB burada çalışır. Spark SQL, PySpark ve Scala hücrelerini burada yalnızca değiştirebilirsin. Çalıştırmak için sayfayı yerel ortamda aç. Kodun bu tarayıcıda kalsın istiyorsan kaydet.'));
async function post(path,body){
  const r=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
    .catch(error=>{throw fault(error.message,'Der lokale Runner antwortet nicht.','Yerel ortam yanıt vermiyor.');});
  const data=await r.json().catch(error=>{throw fault(error.message,'Die Antwort des lokalen Runners ist nicht lesbar.','Yerel ortamın yanıtı okunamadı.');});
  if(!r.ok||data.error)throw Object.assign(fault(data.error?reported(data.error):t('Runner failed','Fehler im lokalen Runner','Yerel ortam hata verdi')),{printed:data.output});
  return data;
}
function ready(){
  for(const cell of el('cells').children){
    const locked=!local && cell.querySelector('select').value!=='duck';
    const run=cell.querySelector('.execute');
    run.disabled=locked;
    write(run,locked?t('Local Spark required','Lokales Spark nötig','Yerel Spark gerekir'):t('▶ Run cell','▶ Zelle ausführen','▶ Hücreyi çalıştır'));
    cell.querySelector('.remove').disabled=el('cells').childElementCount===1;
  }
}
async function run(cells){
  el('cells').inert=el('session').inert=el('io-tools').inert=true;
  el('add').disabled=el('all').disabled=true;
  try {
    for(const cell of cells){
      const lang=cell.querySelector('select').value, code=cell.querySelector('textarea').value;
      const out=cell.querySelector('pre');
      if(lang!=='duck'&&!local){ report(out,t('Skipped · local Spark required','Übersprungen · lokales Spark nötig','Atlandı · yerel Spark gerekir'));continue; }
      report(out,t('Running '+lang+'…',LANGUAGES[lang]+' läuft …',LANGUAGES[lang]+' çalışıyor…'));
      try {
        if(lang==='duck'){
          const {columns,rows,elapsedMs}=await execute('',code);
          const took=elapsedMs.toFixed(1);
          report(out,t('DuckDB · '+took+' ms','DuckDB · '+took.replace('.',',')+' ms','DuckDB · '+took.replace('.',',')+' ms'),[columns,...rows].map(r=>r.join('    ')).join('\n'));
        } else {
          const data=await post('cell',{language:lang,code});
          report(out,t('Spark · '+lang,'Spark · '+LANGUAGES[lang],'Spark · '+LANGUAGES[lang]),data.output);
        }
      } catch(error){
        report(out,glue(t('Stopped · ','Abgebrochen · ','Durdu · '),reason(error)),error.printed);
        break;
      }
    }
  } finally {
    el('cells').inert=el('session').inert=el('io-tools').inert=false;
    el('add').disabled=el('all').disabled=false;
  }
}
function add(lang){
  const cell=el('cell').content.firstElementChild.cloneNode(true);
  const select=cell.querySelector('select'), editor=cell.querySelector('textarea');
  const drafts={...sample};
  // The template is no part of the page, so its words get their twins here.
  for(const [place,words] of [['.language',t('Language','Sprache','Dil')],['.share',t('Share','Auswählen','Seç')],['.remove',t('Remove','Entfernen','Sil')]]) write(cell.querySelector(place),words);
  write(editor,t('Cell code','Code der Zelle','Hücrenin kodu'),'aria-label');
  select.value=lang;
  editor.value=drafts[lang];
  editor.oninput=()=>{ drafts[select.value]=editor.value;cell.querySelector('pre').replaceChildren(); };
  select.onchange=()=>{editor.value=drafts[select.value];editor.oninput();ready();};
  cell.querySelector('.execute').onclick=()=>run([cell]);
  cell.querySelector('.remove').onclick=()=>{cell.remove();ready();};
  editor.onkeydown=e=>{
    if(e.shiftKey && e.key==='Enter'){e.preventDefault();cell.querySelector('.execute').click();}
  };
  el('cells').append(cell);
  ready();
}
Object.keys(sample).forEach(add);
studio(local,add,post);
el('add').onclick=()=>add('duck');
el('all').onclick=()=>run([...el('cells').children]);
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));

let deadline, timer, generation=0;
const mode=local?t('Private DuckDB tests','Verdeckte DuckDB-Tests','Gizli DuckDB testleri'):t('Public sample only','Nur öffentliches Beispiel','Yalnızca açık örnek');
tell('grade',mode);
const initialSQL=el('example').textContent;
const drafts={sum:el('answer').value,count:el('answer').value};
let counting=false;
el('question').onchange=()=>{
  drafts[counting?'count':'sum']=el('answer').value;
  counting=el('question').value==='count';
  el('answer').value=drafts[el('question').value];
  // Both questions and both reasons stand in the page.
  for(const part of document.querySelectorAll('[data-question]')) part.hidden=part.dataset.question!==el('question').value;
  el('example').textContent=counting?initialSQL.replace('SUM(points) AS total','COUNT(*) AS awards'):initialSQL;
  el('start').click();
};
el('start').onclick=()=>{
  generation++;
  clearInterval(timer);
  deadline=Date.now()+180000;
  el('submit').disabled=false;
  el('solution').open=false;
  tell('grade',mode);
  tell('start',t('Restart','Neu starten','Yeniden başlat'));
  function tick(){
    const seconds=Math.max(0,Math.ceil((deadline-Date.now())/1000));
    tell('timer',t(seconds+' s',seconds+' s',seconds+' sn'));
    if(!seconds){
      clearInterval(timer);
      el('submit').disabled=true;
      tell('grade',t('Time up. Review the solution or restart.','Die Zeit ist um. Sieh dir die Lösung an oder starte neu.','Süre doldu. Çözüme bak ya da yeniden başlat.'));
    }
  }
  tick();
  timer=setInterval(tick,500);
};
el('answer').oninput=()=>{generation++;tell('grade',mode);el('submit').disabled=!(deadline>Date.now());};
el('submit').onclick=async()=>{
  if(Date.now()>=deadline) return;
  const id=++generation, code=el('answer').value;
  el('submit').disabled=true;
  tell('grade',t('Checking…','Prüft …','Kontrol ediliyor…'));
  let msg,pass=false;
  try {
    if(local){
      const result=await post('grade',{language:counting?'sql-count':'sql',code});
      pass=result.passed;
      msg=reported(result.output);
    } else {
      const r=await execute('CREATE TABLE events(player INT, points INT); INSERT INTO events VALUES (1,5),(1,5),(2,-3),(3,2)',code);
      pass=counting
        ? r.columns.join(',')==='player,awards' && JSON.stringify(r.rows)==='[[1,2],[3,1]]'
        : r.columns.join(',')==='player,total' && JSON.stringify(r.rows)==='[[1,10],[3,2]]';
      msg=pass?t('Public sample passed. Private checks require the local runner.','Das öffentliche Beispiel ist bestanden. Für die verdeckten Prüfungen brauchst du den lokalen Runner.','Açık örnek geçti. Gizli kontroller yerel ortam ister.'):
        t('Check aliases, positive points and row order.','Prüfe die Spaltennamen, die positiven Punkte und die Reihenfolge der Zeilen.','Sütun adlarına, pozitif puanlara ve satırların sırasına bak.');
    }
  } catch(e){msg=explained(e);}
  if(id!==generation||Date.now()>=deadline) return;
  tell('grade',msg);
  el('submit').disabled=pass;
  if(pass){clearInterval(timer);deadline=0;}
};

const measures=[
  [t('Execution · ms','Ausführung · ms','Yürütme · ms'),'elapsed_ms'],[t('Tasks','Tasks','Görev'),'task_count'],
  [t('Task P50 · ms','Task P50 · ms','Görev P50 · ms'),'task_p50_ms'],[t('Task P95 · ms','Task P95 · ms','Görev P95 · ms'),'task_p95_ms'],[t('Task P99 · ms','Task P99 · ms','Görev P99 · ms'),'task_p99_ms'],
  [t('Shuffle read · B','Shuffle gelesen · B','Shuffle okuma · B'),'shuffle_read_bytes'],[t('Shuffle write · B','Shuffle geschrieben · B','Shuffle yazma · B'),'shuffle_write_bytes'],
  [t('Peak task memory · B','Höchster Speicher je Task · B','Bir görevin en yüksek belleği · B'),'peak_task_memory_bytes'],[t('Memory spill · B','Spill, Größe im Speicher · B','Taşan veri, bellekteki boyu · B'),'memory_spill_bytes'],
  [t('Disk spill · B','Spill, Größe auf Disk · B','Taşan veri, diskteki boyu · B'),'disk_spill_bytes']
];
function show(data){
  const {baseline,optimized}=data.runs;
  const pair=[baseline,optimized];
  const where=data.environment+' · Spark '+data.spark+' · ', rows=numbers(data.rows);
  tell('machine',t(where+rows.en+' input rows · '+data.generated_utc+' · JVM warm-up excluded',where+rows.de+' Eingabezeilen · '+data.generated_utc+' · ohne Aufwärmen der JVM',where+rows.tr+' girdi satırı · '+data.generated_utc+' · JVM’in ısınması hariç'));
  el('trial').add(write(new Option('',-1),t('Median per metric','Median je Messwert','Her ölçünün ortancası')));
  baseline.samples.forEach((_,i)=>el('trial').add(new Option(i+1,i)));
  el('trial').onchange=()=>{
    const idx=Number(el('trial').value), table=el('comparison');
    table.replaceChildren();
    const row=table.insertRow();
    for(const label of [t('Metric','Messwert','Ölçü'),...pair.map(r=>r.join_operator)]) row.append(node('th',label));
    for(const [label,key] of measures){
      const vals=pair.map(r=>idx<0
        ? r.samples.map(s=>s[key]).sort((a,b)=>a-b)[Math.floor(r.samples.length/2)]
        : r.samples[idx][key]);
      const tr=table.insertRow();
      write(tr.insertCell(),label);
      for(const v of vals){
        const td=tr.insertCell();
        td.append(node('span',numbers(v)));
        const bar=document.createElement('i');
        bar.style.width=100*v/Math.max(1,...vals)+'%';
        td.append(bar);
      }
    }
    el('plans').textContent=pair.map(r=>r.plan+'\n'+JSON.stringify(idx<0?r.samples.map(s=>s.stages):r.samples[idx].stages,null,2)).join('\n');
  };
  el('trial').onchange();
  const d=data.delta_exercise;
  tell('files',t('Delta '+data.delta+' · OPTIMIZE compacted '+d.files_before+' files to '+d.files_after+'. Filtered rows came from '+d.files_with_partition_filter+' file(s) ('+d.rows_with_partition_filter+' of '+d.rows+' rows). Time travel points at v0: '+d.time_travel_points+' · latest: '+d.latest_points+'.',
    'Delta '+data.delta+' · OPTIMIZE hat '+d.files_before+' Dateien zu '+d.files_after+' zusammengefasst. Die gefilterten Zeilen kamen aus '+d.files_with_partition_filter+(d.files_with_partition_filter===1?' Datei':' Dateien')+' ('+d.rows_with_partition_filter+' von '+d.rows+' Zeilen). Punkte per Time Travel in v0: '+d.time_travel_points+' · in der neuesten Version: '+d.latest_points+'.',
    'Delta '+data.delta+' · OPTIMIZE '+d.files_before+' dosyayı '+d.files_after+' dosyada topladı. Filtrelenen satırlar '+d.files_with_partition_filter+' dosyadan geldi ('+d.rows+' satırın '+d.rows_with_partition_filter+' tanesi). v0’a geri bakınca '+d.time_travel_points+' puan · en son sürümde '+d.latest_points+' puan.'));
  const operations=[t('Small files add scheduling and metadata overhead.','Viele kleine Dateien machen mehr Aufwand beim Planen der Tasks und bei den Metadaten.','Çok sayıda küçük dosya, zamanlamaya ve üst veriye ek yük getirir.'),
    t('Compaction replaces files while preserving the rows. Removed files remain available until cleanup.','Das Zusammenfassen ersetzt Dateien, die Zeilen bleiben gleich. Entfernte Dateien bleiben bis zum Aufräumen verfügbar.','OPTIMIZE küçük dosyaların yerine daha büyüklerini yazar, satırlar aynı kalır. Listeden çıkan dosyalar temizliğe kadar durur.'),
    t('MERGE updates the matching record. Historical reads use the earlier snapshot.','MERGE aktualisiert den passenden Datensatz. Wer in die Vergangenheit schaut, liest den früheren Snapshot.','MERGE eşleşen kaydı günceller. Geçmişe bakanlar önceki anlık görüntüyü okur.')];
  for(const tx of d.transactions){
    const entry=d.history.find(v=>v.version===tx.version);
    const b=node('button','v'+tx.version+' · '+entry.operation);
    b.onclick=()=>{
      for(const tab of el('versions').children) tab.setAttribute('aria-pressed',tab===b);
      tell('op',operations[tx.version]);
      el('transaction').textContent=JSON.stringify({actions:tx.actions,metrics:entry.operation_metrics,partitionFilter:d.partition_filter_plan},null,2);
    };
    el('versions').append(b);
  }
  el('versions').firstChild.click();
}
fetch('./performance.json').then(r=>r.json()).then(show).catch(()=>{tell('machine',t('Recorded evidence unavailable.','Die aufgezeichneten Werte sind nicht verfügbar.','Kaydedilmiş kanıta ulaşılamıyor.'));});
