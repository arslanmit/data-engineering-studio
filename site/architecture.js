import {fields, presets, calculate} from './sizing.js';
import {lessons, challenges} from './design-lessons.js';
import {count as fmt, said, t, write} from './lab-words.js';
import {language} from './studio-state.js';

const el = id => document.getElementById(id);
const local = location.pathname.endsWith('/architecture');
const pages = local ? 'https://arslanmit.github.io/data-engineering-studio/' : './';
const usd = n => language() === 'tr' ? fmt(n) + ' $' : '$' + fmt(n);
const node = (tag, words) => {
  const item = document.createElement(tag);
  return words === undefined ? item : write(item, words);
};
function link(label, href) {
  const a = node('a', label);
  if (local && /^\.\/(resilience|operations|streaming|reliability)\.html$/.test(href)) href = href.slice(0,-5);
  a.href = local && href.startsWith('./learn.html') ? pages + href.slice(2) : href;
  return a;
}
function rows(id, entries) {
  el(id).replaceChildren(...entries.map(([name, value]) => {
    const line = node('div');
    line.append(node('dt', name), node('dd', value));
    return line;
  }));
}

for (const [key, preset] of Object.entries(presets)) el('preset').add(write(new Option('', key), preset.name));
const groups = {
  hotDays:t('Retention & compression', 'Saklama ve sıkıştırma'), kafkaRetentionHours:t('Kafka & replication', 'Kafka ve replikasyon'),
  sparkEventsPerCore:t('Spark sizing', 'Spark boyutlandırması'), computeHoursPerMonth:t('Monthly rates & hours', 'Aylık ücretler ve saatler'),
  targetRtoMinutes:t('Recovery assumptions', 'Kurtarma varsayımları'),
};
let container = el('inputs');
for (const [name, spec] of Object.entries(fields)) {
  if (groups[name]) {
    container = node('details');
    container.append(node('summary', groups[name]));
    el('inputs').append(container);
  }
  const label = node('label');
  const input = node('input');
  Object.assign(input, {id:name, type:'number', min:spec.min, max:spec.max, step:spec.step, required:true});
  label.append(node('span', () => said(spec.label) + ' (' + said(spec.unit) + ')'), input);
  container.append(label);
}
const goals = {
  global:t('Can the team trust daily retention across regions?', 'Ekip her bölgedeki günlük elde tutma oranına güvenebilir mi?'),
  launch:t('Can we publish a reliable launch funnel at low cost?', 'Güvenilir bir çıkış hunisini düşük maliyetle yayımlayabilir miyiz?'),
  liveops:t('Can we detect a store outage during a sale?', 'İndirim sırasında mağazanın çöktüğünü fark edebilir miyiz?'),
};
const OFF = t('Off', 'Kapalı');
let selected = 'Kafka';
function flow(pattern, cloud, sink, m) {
  const lake = cloud === 'AWS' ? 'Amazon S3' : 'Cloud Storage';
  const spark = el('compute').value === 'Databricks' ? 'Databricks' : cloud === 'AWS' ? 'Amazon EMR' : 'Dataproc';
  const notes = {
    Game:t('Generate an event ID on the client. Attach event time, anonymous player ID and contract version. Retry with the original ID.',
      'Olay kimliğini istemcide üret. Olay zamanını, anonim oyuncu kimliğini ve sözleşme sürümünü ekle. Yeniden denerken aynı kimliği kullan.'),
    Kafka:() => t(fmt(m.kafkaPartitions) + ' partitions at the assumed peak. Hash by player for per-player order. Watch for hot keys and consumer lag.',
      'Varsaydığın tepe için ' + fmt(m.kafkaPartitions) + ' bölüm. Oyuncu başına sıra bozulmasın diye bölümü oyuncu kimliğinden seç. Yoğun anahtarlara ve tüketici gecikmesine dikkat et.'),
    Airflow:t('Schedule closed UTC hours, validate manifests and backfill only incomplete intervals. Hourly delivery can delay a decision by a full cycle.',
      'Kapanmış UTC saatlerini zamanla, manifest’leri doğrula ve yalnızca eksik aralıkları yeniden doldur. Saatlik teslimat bir kararı tam bir tur geciktirebilir.'),
    [lake]:t('Keep immutable Bronze objects by event date and hour. Rebuild from retained source records when a contract changes.',
      'Bronze nesnelerini olayın gününe ve saatine göre sakla ve hiç değiştirme. Sözleşme değişirse saklanan kaynak kayıtlardan yeniden kur.'),
    [spark]:t('Run Spark with ' + m.sparkExecutors + ' executors per modeled path. Keep checkpoints separate from business data. Test state size and skew.',
      'Spark’ı modeldeki her yol için ' + m.sparkExecutors + ' executor ile çalıştır. Kontrol noktalarını iş verisinden ayrı tut. Durum (state) boyutunu ve dengesiz dağılımı test et.'),
    Snowflake:t('Load staged files into a staging table, deduplicate event IDs and merge into a fact table. Track warehouse credits separately.',
      'Dosyaları önce bir hazırlık tablosuna yükle, olay kimliklerini tekilleştir ve olgu tablosuyla birleştir. Ambar kredilerini ayrıca izle.'),
    DuckDB:t('Read verified Parquet locally for reconciliation. Test memory and concurrency before using a single host for large dashboards.',
      'Mutabakat için doğrulanmış Parquet’i kendi makinende oku. Büyük panoları tek makineden sunmadan önce belleği ve eşzamanlılığı test et.'),
    KPI:t('Compare distinct daily players, first-session completion and settled revenue. Stop publication when a required input is missing.',
      'Tekil günlük oyuncuları, ilk oturumu bitirenleri ve kesinleşen geliri karşılaştır. Gerekli bir girdi eksikse yayını durdur.'),
  };
  const label = name => name === 'Game' ? t('Game', 'Oyun') : name;
  const live = ['Game','Kafka',spark,sink,'KPI'];
  const hourly = [pattern === 'lambda' ? 'Kafka' : 'Game',lake,spark,sink,'KPI'];
  const paths = pattern === 'lambda' ? [live,hourly] : [pattern === 'batch' ? hourly : live];
  const scheduled = paths.includes(hourly);
  if (!paths.flat().includes(selected) && !(scheduled && selected === 'Airflow')) selected = paths[0][1];
  const board = el('flow');
  board.replaceChildren(node('h3',t('Gaming analytics · logical data flow', 'Oyun analitiği · mantıksal veri akışı')),
    node('p',t('Modeled design · Solid arrows show data movement. Select a component to inspect its role.',
      'Modellenen tasarım · Dolu oklar verinin yolunu gösterir. Görevini görmek için bir bileşen seç.')));
  function highlight(name) {
    selected = name;
    board.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.value === name));
    write(el('explain'), () => said(label(name)) + ' · ' + said(notes[name]));
  }
  function component(name) {
    const button = node('button',label(name));
    button.value = name;
    button.onclick = () => highlight(name);
    return button;
  }
  for (const path of paths) {
    const line = node('div');
    line.className = 'line';
    const lane = path === live ? t('Streaming · continuous', 'Akış · sürekli') : t('Batch · closed UTC hours', 'Toplu işleme · kapanmış UTC saatleri');
    const payloads = [t('Events', 'Olaylar'),path === live ? t('Records', 'Kayıtlar') : 'Parquet',t('Results', 'Sonuçlar'),t('Metrics', 'Metrikler')];
    line.setAttribute('role','group');
    write(line, lane, 'aria-label');
    path.forEach((name,index) => {
      if (index) line.append(node('i',payloads[index-1]));
      line.append(component(name));
    });
    board.append(node('small',lane),line);
  }
  if (scheduled) {
    const control = node('div');
    control.className = 'schedule';
    control.append(component('Airflow'),node('span',t('Orchestration only · schedules hourly Spark jobs on '+spark+' and checks input coverage.',
      'Yalnızca orkestrasyon · '+spark+' üzerindeki saatlik Spark işlerini zamanlar ve girdinin eksiksiz olup olmadığına bakar.')));
    board.append(control);
  }
  if (pattern === 'lambda') board.append(node('p',t('Both paths use the same event IDs. Reconcile by ID before publishing combined KPIs.',
    'İki yol da aynı olay kimliklerini kullanır. Birleşik KPI’ları yayımlamadan önce kimliğe göre mutabakat yap.')));
  if (pattern === 'kappa') board.append(node('p',t('Replay · Archive Kafka events in '+lake+' and reprocess them through the same Spark logic.',
    'Yeniden işleme · Kafka olaylarını '+lake+' içinde arşivle ve aynı Spark mantığından bir daha geçir.')));
  highlight(selected);
}
let saved, current;
el('pin').onclick = () => { saved = current; render(); };
el('clear').onclick = () => { saved = undefined; render(); };
function render() {
  const input = Object.fromEntries(Object.keys(fields).map(k => [k, el(k).valueAsNumber]));
  const pattern = el('pattern').value;
  const batch = pattern === 'batch';
  const paths = pattern === 'lambda' ? 2 : 1;
  let m;
  try { m = calculate(input); }
  catch (e) {
    el('pin').disabled = true;
    el('output').hidden = true;
    write(el('error'), e.words);
    return;
  }
  el('pin').disabled = false;
  el('output').hidden = false;
  write(el('error'), '');
  const platform = el('cloud').value + (el('compute').value === 'Databricks' ? ' · Databricks' : '') + ' · ' + el('sink').value;
  const PARTITIONS = t('Kafka partitions', 'Kafka bölümü'), EXECUTORS = t('Spark executors', 'Spark executor');
  const partitions = batch ? OFF : () => fmt(m.kafkaPartitions), executors = () => fmt(m.sparkExecutors * paths);
  write(el('context'), () => fmt(input.dau) + ' DAU · ' + platform);
  write(el('goal'), goals[el('preset').value]);
  el('kpis').replaceChildren(...[
    [t('Events / day', 'Günlük olay'),() => fmt(m.dailyEvents)],[t('Peak events/s', 'Tepe, olay/sn'),() => fmt(m.peakEventsPerSecond)],
    [PARTITIONS,partitions],[EXECUTORS,executors],
  ].map(([title,value]) => {
    const block = node('div');
    block.append(node('span',title),node('strong',value));
    return block;
  }));
  flow(pattern, el('cloud').value, el('sink').value, m);
  rows('capacity', [
    [t('Provisioned events/s', 'Ayrılan kapasite, olay/sn'),() => fmt(m.provisionedEventsPerSecond)],
    [t('Ingress / consumer partitions', 'Giriş / tüketici bölümü'),batch ? OFF : m.kafkaIngressPartitions + ' / ' + m.kafkaConsumerPartitions],
    [t('Required / allocated cores', 'Gereken / ayrılan çekirdek'),m.sparkRequiredCores * paths + ' / ' + m.sparkCores * paths],
    [t('Executor memory', 'Executor belleği'),() => fmt(m.sparkMemoryGiB * paths) + ' GiB'],
    [t('Raw input / day', 'Günlük ham girdi'),() => fmt(m.dailyRawGB) + ' GB'],
    [t('Hot / archive GB', 'Sıcak / arşiv GB'),() => fmt(m.hotStorageGB) + ' / ' + fmt(m.archiveStorageGB)],
    [t('Replicated broker disk', 'Broker diski, kopyalarla'),() => fmt(batch ? 0 : m.kafkaStorageGB) + ' GB'],
  ]);
  const within = t('Within assumption', 'Hedefin içinde');
  // In English these are the numbers as somebody has typed them.
  const typed = n => language() === 'tr' ? n.toLocaleString('tr-TR', {maximumFractionDigits:20}) : n;
  rows('recovery', [
    [t('RTO target / restore', 'RTO hedefi / geri yükleme'),() => typed(input.targetRtoMinutes) + ' / ' + typed(input.restoreMinutes) + said(t(' min', ' dk'))],
    [t('Restore gap', 'Geri yükleme farkı'),m.rtoMet ? within : () => '+' + fmt(m.rtoGapMinutes) + said(t(' min', ' dk'))],
    [t('RPO target / replication lag', 'RPO hedefi / replikasyon gecikmesi'),() => typed(input.targetRpoMinutes) + ' / ' + typed(input.replicationLagMinutes) + said(t(' min', ' dk'))],
    [t('Data loss exposure', 'Olası veri kaybı'),m.rpoMet ? within : () => t('+' + fmt(m.rpoGapMinutes) + ' min over target', 'hedefin ' + fmt(m.rpoGapMinutes) + ' dk üstünde')],
  ]);
  const advice = {
    batch:t('Hourly batches simplify replay. A live outage may go undetected until the next run.',
      'Saatlik işleme yeniden çalıştırmayı kolaylaştırır. Canlı bir kesinti bir sonraki çalıştırmaya kadar fark edilmeyebilir.'),
    lambda:t('Two paths reduce serving delay but need a shared event key and a reconciliation rule.',
      'İki yol, sonucun gecikmesini azaltır ama ortak bir olay anahtarı ve bir mutabakat kuralı ister.'),
    kappa:t('One processing path simplifies changes. Keep enough source history to rebuild state.',
      'Tek işleme yolu değişiklikleri kolaylaştırır. Durumu yeniden kurmaya yetecek kadar kaynak geçmişi sakla.'),
  };
  write(el('decision'), () => said(advice[pattern]) + (m.rtoMet ? '' : said(t(' Test a pre-warmed standby.', ' Önceden ısıtılmış bir yedek dene.'))) +
    (m.rpoMet ? '' : said(t(' Reduce replication lag before promising this RPO.', ' Bu RPO için söz vermeden önce replikasyon gecikmesini azalt.'))));
  const compute = m.monthlyComputeUsd * paths;
  const disk = batch ? 0 : m.monthlyKafkaUsd;
  const subtotal = compute + disk + m.monthlyStorageUsd;
  write(el('cost'), () => t(usd(subtotal) + ' subtotal', 'Ara toplam ' + usd(subtotal)));
  const now = current = {
    name: () => fmt(input.dau) + ' DAU · ' + (batch ? said(t('batch', 'toplu')) : pattern) + ' · ' + platform,
    values: [
      [t('Events per day', 'Günlük olay'),() => fmt(m.dailyEvents)],
      [PARTITIONS,partitions],
      [EXECUTORS,executors],
      [t('Hot + archive GB', 'Sıcak + arşiv GB'),() => fmt(m.hotStorageGB + m.archiveStorageGB)],
      [t('Monthly subtotal', 'Aylık ara toplam'),() => usd(subtotal)],
      [t('RTO / RPO gaps in minutes', 'RTO / RPO farkı, dakika'),() => fmt(m.rtoGapMinutes) + ' / ' + fmt(m.rpoGapMinutes)],
    ],
  };
  el('difference').hidden = el('clear').hidden = !saved;
  write(el('pin'), saved ? t('Replace saved design', 'Saklanan tasarımı değiştir') : t('Save design for comparison', 'Karşılaştırmak için tasarımı sakla'));
  if (saved) {
    const before = saved;
    write(el('compare-title'), () => before.name() + ' → ' + now.name());
    rows('deltas',now.values.map(([name,value],i) => [name,() => said(before.values[i][1]) + ' → ' + said(value)]));
  }
  rows('prices', [['Spark CPU',() => usd(compute)],[t('Lake storage', 'Veri gölü'),() => usd(m.monthlyStorageUsd)],[t('Kafka disk', 'Kafka diski'),() => usd(disk)]]);
  write(el('exclusions'), t('Editable example rates only. Excludes Databricks DBUs, warehouse, network, memory, broker compute, orchestration, standby and tax. Cloud selection changes the design, not the rates.',
    'Bunlar değiştirebileceğin örnek ücretlerdir. Databricks DBU’ları, ambar, ağ, bellek, broker işlem gücü, orkestrasyon, yedek sistem ve vergi dahil değil. Bulut seçimi tasarımı değiştirir, ücretleri değiştirmez.'));
  el('math').replaceChildren(...[
    t('Events/day = DAU × events/player. Peak events/s = events/day ÷ 86,400 × peak ratio. Multiply by headroom for sizing.',
      'Günlük olay = DAU × oyuncu başına olay. Tepe olay/sn = günlük olay ÷ 86.400 × tepe oranı. Boyutlandırmak için bunu yedek kapasite payıyla çarp.'),
    t('Partitions = round up the larger of provisioned MB/s ÷ MB/s per partition and provisioned events/s ÷ consumer rate. Assumes even routing.',
      'Bölüm sayısı: ayrılan MB/sn ÷ bölüm başına MB/sn ile ayrılan olay/sn ÷ tüketici hızı arasından büyük olanı yukarı yuvarla. Dağıtımın dengeli olduğunu varsayar.'),
    t('Spark cores per path = round up provisioned rate ÷ events/s per core. Round up again to whole executors. Lambda budgets two equal paths. Hourly batch assumes each peak hour can drain within one hour.',
      'Yol başına Spark çekirdeği: ayrılan hız ÷ çekirdek başına olay/sn, yukarı yuvarlanmış. Sonra tam executor sayısına bir kez daha yuvarla. Lambda iki eşit yol hesaplar. Saatlik toplu işleme, en yoğun saatin de bir saat içinde eritilebildiğini varsayar.'),
    t('Hot GB = raw GB/day × stored fraction × hot days. Archive GB uses remaining retention days. Broker GB = raw GB/day × retention hours ÷ 24 × replication factor.',
      'Sıcak GB = günlük ham GB × saklanan oran × sıcak gün. Arşiv GB geri kalan saklama günlerini kullanır. Broker GB = günlük ham GB × saklama saati ÷ 24 × replikasyon faktörü.'),
    t('Monthly subtotal = allocated cores × runtime × CPU rate + each storage tier × its rate. Assumes steady-state retention. Replication lag is a proxy for potential data loss.',
      'Aylık ara toplam = ayrılan çekirdek × çalışma süresi × CPU ücreti + her saklama katmanı × kendi ücreti. Saklanan miktarın artık değişmediğini varsayar. Replikasyon gecikmesi olası veri kaybının ölçüsü sayılır.'),
  ].map(words => node('p', words)));
}
function reset() {
  const key = el('preset').value;
  const preset = presets[key];
  write(el('brief'), preset.description);
  for (const [k,v] of Object.entries(preset.inputs)) el(k).value = v;
  el('pattern').value = key === 'launch' ? 'batch' : key === 'liveops' ? 'lambda' : 'kappa';
  el('sink').value = key === 'launch' ? 'DuckDB' : 'Snowflake';
  el('compute').value = 'native';
  el('cloud').value = 'AWS';
  render();
}
el('inputs').onsubmit = e => e.preventDefault();
el('inputs').oninput = render;
el('preset').onchange = el('reset').onclick = reset;
for (const id of ['cloud','compute','sink','pattern']) el(id).onchange = render;
reset();

