import {glue,numbers as fmt,reporter,t,write} from './lab-words.js';

const el=id=>document.getElementById(id);
const make=(tag,words)=>{
  const item=document.createElement(tag);
  return words===undefined?item:write(item,words);
};
const text=(id,words)=>write(el(id),words);
const json=(id,value)=>{el(id).textContent=JSON.stringify(value,null,2);};
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));

function choices(id,items,label,choose,first=0) {
  const parent=el(id);
  parent.replaceChildren();
  items.forEach((item,i)=>{
    const button=make('button',label(item,i));
    button.onclick=()=>{
      for(const sibling of parent.children)sibling.setAttribute('aria-pressed',sibling===button);
      choose(item,i);
    };
    parent.append(button);
  });
  parent.children[first]?.click();
}
const trades={
  join:t('Broadcast a small dimension to avoid shuffling the larger table. Check its size against executor memory first.',
    'Verteile eine kleine Dimensionstabelle per Broadcast, dann braucht die größere Tabelle keinen Shuffle. Vergleiche vorher ihre Größe mit dem Speicher der Executors.',
    'Küçük boyut tablosunu herkese dağıt (broadcast), böylece büyük tablonun shuffle’a girmesi gerekmez. Önce küçük tablo executor belleğine sığıyor mu, ona bak.'),
  salting:t('Split a hot key across buckets and combine partial results. Compare the longest task against the extra work.',
    'Teile einen Hot Key auf mehrere Buckets auf und führe die Teilergebnisse zusammen. Vergleiche den längsten Task mit der zusätzlichen Arbeit.',
    'Yoğun anahtarı parçalara böl ve ara sonuçları birleştir. En uzun görevin süresini, eklenen işle karşılaştır.'),
  aqe:t('Adaptive execution uses runtime statistics to change the plan. Inspect the final operators before attributing any timing difference to skew splitting.',
    'Adaptive Query Execution (AQE) ändert den Plan anhand von Statistiken aus der Laufzeit. Sieh dir die Operatoren im endgültigen Plan an, bevor du einen Zeitunterschied mit dem Aufteilen heißer Partitionen erklärst.',
    'Uyarlanan yürütme (AQE), planı koşu sırasında topladığı istatistiklere göre değiştirir. Süre farkını yoğun bölümün bölünmesine bağlamadan önce son plandaki adımlara bak.'),
  cache:t('Materialization consumes time and memory. Compare reuse under the measured conditions before choosing to persist data.',
    'Materialisieren kostet Zeit und Speicher. Miss, was die Wiederverwendung unter diesen Bedingungen bringt, bevor du Daten im Cache behältst.',
    'Ara sonucu saklamak zaman ve bellek ister. Veriyi önbellekte tutmaya karar vermeden önce, önbellekten okumanın kazancını ölçülen koşullarda bu bedelle karşılaştır.'),
  repartition:t('Repartition redistributes rows with an exchange. Coalesce can reduce partitions without a full shuffle but may retain imbalance.',
    'Repartition verteilt die Zeilen mit einem Exchange neu. Coalesce kann die Zahl der Partitionen ohne vollen Shuffle verringern, aber eine ungleiche Verteilung kann bleiben.',
    'Repartition satırları bir shuffle ile yeniden dağıtır. Coalesce bölüm sayısını tam bir shuffle olmadan azaltabilir, ama dengesizlik kalabilir.'),
  pruning:t('Look for partition filters in the scan. Reading fewer files can save work before any aggregation.',
    'Such im Scan nach Partitionsfiltern. Wer weniger Dateien liest, spart Arbeit, noch bevor aggregiert wird.',
    'Taramada bölüm filtresi var mı, ona bak. Daha az dosya okumak, toplama başlamadan önce yapılacak işi azaltabilir.')
};
// The experiment has the same name as in the picture above the lab.
const names={join:t('join','Join','Birleştirme'),salting:t('salting','Salting','Tuzlama'),aqe:t('aqe','AQE','AQE'),cache:t('cache','Cache','Önbellek'),repartition:t('repartition','Repartition','Bölümleme'),pruning:t('pruning','Pruning','Budama')};
// The evidence comes from lakehouse/execution/ and lakehouse/incidents/ and has these words in English only.
const TWINS=[
  t('Sort merge vs broadcast','Sort-Merge gegen Broadcast','Sıralayarak birleştirme ve herkese dağıtma'),
  t('Sort merge','Sort-Merge','Sıralayarak birleştirme'),
  t('Broadcast hash','Broadcast-Hash','Herkese dağıtarak birleştirme'),
  t('Hot key vs salted hot key','Hot Key ohne und mit Salt','Yoğun anahtar ve tuzlanmış hâli'),
  t('Unsalted sort merge','Sort-Merge ohne Salt','Tuzlamadan birleştirme'),
  t('Salted sort merge','Sort-Merge mit Salt','Tuzlayarak birleştirme'),
  t('Static vs adaptive skew join','Ungleiche Daten: fester und adaptiver Join','Dengesiz veride sabit ve uyarlanan plan'),
  t('AQE off','AQE aus','AQE kapalı'),
  t('AQE skew split','AQE teilt heiße Partition','AQE yoğun bölümü bölüyor'),
  t('Recompute vs reuse cache','Neu berechnen oder aus dem Cache lesen','Yeniden hesaplama ve önbellekten okuma'),
  t('Recompute hash','Neu berechnen','Yeniden hesaplama'),
  t('Reuse materialized cache','Aus dem Cache lesen','Önbellekten okuma'),
  t('Repartition vs coalesce','Repartition gegen Coalesce','Repartition ve coalesce'),
  t('Repartition to four','Repartition auf vier','Repartition ile dört bölüm'),
  t('Coalesce to four','Coalesce auf vier','Coalesce ile dört bölüm'),
  t('All partitions vs partition pruning','Alle Partitionen gegen Partition Pruning','Bütün bölümler ve bölüm budama'),
  t('Aggregate all days','Alle Tage aggregieren','Bütün günleri topla'),
  t('Filter one day first','Zuerst einen Tag filtern','Önce tek günü seç'),
  t('SUCCEEDED','Erfolgreich','Başarılı'),
  t('FAILED','Fehlgeschlagen','Başarısız'),
  t('passed','bestanden','deneme geçti'),
  t('failed','nicht bestanden','deneme geçmedi'),
  t('Slow partition','Langsame Partition','Yavaş bölüm'),
  t('Sleep for 1.2 seconds in Spark partition 1.','Halte die Spark-Partition 1 mit einem Sleep von 1,2 Sekunden auf.','Spark’ın 1 numaralı bölümünü 1,2 saniye beklet.'),
  t('Successful Spark tasks returned partition-local timings. Partition 1 became a straggler.','Die erfolgreichen Spark-Tasks meldeten die Zeiten ihrer eigenen Partition. Partition 1 wurde zum Nachzügler.','Başarılı Spark görevleri kendi bölümlerinin sürelerini bildirdi. 1 numaralı bölüm geride kaldı.'),
  t('All four partitions returned their expected row counts.','Alle vier Partitionen lieferten die erwartete Zahl von Zeilen.','Dört bölümün hepsi beklenen satır sayısını verdi.'),
  t('Missing shuffle data','Fehlende Shuffle-Daten','Eksik shuffle verisi'),
  t('Remove one synthetic shuffle data file after a successful action and repeat the action.','Lösche nach einer erfolgreichen Aktion eine Datei mit synthetischen Shuffle-Daten und wiederhole die Aktion.','Başarılı bir işlemden sonra, uydurma veriyle oluşan shuffle dosyalarından birini sil ve işlemi tekrarla.'),
  t('Spark recorded a fetch failure for the missing block.','Spark zeichnete für den fehlenden Block einen Fetch-Fehler auf.','Spark, eksik parça için bir okuma hatası kaydetti.'),
  t('Spark recomputed the shuffle and returned identical per-key sums.','Spark berechnete den Shuffle neu und lieferte je Schlüssel dieselben Summen.','Spark shuffle’ı yeniden hesapladı ve her anahtar için aynı toplamı verdi.'),
  t('JVM heap allocation failure','Zu wenig Heap in der JVM','JVM’in belleği yetmiyor'),
  t('Request a single driver-heap buffer larger than the JVM maximum.','Fordere im Heap des Drivers einen einzelnen Puffer an, der größer ist als das Maximum der JVM.','Spark’ı yöneten süreçte (driver), JVM’in üst sınırından büyük tek parça bellek iste.'),
  t('The driver JVM threw java.lang.OutOfMemoryError.','Die JVM des Drivers warf java.lang.OutOfMemoryError.','Bu sürecin JVM’i java.lang.OutOfMemoryError hatası verdi.'),
  t('A subsequent Spark aggregation in the same driver returned 28.','Eine spätere Spark-Aggregation im selben Driver lieferte 28.','Aynı süreçte ardından çalışan bir Spark toplaması 28 sonucunu verdi.'),
  t('Checkpoint restart across driver JVMs','Neustart vom Checkpoint in einer neuen Driver-JVM','Kontrol noktasından yeni bir JVM ile devam'),
  t('Stop a streaming driver after its first committed batch. Start a fresh driver against the same checkpoint and file sink.','Stoppe einen Streaming-Driver nach seinem ersten committeten Batch. Starte einen neuen Driver mit demselben Checkpoint und demselben Dateiziel (Sink).','Akışı yöneten süreci (driver), commit edilen ilk partiden sonra durdur. Aynı kontrol noktası ve aynı dosya hedefiyle yeni bir süreç başlat.'),
  t('The second driver opened the same query ID with a new run ID.','Der zweite Driver öffnete dieselbe Query-ID mit einer neuen Run-ID.','İkinci süreç aynı sorgu kimliğini yeni bir koşu kimliğiyle açtı.'),
  t('Only the new file was appended. The Parquet sink contained each of four event IDs once.','Nur die neue Datei kam dazu. Im Parquet-Ziel stand jede der vier Event-IDs einmal.','Yalnızca yeni dosya eklendi. Parquet hedefinde dört olay kimliğinin her biri bir kez vardı.'),
  t('Executor replacement','Executor ersetzen','Executor’ın yenisiyle değişmesi'),
  t('Ask the standalone scheduler to kill and replace the disposable executor after a complete action.','Lass den Standalone-Scheduler nach einer abgeschlossenen Aktion den Wegwerf-Executor hart stoppen und ersetzen.','Bir işlem bittikten sonra, Spark’ın kendi zamanlayıcısından geçici executor’ı durdurup yerine yenisini koymasını iste.'),
  t('Spark removed the original executor and registered another executor.','Spark entfernte den ursprünglichen Executor und registrierte einen anderen.','Spark ilk executor’ı listeden çıkardı ve başka bir executor kaydetti.'),
  t('The replacement executor returned the same 80 scored events.','Der Ersatz-Executor lieferte dieselben 80 Events mit denselben Punkten.','Yerine gelen executor, puanlanan aynı 80 olayı verdi.'),
];
const reported=reporter(TWINS);
const metrics=[
  [t('Action (ms)','Aktion (ms)','İşlem (ms)'),'elapsed_ms'],[t('Task GC sum (ms)','GC-Summe der Tasks (ms)','Görevlerin GC toplamı (ms)'),'gc_ms'],[t('Tasks','Tasks','Görev'),'task_count'],['P50 (ms)','task_p50_ms'],['P95 (ms)','task_p95_ms'],
  ['P99 (ms)','task_p99_ms'],[t('Shuffle read (B)','Shuffle gelesen (B)','Shuffle okuma (B)'),'shuffle_read_bytes'],[t('Shuffle write (B)','Shuffle geschrieben (B)','Shuffle yazma (B)'),'shuffle_write_bytes'],
  [t('Peak task memory (B)','Höchster Speicher je Task (B)','Bir görevin en yüksek belleği (B)'),'peak_task_memory_bytes'],[t('Memory spill (B)','Spill, Größe im Speicher (B)','Taşan veri, bellekteki boyu (B)'),'memory_spill_bytes'],
  [t('Disk spill (B)','Spill, Größe auf Disk (B)','Taşan veri, diskteki boyu (B)'),'disk_spill_bytes']
];
function trace(stage){
  const tasks=stage.tasks;
  const max=Math.max(...tasks.map(t=>t.duration_ms));
  text('stage',t('Stage '+stage.id+' · parents '+(stage.parent_ids.join(', ')||'none')+' · '+tasks.length+' tasks · longest in amber',
    'Stage '+stage.id+' · Vorgänger '+(stage.parent_ids.join(', ')||'keine')+' · '+tasks.length+(tasks.length===1?' Task':' Tasks')+' · der längste in Orange',
    'Aşama '+stage.id+' · üst aşamalar '+(stage.parent_ids.join(', ')||'yok')+' · '+tasks.length+' görev · en uzunu turuncu'));
  choices('tasks',tasks,()=>undefined,task=>{
    const [peak,read,wrote,memory,disk]=['peak_task_memory_bytes','shuffle_read_bytes','shuffle_write_bytes','memory_spill_bytes','disk_spill_bytes'].map(key=>fmt(task[key]));
    text('details',t('Task '+task.id+' · executor '+task.executor+' · partition '+task.partition+' · GC '+task.gc_ms+' ms · peak '+peak.en+' B · shuffle read / write '+read.en+' / '+wrote.en+' B · memory / disk spill '+memory.en+' / '+disk.en+' B',
      'Task '+task.id+' · Executor '+task.executor+' · Partition '+task.partition+' · GC '+task.gc_ms+' ms · höchster Speicher '+peak.de+' B · Shuffle gelesen / geschrieben '+read.de+' / '+wrote.de+' B · Spill, Größe im Speicher / auf Disk '+memory.de+' / '+disk.de+' B',
      'Görev '+task.id+' · executor ('+task.executor+') · bölüm '+task.partition+' · GC '+task.gc_ms+' ms · en yüksek bellek '+peak.tr+' B · shuffle okuma / yazma '+read.tr+' / '+wrote.tr+' B · taşan veri, bellekteki / diskteki boyu '+memory.tr+' / '+disk.tr+' B'));
  },tasks.findIndex(t=>t.duration_ms===max));
  tasks.forEach((task,i)=>{
    const b=el('tasks').children[i], line=make('i');
    line.style.width=100*task.duration_ms/Math.max(max,1)+'%';
    if(task.duration_ms===max)b.className='slow';
    b.append(make('span',t('Task '+task.id,'Task '+task.id,'Görev '+task.id)),line,make('span',task.duration_ms+' ms'));
  });
}
let snapshot;
function compare(exp){
  text('title',reported(exp.title));
  const median=r=>r.samples.map(s=>s.elapsed_ms).sort((a,b)=>a-b)[1], [before,after]=[exp.baseline,exp.optimized].map(median);
  text('trade',glue(trades[exp.id],t(' Median of three runs after warm-up: '+before+' ms → '+after+' ms.',
    ' Median aus drei Läufen nach dem Aufwärmen: '+fmt(before).de+' ms → '+fmt(after).de+' ms.',
    ' Isınmadan sonraki üç koşunun ortancası: '+fmt(before).tr+' ms → '+fmt(after).tr+' ms.')));
  text('parity',exp.parity===true?t('Results matched','Ergebnisse gleich','Sonuçlar aynı'):t('Check parity evidence','Nachweis der Parität prüfen','Eşitliğin kanıtına bak'));
  const pair=[exp.baseline,exp.optimized];
  el('run').replaceChildren(...pair[0].samples.map((_,i)=>write(new Option('',i),t('Run '+(i+1),'Lauf '+(i+1),'Koşu '+(i+1)))));
  function draw(){
    const idx=Number(el('run').value), table=el('comparison');
    table.replaceChildren();
    const head=table.insertRow();
    for(const label of [t('Metric','Messwert','Ölçü'),...pair.map(r=>reported(r.label))]) head.append(make('th',label));
    const fields=exp.id==='pruning'?[...metrics,[t('Scan files','Gelesene Dateien','Taranan dosya'),'scan_files']]:metrics;
    for(const [label,key] of fields){
      const row=table.insertRow();
      write(row.insertCell(),label);
      for(const r of pair)write(row.insertCell(),fmt(r.samples[idx][key]));
    }
    const run=exp[el('side').value], sample=run.samples[idx], ids=sample.job_ids.join(', ');
    text('jobs',glue(reported(run.label),t(' · Job IDs '+ids+' · select a stage and a task',' · Job-IDs '+ids+' · wähle eine Stage und einen Task',' · İş kimlikleri '+ids+' · bir aşama ve bir görev seç')));
    const showStages=stages=>choices('stages',stages,s=>t('Stage '+s.id,'Stage '+s.id,'Aşama '+s.id),trace);
    choices('joblist',[null,...sample.job_ids],id=>id===null?t('All jobs','Alle Jobs','Bütün işler'):t('Job '+id,'Job '+id,'İş '+id),id=>{
      const job=snapshot.jobs.find(j=>j.jobId===id);
      const stages=job?sample.stages.filter(s=>job.stageIds.includes(s.id)):sample.stages;
      text('jobinfo',job?glue(reported(job.status),t(' · '+job.numTasks+' tasks · '+stages.length+' measured stages',' · '+job.numTasks+(job.numTasks===1?' Task':' Tasks')+' · '+stages.length+(stages.length===1?' gemessene Stage':' gemessene Stages'),' · '+job.numTasks+' görev · '+stages.length+' ölçülen aşama')):
        t('Select a job to restrict the stage list.','Wähle einen Job, um die Liste der Stages einzugrenzen.','Aşama listesini daraltmak için bir iş seç.'));
      if(!stages.length){
        for(const key of ['stages','tasks'])el(key).replaceChildren();
        for(const key of ['details','stage'])text(key,'');
      } else showStages(stages);
    });
    el('plan').textContent=run.plan;
  }
  el('run').onchange=el('side').onchange=draw;
  draw();
}
fetch('./execution.json').then(r=>r.json()).then(data=>{
  const rows=fmt(data.workload.rows);
  text('machine',t('Recorded Spark '+data.spark+' · '+data.environment+' · '+rows.en+' synthetic rows · '+data.generated_utc,
    'Aufgezeichnet mit Spark '+data.spark+' · '+data.environment+' · '+rows.de+' synthetische Zeilen · '+data.generated_utc,
    'Spark '+data.spark+' ile kaydedildi · '+data.environment+' · '+rows.tr+' uydurma satır · '+data.generated_utc));
  snapshot=data.ui;
  const executor=snapshot.executors[0], memory=fmt(executor.memoryUsed);
  text('executor',t('Executor '+executor.id+' · '+executor.totalCores+' cores · '+executor.completedTasks+' tasks across the application · '+executor.totalGCTime+' ms GC · '+memory.en+' B storage memory at capture',
    'Executor '+executor.id+' · '+executor.totalCores+(executor.totalCores===1?' Kern':' Kerne')+' · '+executor.completedTasks+' Tasks in der ganzen Anwendung · '+executor.totalGCTime+' ms GC · '+memory.de+' B Storage-Speicher bei der Aufzeichnung',
    'Executor ('+executor.id+') · '+executor.totalCores+' çekirdek · uygulama boyunca '+executor.completedTasks+' görev · '+executor.totalGCTime+' ms GC · kayıt anında '+memory.tr+' B saklama belleği'));
  json('ui',data.ui);
  choices('experiments',data.experiments,e=>names[e.id]??e.id,compare);
}).catch(()=>text('machine',t('Execution evidence unavailable.','Die aufgezeichneten Läufe sind nicht verfügbar.','Kaydedilmiş koşulara ulaşılamıyor.')));
fetch('./incidents.json').then(r=>r.json()).then(data=>{
  text('origin',t('Isolated Spark '+data.spark+' · controlled faults · '+data.generated_utc,'Isoliertes Spark '+data.spark+' · absichtlich ausgelöste Fehler · '+data.generated_utc,'Ayrı ortamdaki Spark '+data.spark+' · bilerek oluşturulan arızalar · '+data.generated_utc));
  const parts={trigger:t('TRIGGER','AUSLÖSER','TETİKLEME'),observed:t('OBSERVED','BEOBACHTET','GÖZLEM'),recovery:t('RECOVERY','BEHEBUNG','KURTARMA')};
  choices('cases',data.cases,c=>reported(c.title),c=>{
    const day=(c.captured_utc||data.generated_utc).slice(0,10);
    text('case',glue(reported(c.title),' · ',reported(c.status),' · '+day));
    el('steps').replaceChildren();
    for(const [k,label] of Object.entries(parts)){
      const li=make('li');
      li.append(make('strong',label),make('span',reported(c[k])));
      el('steps').append(li);
    }
    json('facts',c.metrics);
  });
}).catch(()=>text('origin',t('Incident evidence unavailable.','Die aufgezeichneten Störungen sind nicht verfügbar.','Arıza kayıtlarına ulaşılamıyor.')));
