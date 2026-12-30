import {t,write} from './lab-words.js';

const el=id=>document.getElementById(id);
const make=(tag,words)=>{
  const item=document.createElement(tag);
  return words===undefined?item:write(item,words);
};
/** A number in both languages: 1,277.5 in English is 1.277,5 in Turkish. */
const fmt=n=>t(n.toLocaleString('en-US'),n.toLocaleString('tr-TR'));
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
    'Küçük boyut tablosunu herkese dağıt (broadcast), böylece büyük tablonun shuffle’a girmesi gerekmez. Önce küçük tablo executor belleğine sığıyor mu, ona bak.'),
  salting:t('Split a hot key across buckets and combine partial results. Compare the longest task against the extra work.',
    'Yoğun anahtarı parçalara böl ve ara sonuçları birleştir. En uzun görevin süresini, eklenen işle karşılaştır.'),
  aqe:t('Adaptive execution uses runtime statistics to change the plan. Inspect the final operators before attributing any timing difference to skew splitting.',
    'Uyarlanan yürütme (AQE), planı koşu sırasında topladığı istatistiklere göre değiştirir. Süre farkını yoğun bölümün bölünmesine bağlamadan önce son plandaki adımlara bak.'),
  cache:t('Materialization consumes time and memory. Compare reuse under the measured conditions before choosing to persist data.',
    'Ara sonucu saklamak zaman ve bellek ister. Veriyi önbellekte tutmaya karar vermeden önce, önbellekten okumanın kazancını ölçülen koşullarda bu bedelle karşılaştır.'),
  repartition:t('Repartition redistributes rows with an exchange. Coalesce can reduce partitions without a full shuffle but may retain imbalance.',
    'Repartition satırları bir shuffle ile yeniden dağıtır. Coalesce bölüm sayısını tam bir shuffle olmadan azaltabilir, ama dengesizlik kalabilir.'),
  pruning:t('Look for partition filters in the scan. Reading fewer files can save work before any aggregation.',
    'Taramada bölüm filtresi var mı, ona bak. Daha az dosya okumak, toplama başlamadan önce yapılacak işi azaltabilir.')
};
// The experiment has the same name as in the picture above the lab.
const names={join:'Birleştirme',salting:'Tuzlama',aqe:'AQE',cache:'Önbellek',repartition:'Bölümleme',pruning:'Budama'};
// The evidence comes from lakehouse/execution/ and lakehouse/incidents/ and has these words in English only.
const TURKISH={
  'Sort merge vs broadcast':'Sıralayarak birleştirme ve herkese dağıtma','Sort merge':'Sıralayarak birleştirme','Broadcast hash':'Herkese dağıtarak birleştirme',
  'Hot key vs salted hot key':'Yoğun anahtar ve tuzlanmış hâli','Unsalted sort merge':'Tuzlamadan birleştirme','Salted sort merge':'Tuzlayarak birleştirme',
  'Static vs adaptive skew join':'Dengesiz veride sabit ve uyarlanan plan','AQE off':'AQE kapalı','AQE skew split':'AQE yoğun bölümü bölüyor',
  'Recompute vs reuse cache':'Yeniden hesaplama ve önbellekten okuma','Recompute hash':'Yeniden hesaplama','Reuse materialized cache':'Önbellekten okuma',
  'Repartition vs coalesce':'Repartition ve coalesce','Repartition to four':'Repartition ile dört bölüm','Coalesce to four':'Coalesce ile dört bölüm',
  'All partitions vs partition pruning':'Bütün bölümler ve bölüm budama','Aggregate all days':'Bütün günleri topla','Filter one day first':'Önce tek günü seç',
  SUCCEEDED:'Başarılı',FAILED:'Başarısız',passed:'deneme geçti',failed:'deneme geçmedi',
  'Slow partition':'Yavaş bölüm','Sleep for 1.2 seconds in Spark partition 1.':'Spark’ın 1 numaralı bölümünü 1,2 saniye beklet.',
  'Successful Spark tasks returned partition-local timings. Partition 1 became a straggler.':'Başarılı Spark görevleri kendi bölümlerinin sürelerini bildirdi. 1 numaralı bölüm geride kaldı.',
  'All four partitions returned their expected row counts.':'Dört bölümün hepsi beklenen satır sayısını verdi.',
  'Missing shuffle data':'Eksik shuffle verisi','Remove one synthetic shuffle data file after a successful action and repeat the action.':'Başarılı bir işlemden sonra, uydurma veriyle oluşan shuffle dosyalarından birini sil ve işlemi tekrarla.',
  'Spark recorded a fetch failure for the missing block.':'Spark, eksik parça için bir okuma hatası kaydetti.',
  'Spark recomputed the shuffle and returned identical per-key sums.':'Spark shuffle’ı yeniden hesapladı ve her anahtar için aynı toplamı verdi.',
  'JVM heap allocation failure':'JVM’in belleği yetmiyor','Request a single driver-heap buffer larger than the JVM maximum.':'Spark’ı yöneten süreçte (driver), JVM’in üst sınırından büyük tek parça bellek iste.',
  'The driver JVM threw java.lang.OutOfMemoryError.':'Bu sürecin JVM’i java.lang.OutOfMemoryError hatası verdi.',
  'A subsequent Spark aggregation in the same driver returned 28.':'Aynı süreçte ardından çalışan bir Spark toplaması 28 sonucunu verdi.',
  'Checkpoint restart across driver JVMs':'Kontrol noktasından yeni bir JVM ile devam',
  'Stop a streaming driver after its first committed batch. Start a fresh driver against the same checkpoint and file sink.':'Akışı yöneten süreci (driver), commit edilen ilk partiden sonra durdur. Aynı kontrol noktası ve aynı dosya hedefiyle yeni bir süreç başlat.',
  'The second driver opened the same query ID with a new run ID.':'İkinci süreç aynı sorgu kimliğini yeni bir koşu kimliğiyle açtı.',
  'Only the new file was appended. The Parquet sink contained each of four event IDs once.':'Yalnızca yeni dosya eklendi. Parquet hedefinde dört olay kimliğinin her biri bir kez vardı.',
  'Executor replacement':'Executor’ın yenisiyle değişmesi',
  'Ask the standalone scheduler to kill and replace the disposable executor after a complete action.':'Bir işlem bittikten sonra, Spark’ın kendi zamanlayıcısından geçici executor’ı durdurup yerine yenisini koymasını iste.',
  'Spark removed the original executor and registered another executor.':'Spark ilk executor’ı listeden çıkardı ve başka bir executor kaydetti.',
  'The replacement executor returned the same 80 scored events.':'Yerine gelen executor, puanlanan aynı 80 olayı verdi.',
};
const reported=words=>t(words,TURKISH[words]??words);
const metrics=[
  [t('Action (ms)','İşlem (ms)'),'elapsed_ms'],[t('Task GC sum (ms)','Görevlerin GC toplamı (ms)'),'gc_ms'],[t('Tasks','Görev'),'task_count'],['P50 (ms)','task_p50_ms'],['P95 (ms)','task_p95_ms'],
  ['P99 (ms)','task_p99_ms'],[t('Shuffle read (B)','Shuffle okuma (B)'),'shuffle_read_bytes'],[t('Shuffle write (B)','Shuffle yazma (B)'),'shuffle_write_bytes'],
  [t('Peak task memory (B)','Bir görevin en yüksek belleği (B)'),'peak_task_memory_bytes'],[t('Memory spill (B)','Taşan veri, bellekteki boyu (B)'),'memory_spill_bytes'],
  [t('Disk spill (B)','Taşan veri, diskteki boyu (B)'),'disk_spill_bytes']
];
function trace(stage){
  const tasks=stage.tasks;
  const max=Math.max(...tasks.map(t=>t.duration_ms));
  text('stage',t('Stage '+stage.id+' · parents '+(stage.parent_ids.join(', ')||'none')+' · '+tasks.length+' tasks · longest in amber',
    'Aşama '+stage.id+' · üst aşamalar '+(stage.parent_ids.join(', ')||'yok')+' · '+tasks.length+' görev · en uzunu turuncu'));
  choices('tasks',tasks,()=>undefined,task=>{
    const [peak,read,wrote,memory,disk]=['peak_task_memory_bytes','shuffle_read_bytes','shuffle_write_bytes','memory_spill_bytes','disk_spill_bytes'].map(key=>fmt(task[key]));
    text('details',t('Task '+task.id+' · executor '+task.executor+' · partition '+task.partition+' · GC '+task.gc_ms+' ms · peak '+peak.en+' B · shuffle read / write '+read.en+' / '+wrote.en+' B · memory / disk spill '+memory.en+' / '+disk.en+' B',
      'Görev '+task.id+' · executor ('+task.executor+') · bölüm '+task.partition+' · GC '+task.gc_ms+' ms · en yüksek bellek '+peak.tr+' B · shuffle okuma / yazma '+read.tr+' / '+wrote.tr+' B · taşan veri, bellekteki / diskteki boyu '+memory.tr+' / '+disk.tr+' B'));
  },tasks.findIndex(t=>t.duration_ms===max));
  tasks.forEach((task,i)=>{
    const b=el('tasks').children[i], line=make('i');
    line.style.width=100*task.duration_ms/Math.max(max,1)+'%';
    if(task.duration_ms===max)b.className='slow';
    b.append(make('span',t('Task '+task.id,'Görev '+task.id)),line,make('span',task.duration_ms+' ms'));
  });
}
let snapshot;
function compare(exp){
  text('title',reported(exp.title));
  const median=r=>r.samples.map(s=>s.elapsed_ms).sort((a,b)=>a-b)[1], [before,after]=[exp.baseline,exp.optimized].map(median);
  text('trade',t(trades[exp.id].en+' Median of three runs after warm-up: '+before+' ms → '+after+' ms.',
    trades[exp.id].tr+' Isınmadan sonraki üç koşunun ortancası: '+fmt(before).tr+' ms → '+fmt(after).tr+' ms.'));
  text('parity',exp.parity===true?t('Results matched','Sonuçlar aynı'):t('Check parity evidence','Eşitliğin kanıtına bak'));
  const pair=[exp.baseline,exp.optimized];
  el('run').replaceChildren(...pair[0].samples.map((_,i)=>write(new Option('',i),t('Run '+(i+1),'Koşu '+(i+1)))));
  function draw(){
    const idx=Number(el('run').value), table=el('comparison');
    table.replaceChildren();
    const head=table.insertRow();
    for(const label of [t('Metric','Ölçü'),...pair.map(r=>reported(r.label))]) head.append(make('th',label));
    const fields=exp.id==='pruning'?[...metrics,[t('Scan files','Taranan dosya'),'scan_files']]:metrics;
    for(const [label,key] of fields){
      const row=table.insertRow();
      write(row.insertCell(),label);
      for(const r of pair)write(row.insertCell(),fmt(r.samples[idx][key]));
    }
    const run=exp[el('side').value], sample=run.samples[idx], ids=sample.job_ids.join(', ');
    text('jobs',t(run.label+' · Job IDs '+ids+' · select a stage and a task',reported(run.label).tr+' · İş kimlikleri '+ids+' · bir aşama ve bir görev seç'));
    const showStages=stages=>choices('stages',stages,s=>t('Stage '+s.id,'Aşama '+s.id),trace);
    choices('joblist',[null,...sample.job_ids],id=>id===null?t('All jobs','Bütün işler'):t('Job '+id,'İş '+id),id=>{
      const job=snapshot.jobs.find(j=>j.jobId===id);
      const stages=job?sample.stages.filter(s=>job.stageIds.includes(s.id)):sample.stages;
      text('jobinfo',job?t(job.status+' · '+job.numTasks+' tasks · '+stages.length+' measured stages',reported(job.status).tr+' · '+job.numTasks+' görev · '+stages.length+' ölçülen aşama'):
        t('Select a job to restrict the stage list.','Aşama listesini daraltmak için bir iş seç.'));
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
    'Spark '+data.spark+' ile kaydedildi · '+data.environment+' · '+rows.tr+' uydurma satır · '+data.generated_utc));
  snapshot=data.ui;
  const executor=snapshot.executors[0], memory=fmt(executor.memoryUsed);
  text('executor',t('Executor '+executor.id+' · '+executor.totalCores+' cores · '+executor.completedTasks+' tasks across the application · '+executor.totalGCTime+' ms GC · '+memory.en+' B storage memory at capture',
    'Executor ('+executor.id+') · '+executor.totalCores+' çekirdek · uygulama boyunca '+executor.completedTasks+' görev · '+executor.totalGCTime+' ms GC · kayıt anında '+memory.tr+' B saklama belleği'));
  json('ui',data.ui);
  choices('experiments',data.experiments,e=>t(e.id,names[e.id]??e.id),compare);
}).catch(()=>text('machine',t('Execution evidence unavailable.','Kaydedilmiş koşulara ulaşılamıyor.')));
fetch('./incidents.json').then(r=>r.json()).then(data=>{
  text('origin',t('Isolated Spark '+data.spark+' · controlled faults · '+data.generated_utc,'Ayrı ortamdaki Spark '+data.spark+' · bilerek oluşturulan arızalar · '+data.generated_utc));
  const parts={trigger:t('TRIGGER','TETİKLEME'),observed:t('OBSERVED','GÖZLEM'),recovery:t('RECOVERY','KURTARMA')};
  choices('cases',data.cases,c=>reported(c.title),c=>{
    const day=(c.captured_utc||data.generated_utc).slice(0,10);
    text('case',t(c.title+' · '+c.status+' · '+day,reported(c.title).tr+' · '+reported(c.status).tr+' · '+day));
    el('steps').replaceChildren();
    for(const [k,label] of Object.entries(parts)){
      const li=make('li');
      li.append(make('strong',label),make('span',reported(c[k])));
      el('steps').append(li);
    }
    json('facts',c.metrics);
  });
}).catch(()=>text('origin',t('Incident evidence unavailable.','Arıza kayıtlarına ulaşılamıyor.')));