for (const [title, path] of [
  ['Scala','learn.html?lesson=scala'],[t('Kafka & Spark', 'Kafka ve Spark'),'streaming.html'],['Terraform','learn.html?lesson=terraform'],
  ['Airflow','learn.html?lesson=airflow'],[t('Snowflake / DuckDB model', 'Snowflake / DuckDB modeli'),'learn.html?lesson=warehouse'],
  ['CI/CD','learn.html?lesson=ci'],[t('Recovery', 'Kurtarma'),'resilience.html'],[t('Operations', 'Operasyon'),'operations.html'],
]) el('links').append(link(title,'./' + path));
fetch('./resilience.json').then(response => {
  if (!response.ok) throw Error();
  return response.json();
}).then(data => {
  if (data.source !== 'measured') throw Error();
  const {crash} = data.spark;
  const day = data.spark.captured_at.slice(0,10), ids = crash.after_restart_committed;
  write(el('evidence'), () => t('Spark file stream · ' + day + ' UTC. After SIGKILL, ' + ids + ' IDs verified in ' +
    fmt(crash.recovery_ms/1000) + ' s including JVM startup and shutdown. This small fixture cannot validate the proposed RTO or throughput.',
  'Spark dosya akışı · ' + day + ' UTC. SIGKILL sonrasında ' + ids + ' kimlik ' + fmt(crash.recovery_ms/1000) +
    ' saniyede doğrulandı. JVM’in açılışı ve kapanışı bu sürenin içinde. Bu küçük deneme, önerilen RTO’yu ya da verimi kanıtlayamaz.'));
}).catch(() => {write(el('evidence'), t('Recorded evidence unavailable. Capacity estimates remain hypothetical.',
  'Kaydedilen kanıta ulaşılamıyor. Kapasite tahminleri varsayım olarak kalıyor.'));});

