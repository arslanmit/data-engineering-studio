// The one map of the studio. The header, the homepage, the way to the next stop and the tests read it.
// A new page needs a stop here, or tests/test_design_rules.mjs fails. See docs/DESIGN.md.
export const stations = [
  {id: 'capture', en: 'Capture', tr: 'Topla', idea: {
    en: 'Let good events in and keep the bad ones with a reason.',
    tr: 'Sağlam olayları içeri al, bozukları nedeniyle birlikte sakla.'}},
  {id: 'move', en: 'Move', tr: 'Taşı', idea: {
    en: 'Share the work, and know where to go on after a crash.',
    tr: 'İşi paylaştır ve çökmeden sonra nereden devam edeceğini bil.'}},
  {id: 'store', en: 'Store', tr: 'Sakla', idea: {
    en: 'Fill whole hours, notice the holes and repair only those.',
    tr: 'Saatleri eksiksiz doldur, boşlukları fark et ve yalnızca onları onar.'}},
  {id: 'model', en: 'Model', tr: 'Modelle', idea: {
    en: 'Decide what one row stands for, then join and count.',
    tr: 'Bir satırın neyi temsil ettiğine karar ver, sonra birleştir ve say.'}},
  {id: 'decide', en: 'Decide', tr: 'Karar ver', idea: {
    en: 'Release a number only when every check behind it holds.',
    tr: 'Bir sayıyı ancak arkasındaki her kontrol geçince yayımla.'}},
  {id: 'ship', en: 'Ship and run', tr: 'Yayınla ve işlet', idea: {
    en: 'Change a system safely and read its signals.',
    tr: 'Sistemi güvenle değiştir ve sinyallerini oku.'}},
  {id: 'design', en: 'Design and explain', tr: 'Tasarla ve anlat', idea: {
    en: 'Draw your own system, size it and defend it.',
    tr: 'Kendi sistemini çiz, boyutlandır ve savun.'}},
];

/** deeper: the lab that carries the idea of the lesson further. */
const lesson = (id, station, scene, en, tr, idea, deeper) =>
  ({id: 'lesson-' + id, kind: 'lesson', lesson: id, station, scene, en, tr, idea, deeper, href: './learn.html?lesson=' + id});
const mission = (id, station, scene, name, idea, href = './missions.html?mission=' + id) =>
  ({id: 'mission-' + id, kind: 'mission', mission: id, station, scene, en: name, tr: name, idea, href});
/** Buttons, results and generated texts of these labs exist in English only, and their strip says so. A new lab speaks both languages. */
const ENGLISH = ['ingestion', 'simulator', 'streaming', 'resilience', 'execution', 'notebook', 'reliability', 'lakehouse', 'workspace', 'analytics', 'modeling',
  'warehouse', 'delivery', 'release', 'technical', 'operations', 'architecture', 'whiteboard', 'interview', 'atlas'];
const lab = (page, station, scene, en, tr, idea) =>
  ({id: page, kind: 'lab', page, station, scene, en, tr, idea, href: `./${page}.html`, english: ENGLISH.includes(page)});

