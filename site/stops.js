// The one map of the studio. The header, the homepage, the way to the next stop and the tests read it.
// A new page needs a stop here, or tests/test_design_rules.mjs fails. See docs/DESIGN.md.
import {every, t} from './languages.js';

export const stations = [
  {id: 'capture', en: 'Capture', de: 'Erfassen', tr: 'Topla', idea: {
    en: 'Let good events in and keep the bad ones with a reason.',
    de: 'Lass gute Events herein und hebe die schlechten mit einem Grund auf.',
    tr: 'Sağlam olayları içeri al, bozukları nedeniyle birlikte sakla.'}},
  {id: 'move', en: 'Move', de: 'Bewegen', tr: 'Taşı', idea: {
    en: 'Share the work, and know where to go on after a crash.',
    de: 'Verteile die Arbeit und merk dir, wo es nach einem Absturz weitergeht.',
    tr: 'İşi paylaştır ve çökmeden sonra nereden devam edeceğini bil.'}},
  {id: 'store', en: 'Store', de: 'Speichern', tr: 'Sakla', idea: {
    en: 'Fill whole hours, notice the holes and repair only those.',
    de: 'Fülle ganze Stunden, erkenne die Lücken und repariere nur diese.',
    tr: 'Saatleri eksiksiz doldur, boşlukları fark et ve yalnızca onları onar.'}},
  {id: 'model', en: 'Model', de: 'Modellieren', tr: 'Modelle', idea: {
    en: 'Decide what one row stands for, then join and count.',
    de: 'Lege fest, wofür eine Zeile steht. Dann verknüpfe und zähle.',
    tr: 'Bir satırın neyi temsil ettiğine karar ver, sonra birleştir ve say.'}},
  {id: 'decide', en: 'Decide', de: 'Entscheiden', tr: 'Karar ver', idea: {
    en: 'Release a number only when every check behind it holds.',
    de: 'Gib eine Zahl erst frei, wenn jede Prüfung dahinter bestanden ist.',
    tr: 'Bir sayıyı ancak arkasındaki her kontrol geçince yayımla.'}},
  {id: 'ship', en: 'Ship and run', de: 'Ausliefern und betreiben', tr: 'Yayınla ve işlet', idea: {
    en: 'Change a system safely and read its signals.',
    de: 'Ändere ein System sicher und lies seine Signale.',
    tr: 'Sistemi güvenle değiştir ve sinyallerini oku.'}},
  {id: 'design', en: 'Design and explain', de: 'Entwerfen und erklären', tr: 'Tasarla ve anlat', idea: {
    en: 'Draw your own system, size it and defend it.',
    de: 'Zeichne dein eigenes System, dimensioniere es und verteidige es.',
    tr: 'Kendi sistemini çiz, boyutlandır ve savun.'}},
];

/** deeper: the lab that carries the idea of the lesson further. */
const lesson = (id, station, scene, name, idea, deeper) =>
  ({id: 'lesson-' + id, kind: 'lesson', lesson: id, station, scene, ...name, idea, deeper, href: './learn.html?lesson=' + id});
const mission = (id, station, scene, name, idea, href = './missions.html?mission=' + id) =>
  ({id: 'mission-' + id, kind: 'mission', mission: id, station, scene, ...every(() => name), idea, href});
/** Buttons, results and generated texts of these labs exist in English only, and their strip says so. A new lab speaks every language of the bar. */
const ENGLISH = ['workspace', 'analytics', 'modeling',
  'warehouse', 'delivery', 'release', 'technical', 'whiteboard', 'interview', 'atlas'];
const lab = (page, station, scene, name, idea) =>
  ({id: page, kind: 'lab', page, station, scene, ...name, idea, href: `./${page}.html`, english: ENGLISH.includes(page)});