for (const lesson of lessons) {
  const card = node('details');
  const pre = node('pre');
  pre.lang = 'en';
  pre.append(node('code',lesson.code));
  card.append(node('summary',lesson.title),node('h3',lesson.summary),node('p',lesson.body),node('small',lesson.language),pre);
  for (const {label,href} of lesson.links) card.append(link(label,href),node('br'));
  el('lessons').append(card);
}
const presenter = el('present');
function present(on) {
  document.body.classList.toggle('present',on);
  presenter.setAttribute('aria-pressed',on);
  write(presenter, on ? t('Exit presenter view', 'Sunum görünümünden çık') : t('Presenter view', 'Sunum görünümü'));
}
presenter.onclick = () => present(!document.body.classList.contains('present'));
document.addEventListener('keydown', e => { if (e.key === 'Escape') present(false); });
for (const tab of document.querySelectorAll('[data-view]')) {
  tab.onclick = () => {
    for (const other of document.querySelectorAll('[data-view]')) {
      other.setAttribute('aria-pressed',other === tab);
      el(other.dataset.view).hidden = other !== tab;
    }
    if (tab.dataset.view !== 'design') stopQuiz();
  };
}
let timer, score, index;
function stopQuiz() {
  clearInterval(timer);
  el('question').replaceChildren();
  write(el('feedback'), '');
  el('start').hidden = false;
}
function ask() {
  const current = challenges[index];
  const deadline = Date.now() + 90000;
  const clock = node('small');
  const box = el('question');
  write(el('feedback'), '');
  box.replaceChildren(clock, node('h3',current.question));
  let closed = false;
  function finish(answer) {
    if (closed) return;
    closed = true;
    clearInterval(timer);
    if (Date.now() >= deadline) answer = -1;
    const ok = answer === current.answer;
    if (ok) score++;
    box.querySelectorAll('button').forEach(b => { b.disabled = true; });
    const verdict = ok ? t('Correct. ', 'Doğru. ') : answer < 0 ? t('Time expired. ', 'Süre doldu. ') : t('Review this choice. ', 'Tam değil. ');
    write(el('feedback'), () => said(verdict) + said(current.options[current.answer]) + ' — ' + said(current.explanation));
    const next = node('button', index + 1 === challenges.length ? t('Show score', 'Puanı göster') : t('Next question', 'Sonraki soru'));
    next.id = 'next';
    next.onclick = () => {
      if (++index < challenges.length) ask();
      else {
        stopQuiz();
        write(el('feedback'), t('Score: ' + score + ' / ' + challenges.length + '. Revisit the engineering notes and try again.',
          'Puan: ' + score + ' / ' + challenges.length + '. Mühendislik notlarına bir daha bak ve yeniden dene.'));
      }
    };
    box.append(next);
  }
  current.options.forEach((option,i) => {
    const choice = node('button',option);
    choice.onclick = () => finish(i);
    box.append(choice);
  });
  function tick() {
    const left = Math.max(0,Math.ceil((deadline-Date.now())/1000));
    const place = (index+1) + ' / ' + challenges.length + ' · ' + left;
    write(clock, t('Question ' + place + ' s', 'Soru ' + place + ' sn'));
    if (!left) finish(-1);
  }
  timer = setInterval(tick,250);
  tick();
}
el('start').onclick = () => {
  stopQuiz();
  index = score = 0;
  el('start').hidden = true;
  ask();
};