export const stops = [
  lesson('scala', 'capture', 'contract', 'Scala contracts', 'Scala sözleşmesi', {
    en: 'A value passes the type gate first and the range gate second.',
    tr: 'Bir değer önce tip kapısından, sonra aralık kapısından geçer.'}, 'simulator'),
  mission('packets', 'capture', 'packets', 'Corrupted Packets', {
    en: 'Each bad packet stops at the first rule that it breaks.',
    tr: 'Her bozuk paket, çiğnediği ilk kuralda durur.'}),
  lab('ingestion', 'capture', 'kills', 'Fault-Tolerant Ingestion', 'Hataya Dayanıklı Veri Alımı', {
    en: 'The gap between two saves decides what a crash costs.',
    tr: 'Bir çökmenin bedelini iki kayıt arasındaki boşluk belirler.'}),

  lesson('stream', 'move', 'lanes', 'Kafka · Spark · Redis', 'Kafka · Spark · Redis', {
    en: 'Work is shared by partition. A hot partition keeps one worker busy and the others idle.',
    tr: 'İş bölümlere göre paylaşılır. Yoğun bölüm bir işleyiciyi yorar, diğerleri boş durur.'}, 'streaming'),
  mission('traffic', 'move', 'traffic', 'Traffic Storm', {
    en: 'A hot partition is only as fast as its one worker. More workers cannot share it.',
    tr: 'Yoğun bölüm, onu okuyan tek işleyici kadar hızlıdır. Yeni işleyiciler onu paylaşamaz.'}),
  lab('simulator', 'move', 'bookmark', 'Execution simulator', 'Akış simülatörü', {
    en: 'A commit is a bookmark. After a crash, reading goes on from there.',
    tr: 'Commit bir yer imidir. Çökmeden sonra okuma oradan sürer.'}),
  mission('recovery', 'move', 'tape', 'Frozen Pipeline', {
    en: 'Starting too early only repeats. Starting too late loses a sale.',
    tr: 'Erken başlamak yalnızca tekrar ettirir. Geç başlamak satış kaybettirir.'}),
  lab('streaming', 'move', 'offsets', 'Streaming Lab', 'Akış Laboratuvarı', {
    en: 'Each reader has its own position. Two different numbers can both be right.',
    tr: 'Her okuyucunun kendi konumu vardır. İki farklı sayı da doğru olabilir.'}),
  lab('resilience', 'move', 'watermark', 'Resilience Lab', 'Dayanıklılık Laboratuvarı', {
    en: 'A late event counts until its window is closed.',
    tr: 'Geç gelen olay, penceresi kapanana kadar sayılır.'}),
  lab('execution', 'move', 'runs', 'Spark Explorer', 'Spark Gezgini', {
    en: 'Three runs of one plan can differ more than two plans.',
    tr: 'Aynı planın üç koşusu, iki farklı plandan daha çok ayrışabilir.'}),
  lab('notebook', 'move', 'delta', 'Spark Notebook', 'Spark Defteri', {
    en: 'A table version is a list of files. Files never change.',
    tr: 'Tablo sürümü bir dosya listesidir. Dosyalar hiç değişmez.'}),

  lesson('airflow', 'store', 'interval', 'Airflow', 'Airflow', {
    en: 'A run owns a time interval, no matter when it starts.',
    tr: 'Bir çalıştırma, ne zaman başlarsa başlasın aynı zaman aralığından sorumludur.'}, 'reliability'),
  lesson('quality', 'store', 'fingerprint', 'Data quality', 'Veri kalitesi', {
    en: 'Count and total can be right while the rows are not.',
    tr: 'Satırlar yanlışken bile sayı ve toplam doğru çıkabilir.'}, 'reliability'),
  mission('revenue', 'store', 'drawers', 'Missing Revenue', {
    en: 'No sales and no data both look like zero.',
    tr: 'Satış olmaması da verinin eksik olması da sıfır görünür.'}),
  lab('reliability', 'store', 'late', 'Reliability Lab', 'Güvenilirlik Laboratuvarı', {
    en: 'A whole, undamaged file can still be out of date.',
    tr: 'Eksiksiz ve sağlam bir dosya yine de eskimiş olabilir.'}),
  lab('lakehouse', 'store', 'layers', 'Databricks Lakehouse', 'Databricks Lakehouse', {
    en: 'Bronze keeps everything, Silver keeps each purchase once.',
    tr: 'Bronze her şeyi, Silver her satın almayı bir kez tutar.'}),
  lab('workspace', 'store', 'pointer', 'Reproducible Workspace', 'Yinelenebilir Çalışma Alanı', {
    en: 'Readers follow one pointer, so a broken write stays invisible.',
    tr: 'Okuyucular tek bir işaretçiyi izler, yarım kalan yazma görünmez.'}),

  mission('purchase', 'model', 'receipts', 'Purchase Replay', {
    en: 'The ID makes a sale, not the amount.',
    tr: 'Satışı tutar değil, işlem kimliği belirler.'}, './#play'),
  lesson('sql', 'model', 'buckets', 'SQL · Python · dbt', 'SQL · Python · dbt', {
    en: 'The key of GROUP BY decides what one row stands for.',
    tr: 'Bir satırın neyi temsil ettiğini GROUP BY anahtarı belirler.'}, 'ingestion'),
  lesson('warehouse', 'model', 'towers', 'Snowflake · DuckDB', 'Snowflake · DuckDB', {
    en: 'Equal totals can hide different rows.',
    tr: 'Eşit toplamlar farklı satırları gizleyebilir.'}, 'warehouse'),
  lab('analytics', 'model', 'actives', 'SQL & dbt', 'SQL ve dbt', {
    en: 'Daily players do not add up to weekly players.',
    tr: 'Günlük oyuncular toplanınca haftalık oyuncu sayısını vermez.'}),
  lab('modeling', 'model', 'versions', 'dbt model explorer', 'dbt model gezgini', {
    en: 'A sale keeps the country of its own day.',
    tr: 'Bir satış, yapıldığı günün ülkesinde kalır.'}),
  lab('warehouse', 'model', 'teams', 'Warehouse Backfill', 'Veri Ambarı Doldurma', {
    en: 'An event has two times: when it happened and when it arrived.',
    tr: 'Bir olayın iki zamanı vardır: olduğu an ve ulaştığı an.'}),

  lesson('growth', 'decide', 'roas', 'Gaming analytics', 'Oyun analitiği', {
    en: 'One repeated delivery can turn a loss into a gain on paper.',
    tr: 'Tekrar gelen tek teslimat, zararı kâğıt üzerinde kâra çevirebilir.'}, 'analytics'),
  lesson('ai', 'decide', 'doors', 'AI · MCP · Governance', 'Yapay zekâ · MCP · Yönetişim', {
    en: 'An approval opens a draft, never a forbidden table.',
    tr: 'Onay bir taslağı açar, yasak bir tabloyu asla açmaz.'}),
  mission('incident', 'decide', 'lamps', 'Ultimate Incident', {
    en: 'Four checks guard one number. Each notices another fault.',
    tr: 'Tek bir sayıyı dört kontrol korur. Her biri başka bir hatayı yakalar.'}),
  lesson('capstone', 'decide', 'circuit', 'Failure Lab', 'Arıza laboratuvarı', {
    en: 'One broken link is enough to hold the report back.',
    tr: 'Raporu durdurmaya tek kopuk halka yeter.'}, 'operations'),

  lesson('terraform', 'ship', 'budget', 'Terraform', 'Terraform', {
    en: 'A plan has to meet the deadline and the budget.',
    tr: 'Bir plan hem süreye hem bütçeye uymalı.'}, 'delivery'),
  lesson('ci', 'ship', 'jobs', 'CI/CD', 'CI/CD', {
    en: 'One red job keeps the last verified version online.',
    tr: 'Tek kırmızı iş, son doğrulanmış sürümü yayında tutar.'}, 'release'),
  lesson('docker', 'ship', 'tags', 'Docker · Git · GHCR', 'Docker · Git · GHCR', {
    en: 'A tag can move. A digest is the image itself.',
    tr: 'Etiket yer değiştirebilir. Digest imajın kendisidir.'}, 'workspace'),
  lab('delivery', 'ship', 'drift', 'Scala · Terraform · CI/CD', 'Scala · Terraform · CI/CD', {
    en: 'A plan compares the code, the state and the real world.',
    tr: 'Plan; kodu, state’i ve gerçek dünyayı karşılaştırır.'}),
  lab('release', 'ship', 'swap', 'Release Gate', 'Yayın Kapısı', {
    en: 'Readers see one whole release, or the one before it.',
    tr: 'Okuyucular ya bütün bir sürümü ya da öncekini görür.'}),
  lab('technical', 'ship', 'gate', 'Technical diagrams', 'Teknik diyagramlar', {
    en: 'A rule at the door stops a wrong value before anything changes.',
    tr: 'Kapıdaki kural, yanlış değeri hiçbir şey değişmeden durdurur.'}),
  lab('operations', 'ship', 'signals', 'Operations Lab', 'Operasyon Laboratuvarı', {
    en: 'An empty queue does not prove that the data is fresh.',
    tr: 'Boş kuyruk, verinin taze olduğunu kanıtlamaz.'}),

  lesson('design', 'design', 'known', 'System design · Feature store', 'Sistem tasarımı · Feature store', {
    en: 'Use only what was known at the moment of the decision.',
    tr: 'Yalnızca karar anında bilineni kullan.'}, 'modeling'),
  lab('architecture', 'design', 'outage', 'Architecture Studio', 'Mimari Stüdyosu', {
    en: 'RPO looks back at lost data, RTO looks ahead at lost time.',
    tr: 'RPO kaybolan veriye, RTO kaybolan zamana bakar.'}),
  lab('whiteboard', 'design', 'backlog', 'Design whiteboard', 'Tasarım tahtası', {
    en: 'A queue drains only with the capacity that is left over.',
    tr: 'Kuyruk ancak artan kapasiteyle boşalır.'}),
  lab('interview', 'design', 'topics', 'Interview Center', 'Mülakat Merkezi', {
    en: 'Practise the topics that you never get asked.',
    tr: 'Sana hiç sorulmayan konuları da çalış.'}),
  lab('atlas', 'design', 'kinds', 'Portfolio Atlas', 'Portföy Atlası', {
    en: 'Know whether a number was measured, computed or made up.',
    tr: 'Bir sayının ölçüldüğünü mü, hesaplandığını mı, uydurulduğunu mu bil.'}),
];

export const station = id => stations.find(entry => entry.id === id);
export const stopsOf = id => stops.filter(stop => stop.station === id);

/** The stop of an address. The local Studio serves some labs without ".html". */
export function stopAt(path, search = '') {
  const page = path.split('/').pop().replace(/\.html$/, '');
  const query = new URLSearchParams(search);
  if (page === 'learn') return stops.find(stop => stop.lesson === (query.get('lesson') ?? 'scala')) ?? stops[0];
  if (page === 'missions') return stops.find(stop => stop.mission === query.get('mission')) ?? stops.find(stop => stop.id === 'mission-traffic');
  return stops.find(stop => stop.page === page);
}