export const stops = [
  lesson('scala', 'capture', 'contract', t('Scala contracts', 'Scala-Verträge', 'Scala sözleşmesi'), {
    en: 'A value passes the type gate first and the range gate second.',
    de: 'Ein Wert muss erst durch das Tor für den Typ, dann durch das Tor für den Bereich.',
    tr: 'Bir değer önce tip kapısından, sonra aralık kapısından geçer.'}, 'simulator'),
  mission('packets', 'capture', 'packets', 'Corrupted Packets', {
    en: 'Each bad packet stops at the first rule that it breaks.',
    de: 'Jedes kaputte Paket bleibt an der ersten Regel hängen, die es verletzt.',
    tr: 'Her bozuk paket, çiğnediği ilk kuralda durur.'}),
  lab('ingestion', 'capture', 'kills', t('Fault-Tolerant Ingestion', 'Fehlertolerante Ingestion', 'Hataya Dayanıklı Veri Alımı'), {
    en: 'The gap between two saves decides what a crash costs.',
    de: 'Die Lücke zwischen zwei Speicherungen entscheidet, was ein Absturz kostet.',
    tr: 'Bir çökmenin bedelini iki kayıt arasındaki boşluk belirler.'}),

  lesson('stream', 'move', 'lanes', t('Kafka · Spark · Redis', 'Kafka · Spark · Redis', 'Kafka · Spark · Redis'), {
    en: 'Work is shared by partition. A hot partition keeps one worker busy and the others idle.',
    de: 'Die Arbeit wird nach Partitionen verteilt. Eine heiße Partition hält einen Worker auf Trab, die anderen warten.',
    tr: 'İş bölümlere göre paylaşılır. Yoğun bölüm bir işleyiciyi yorar, diğerleri boş durur.'}, 'streaming'),
  mission('traffic', 'move', 'traffic', 'Traffic Storm', {
    en: 'A hot partition is only as fast as its one worker. More workers cannot share it.',
    de: 'Eine heiße Partition ist nur so schnell wie ihr einer Worker. Weitere Worker können sie nicht teilen.',
    tr: 'Yoğun bölüm, onu okuyan tek işleyici kadar hızlıdır. Yeni işleyiciler onu paylaşamaz.'}),
  lab('simulator', 'move', 'bookmark', t('Execution simulator', 'Ablaufsimulator', 'Akış simülatörü'), {
    en: 'A commit is a bookmark. After a crash, reading goes on from there.',
    de: 'Ein Commit ist ein Lesezeichen. Nach einem Absturz geht das Lesen von dort weiter.',
    tr: 'Commit bir yer imidir. Çökmeden sonra okuma oradan sürer.'}),
  mission('recovery', 'move', 'tape', 'Frozen Pipeline', {
    en: 'Starting too early only repeats. Starting too late loses a sale.',
    de: 'Wer zu früh anfängt, wiederholt nur. Wer zu spät anfängt, verliert einen Verkauf.',
    tr: 'Erken başlamak yalnızca tekrar ettirir. Geç başlamak satış kaybettirir.'}),
  lab('streaming', 'move', 'offsets', t('Streaming Lab', 'Streaming-Labor', 'Akış Laboratuvarı'), {
    en: 'Each reader has its own position. Two different numbers can both be right.',
    de: 'Jeder Leser hat seine eigene Position. Zwei verschiedene Zahlen können beide stimmen.',
    tr: 'Her okuyucunun kendi konumu vardır. İki farklı sayı da doğru olabilir.'}),
  lab('resilience', 'move', 'watermark', t('Resilience Lab', 'Resilience-Labor', 'Dayanıklılık Laboratuvarı'), {
    en: 'A late event counts until its window is closed.',
    de: 'Ein verspätetes Event zählt, bis sein Fenster geschlossen ist.',
    tr: 'Geç gelen olay, penceresi kapanana kadar sayılır.'}),
  lab('execution', 'move', 'runs', t('Spark Explorer', 'Spark Explorer', 'Spark Gezgini'), {
    en: 'Three runs of one plan can differ more than two plans.',
    de: 'Drei Läufe eines Plans können weiter auseinanderliegen als zwei Pläne.',
    tr: 'Aynı planın üç koşusu, iki farklı plandan daha çok ayrışabilir.'}),
  lab('notebook', 'move', 'delta', t('Spark Notebook', 'Spark Notebook', 'Spark Defteri'), {
    en: 'A table version is a list of files. Files never change.',
    de: 'Eine Tabellenversion ist eine Liste von Dateien. Dateien ändern sich nie.',
    tr: 'Tablo sürümü bir dosya listesidir. Dosyalar hiç değişmez.'}),

  lesson('airflow', 'store', 'interval', t('Airflow', 'Airflow', 'Airflow'), {
    en: 'A run owns a time interval, no matter when it starts.',
    de: 'Zu einem Lauf gehört ein Zeitintervall, egal wann er startet.',
    tr: 'Bir çalıştırma, ne zaman başlarsa başlasın aynı zaman aralığından sorumludur.'}, 'reliability'),
  lesson('quality', 'store', 'fingerprint', t('Data quality', 'Datenqualität', 'Veri kalitesi'), {
    en: 'Count and total can be right while the rows are not.',
    de: 'Anzahl und Summe können stimmen, auch wenn die Zeilen falsch sind.',
    tr: 'Satırlar yanlışken bile sayı ve toplam doğru çıkabilir.'}, 'reliability'),
  mission('revenue', 'store', 'drawers', 'Missing Revenue', {
    en: 'No sales and no data both look like zero.',
    de: 'Keine Verkäufe und keine Daten sehen beide wie null aus.',
    tr: 'Satış olmaması da verinin eksik olması da sıfır görünür.'}),
  lab('reliability', 'store', 'late', t('Reliability Lab', 'Reliability-Labor', 'Güvenilirlik Laboratuvarı'), {
    en: 'A whole, undamaged file can still be out of date.',
    de: 'Eine ganze, unbeschädigte Datei kann trotzdem veraltet sein.',
    tr: 'Eksiksiz ve sağlam bir dosya yine de eskimiş olabilir.'}),
  lab('lakehouse', 'store', 'layers', t('Databricks Lakehouse', 'Databricks Lakehouse', 'Databricks Lakehouse'), {
    en: 'Bronze keeps everything, Silver keeps each purchase once.',
    de: 'Bronze behält alles, Silver behält jeden Kauf einmal.',
    tr: 'Bronze her şeyi, Silver her satın almayı bir kez tutar.'}),
  lab('workspace', 'store', 'pointer', t('Reproducible Workspace', 'Reproduzier\u00adbarer Workspace', 'Yinelenebilir Çalışma Alanı'), {
    en: 'Readers follow one pointer, so a broken write stays invisible.',
    de: 'Leser folgen einem Zeiger, darum bleibt ein abgebrochener Schreibvorgang unsichtbar.',
    tr: 'Okuyucular tek bir işaretçiyi izler, yarım kalan yazma görünmez.'}),

  mission('purchase', 'model', 'receipts', 'Purchase Replay', {
    en: 'The ID makes a sale, not the amount.',
    de: 'Die ID macht den Verkauf aus, nicht der Betrag.',
    tr: 'Satışı tutar değil, işlem kimliği belirler.'}, './#play'),
  lesson('sql', 'model', 'buckets', t('SQL · Python · dbt', 'SQL · Python · dbt', 'SQL · Python · dbt'), {
    en: 'The key of GROUP BY decides what one row stands for.',
    de: 'Der Schlüssel von GROUP BY legt fest, wofür eine Zeile steht.',
    tr: 'Bir satırın neyi temsil ettiğini GROUP BY anahtarı belirler.'}, 'ingestion'),
  lesson('warehouse', 'model', 'towers', t('Snowflake · DuckDB', 'Snowflake · DuckDB', 'Snowflake · DuckDB'), {
    en: 'Equal totals can hide different rows.',
    de: 'Gleiche Summen können verschiedene Zeilen verbergen.',
    tr: 'Eşit toplamlar farklı satırları gizleyebilir.'}, 'warehouse'),
  lab('analytics', 'model', 'actives', t('SQL & dbt', 'SQL & dbt', 'SQL ve dbt'), {
    en: 'Daily players do not add up to weekly players.',
    de: 'Die Spieler der einzelnen Tage ergeben zusammen nicht die Spieler der Woche.',
    tr: 'Günlük oyuncular toplanınca haftalık oyuncu sayısını vermez.'}),
  lab('modeling', 'model', 'versions', t('dbt model explorer', 'dbt-Modell-Explorer', 'dbt model gezgini'), {
    en: 'A sale keeps the country of its own day.',
    de: 'Ein Verkauf behält das Land seines eigenen Tages.',
    tr: 'Bir satış, yapıldığı günün ülkesinde kalır.'}),
  lab('warehouse', 'model', 'teams', t('Warehouse Backfill', 'Warehouse-Backfill', 'Veri Ambarı Doldurma'), {
    en: 'An event has two times: when it happened and when it arrived.',
    de: 'Ein Event hat zwei Zeiten: wann es passiert ist und wann es ankam.',
    tr: 'Bir olayın iki zamanı vardır: olduğu an ve ulaştığı an.'}),

  lesson('growth', 'decide', 'roas', t('Gaming analytics', 'Gaming Analytics', 'Oyun analitiği'), {
    en: 'One repeated delivery can turn a loss into a gain on paper.',
    de: 'Eine doppelte Zustellung kann auf dem Papier aus Verlust Gewinn machen.',
    tr: 'Tekrar gelen tek teslimat, zararı kâğıt üzerinde kâra çevirebilir.'}, 'metrics'),
  lab('metrics', 'decide', 'cohorts', t('Cohort Metrics', 'Kohorten-Kennzahlen', 'Kohort Metrikleri'), {
    en: 'A refund belongs to the day of its award, however late it arrives.',
    de: 'Eine Erstattung gehört zum Tag ihrer Belohnung, egal wie spät sie ankommt.',
    tr: 'İade, ne kadar geç gelirse gelsin, ödülünün gününe aittir.'}),
  lesson('ai', 'decide', 'doors', t('AI · MCP · Governance', 'KI · MCP · Governance', 'Yapay zekâ · MCP · Yönetişim'), {
    en: 'An approval opens a draft, never a forbidden table.',
    de: 'Eine Freigabe öffnet einen Entwurf, nie eine verbotene Tabelle.',
    tr: 'Onay bir taslağı açar, yasak bir tabloyu asla açmaz.'}),
  mission('incident', 'decide', 'lamps', 'Ultimate Incident', {
    en: 'Four checks guard one number. Each notices another fault.',
    de: 'Vier Prüfungen bewachen eine Zahl. Jede bemerkt einen anderen Fehler.',
    tr: 'Tek bir sayıyı dört kontrol korur. Her biri başka bir hatayı yakalar.'}),
  lesson('capstone', 'decide', 'circuit', t('Failure Lab', 'Störungslabor', 'Arıza laboratuvarı'), {
    en: 'One broken link is enough to hold the report back.',
    de: 'Eine Unterbrechung reicht, um den Bericht aufzuhalten.',
    tr: 'Raporu durdurmaya tek kopuk halka yeter.'}, 'operations'),

  lesson('terraform', 'ship', 'budget', t('Terraform', 'Terraform', 'Terraform'), {
    en: 'A plan has to meet the deadline and the budget.',
    de: 'Ein Plan muss die Frist und das Budget einhalten.',
    tr: 'Bir plan hem süreye hem bütçeye uymalı.'}, 'delivery'),
  lesson('ci', 'ship', 'jobs', t('CI/CD', 'CI/CD', 'CI/CD'), {
    en: 'One red job keeps the last verified version online.',
    de: 'Ein roter Job hält die letzte geprüfte Version online.',
    tr: 'Tek kırmızı iş, son doğrulanmış sürümü yayında tutar.'}, 'release'),
  lesson('docker', 'ship', 'tags', t('Docker · Git · GHCR', 'Docker · Git · GHCR', 'Docker · Git · GHCR'), {
    en: 'A tag can move. A digest is the image itself.',
    de: 'Ein Image-Tag kann wandern. Ein Digest ist das Image selbst.',
    tr: 'Etiket yer değiştirebilir. Digest imajın kendisidir.'}, 'workspace'),
  lab('delivery', 'ship', 'drift', t('Scala · Terraform · CI/CD', 'Scala · Terraform · CI/CD', 'Scala · Terraform · CI/CD'), {
    en: 'A plan compares the code, the state and the real world.',
    de: 'Ein Plan vergleicht den Code, den State und die echte Welt.',
    tr: 'Plan; kodu, state’i ve gerçek dünyayı karşılaştırır.'}),
  lab('release', 'ship', 'swap', t('Release Gate', 'Release Gate', 'Yayın Kapısı'), {
    en: 'Readers see one whole release, or the one before it.',
    de: 'Leser sehen ein ganzes Release oder das davor.',
    tr: 'Okuyucular ya bütün bir sürümü ya da öncekini görür.'}),
  lab('cluster', 'ship', 'lists', t('Disposable Cluster', 'Wegwerf-Cluster', 'Tek Kullanımlık Küme'), {
    en: 'The state is the list of what Terraform may remove. Give each environment its own.',
    de: 'Der State ist die Liste dessen, was Terraform entfernen darf. Gib jeder Umgebung einen eigenen.',
    tr: 'State, Terraform’un silebileceği şeylerin listesidir. Her ortama kendi state’ini ver.'}),
  lab('technical', 'ship', 'gate', t('Technical diagrams', 'Technische Diagramme', 'Teknik diyagramlar'), {
    en: 'A rule at the door stops a wrong value before anything changes.',
    de: 'Eine Regel am Eingang stoppt einen falschen Wert, bevor sich etwas ändert.',
    tr: 'Kapıdaki kural, yanlış değeri hiçbir şey değişmeden durdurur.'}),
  lab('operations', 'ship', 'signals', t('Operations Lab', 'Operations-Labor', 'Operasyon Laboratuvarı'), {
    en: 'An empty queue does not prove that the data is fresh.',
    de: 'Eine leere Queue beweist nicht, dass die Daten aktuell sind.',
    tr: 'Boş kuyruk, verinin taze olduğunu kanıtlamaz.'}),

  lesson('design', 'design', 'known', t('System design · Feature store', 'Systemdesign · Feature Store', 'Sistem tasarımı · Feature store'), {
    en: 'Use only what was known at the moment of the decision.',
    de: 'Nutze nur, was im Moment der Entscheidung bekannt war.',
    tr: 'Yalnızca karar anında bilineni kullan.'}, 'modeling'),
  lab('architecture', 'design', 'outage', t('Architecture Studio', 'Architektur-Studio', 'Mimari Stüdyosu'), {
    en: 'RPO looks back at lost data, RTO looks ahead at lost time.',
    de: 'RPO blickt zurück auf verlorene Daten, RTO voraus auf verlorene Zeit.',
    tr: 'RPO kaybolan veriye, RTO kaybolan zamana bakar.'}),
  lab('whiteboard', 'design', 'backlog', t('Design whiteboard', 'Design-Whiteboard', 'Tasarım tahtası'), {
    en: 'A queue drains only with the capacity that is left over.',
    de: 'Eine Queue leert sich nur mit der Kapazität, die übrig bleibt.',
    tr: 'Kuyruk ancak artan kapasiteyle boşalır.'}),
  lab('interview', 'design', 'topics', t('Interview Center', 'Interview Center', 'Mülakat Merkezi'), {
    en: 'Practise the topics that you never get asked.',
    de: 'Übe die Themen, nach denen dich nie jemand fragt.',
    tr: 'Sana hiç sorulmayan konuları da çalış.'}),
  lab('atlas', 'design', 'kinds', t('Portfolio Atlas', 'Portfolio-Atlas', 'Portföy Atlası'), {
    en: 'Know whether a number was measured, computed or made up.',
    de: 'Frag bei jeder Zahl, ob sie gemessen, berechnet oder erfunden ist.',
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
