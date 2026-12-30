import {t} from './lab-words.js';

const repo = 'https://github.com/arslanmit/data-engineering-studio/blob/main/';

export const lessons = [
  {
    title: t('Gaming data model', 'Datenmodell für Spiele', 'Oyun veri modeli'),
    summary: t('Model player activity and revenue at separate grains.', 'Modelliere Aktivität und Umsatz der Spieler in getrennter Granularität.', 'Oyuncu etkinliğini ve geliri ayrı veri düzeylerinde modelle.'),
    body: t('Use one row per player per UTC day for activity and one row per transaction for purchases. Join each fact to player and date dimensions. Calculate DAU from the activity fact and aggregate revenue by currency before joining daily totals. A direct fact-to-fact join can multiply purchase amounts.',
      'Nimm für die Aktivität eine Zeile pro Spieler und UTC-Tag, für Käufe eine Zeile pro Transaktion. Verknüpfe jede Faktentabelle mit den Dimensionen für Spieler und Datum. Berechne die DAU aus der Aktivitätstabelle. Summiere den Umsatz je Währung, bevor du die Tageswerte verknüpfst. Ein direkter Join zweier Faktentabellen kann Kaufbeträge vervielfachen.',
      'Etkinlik için her oyuncuya UTC günü başına bir satır, satın almalar için işlem başına bir satır kullan. Her olgu tablosunu oyuncu ve tarih boyutlarına bağla. DAU’yu etkinlik tablosundan hesapla. Günlük toplamları birleştirmeden önce geliri para birimine göre topla. İki olgu tablosunu doğrudan birleştirmek satın alma tutarlarını katlayabilir.'),
    language: 'sql',
    code: `WITH fact_player_day(day_utc, player_id) AS (
  VALUES (DATE '2026-01-01', 'p1'), (DATE '2026-01-01', 'p2')
), fact_purchase(day_utc, purchase_id, cents, currency) AS (
  VALUES (DATE '2026-01-01', 'order-1', 299, 'USD'),
         (DATE '2026-01-01', 'order-2', 499, 'USD')
), activity AS (
  SELECT day_utc, COUNT(*) AS dau FROM fact_player_day GROUP BY day_utc
), revenue AS (
  SELECT day_utc, SUM(cents) AS usd_cents
  FROM fact_purchase WHERE currency = 'USD' GROUP BY day_utc
)
SELECT day_utc, dau, COALESCE(usd_cents, 0) AS usd_cents
FROM activity LEFT JOIN revenue USING (day_utc);`,
    links: [{ label: t('DuckDB purchase reconciliation', 'Käufe mit DuckDB abgleichen', 'DuckDB ile satın alma mutabakatı'), href: repo + 'pipeline/purchases.py' }],
  },
  {
    title: t('Data contracts and compatibility', 'Datenverträge und Kompatibilität', 'Veri sözleşmeleri ve uyumluluk'),
    summary: t('Define what an event means before committing its schema.', 'Lege fest, was ein Event bedeutet, bevor du sein Schema festschreibst.', 'Şemasını kesinleştirmeden önce bir olayın ne anlama geldiğini tanımla.'),
    body: t('Carry a stable event ID and a UTC event timestamp. Keep ingestion time separately. Version the payload and preserve producer identity for incident response. A v2 reader can normalize a v1 purchase to USD when the historical contract guarantees USD. Send unsupported versions and invalid amounts to a dead-letter queue with source offsets and the validation reason. Test both versions before releasing either producer or consumer.',
      'Jedes Event trägt eine stabile ID und einen UTC-Zeitstempel. Halte die Ankunftszeit getrennt davon fest. Gib der Payload eine Version und bewahre auf, welcher Producer sie geschickt hat. Das hilft bei einer Störung. Ein v2-Leser kann einen v1-Kauf auf USD normalisieren, wenn der alte Vertrag USD garantiert. Schicke nicht unterstützte Versionen und ungültige Beträge mit dem Offset der Quelle und dem Grund der Ablehnung in eine Dead-Letter-Queue. Teste beide Versionen, bevor du Producer oder Consumer ausrollst.',
      'Her olay, hiç değişmeyen bir kimlik ve UTC zaman damgası taşısın. Alım zamanını ayrı tut. Veriye bir sürüm ver ve olay incelemesi için üreticinin kimliğini sakla. Eski sözleşme USD’yi garanti ediyorsa v2 okuyucusu bir v1 satın almayı USD ile tamamlayabilir. Desteklenmeyen sürümleri ve geçersiz tutarları, kaynaktaki offset’i ve ret nedeniyle birlikte hatalı kayıt kuyruğuna (DLQ) gönder. Üreticiyi ya da tüketiciyi yayımlamadan önce iki sürümü de test et.'),
    language: 'json',
    code: `{"version": 1, "event_id": "order-1", "amount_cents": 299}
{"version": 2, "event_id": "order-2", "amount_cents": 499, "currency": "EUR"}`,
    links: [
      { label: t('Scala contract and tests', 'Scala-Vertrag und Tests', 'Scala sözleşmesi ve testleri'), href: repo + 'scala/README.md' },
      { label: t('Kafka schema and dead-letter lab', 'Labor zu Kafka-Schema und Dead Letters', 'Kafka şeması ve DLQ laboratuvarı'), href: './resilience.html' },
    ],
  },
  {
    title: t('Batch and streaming', 'Batch und Streaming', 'Toplu işleme ve akış'),
    summary: t('Choose processing cadence from the product deadline.', 'Wähle den Takt der Verarbeitung nach der Frist des Produkts.', 'İşleme sıklığını ürünün verdiği süreye göre seç.'),
    body: t('A fraud hold may need an event in seconds. A daily cohort report can use closed partitions. Streaming needs progress checkpoints, replay and late-data handling. Schedule closed-hour reconciliation in Airflow before serving aggregate KPIs. Decide which numbers are provisional and who owns the correction when late events move a metric.',
      'Bei Betrugsverdacht brauchst du ein Event vielleicht in Sekunden. Ein täglicher Kohortenbericht kann mit abgeschlossenen Partitionen arbeiten. Streaming braucht Checkpoints für den Fortschritt, einen Weg zum erneuten Verarbeiten und Regeln für verspätete Daten. Plane in Airflow den Abgleich abgeschlossener Stunden ein, bevor du aggregierte KPIs auslieferst. Lege fest, welche Zahlen vorläufig sind und wer sie korrigiert, wenn verspätete Events eine Metrik verschieben.',
      'Dolandırıcılık şüphesinde bir olay saniyeler içinde gerekebilir. Günlük kohort raporu ise kapanmış bölümlerle yetinir. Akış; kontrol noktası, yeniden işleme ve geç veri için kural ister. Toplu KPI’ları sunmadan önce kapanmış saatlerin mutabakatını Airflow’da zamanla. Hangi sayıların geçici olduğuna karar ver. Geç olaylar bir metriği değiştirince düzeltmenin kimin işi olduğu da belli olsun.'),
    language: 'sh',
    code: `# From the repository root with the documented local dependencies
python -m unittest discover -s tests -p test_bronze_report.py
bash orchestration/smoke.sh`,
    links: [
      { label: t('Airflow isolated runs', 'Isolierte Airflow-Läufe', 'Airflow’un ayrı ortamdaki çalıştırmaları'), href: repo + 'orchestration/README.md' },
      { label: t('DuckDB Bronze quality gate', 'Quality Gate für Bronze mit DuckDB', 'DuckDB Bronze kalite kapısı'), href: repo + 'pipeline/bronze_report.py' },
      { label: t('Spark throughput and lag measurements', 'Durchsatz und Rückstand von Spark, gemessen', 'Spark verim ve gecikme ölçümleri'), href: './streaming.html' },
    ],
  },
  {
    title: t('Lambda and Kappa', 'Lambda und Kappa', 'Lambda ve Kappa'),
    summary: t('Make replay, correction and serving trade-offs explicit.', 'Sag offen, welche Trade-offs du beim erneuten Verarbeiten, Korrigieren und Ausliefern eingehst.', 'Yeniden işlemede, düzeltmede ve sunumda neyden vazgeçtiğini açıkça söyle.'),
    body: t('Lambda combines a fast streaming path with batch recomputation from immutable history. It can reconcile long backfills but needs agreement across both computation paths. Kappa replays retained events through the streaming job to rebuild views. Before choosing Kappa, test how long historical replays take and whether log or archived event retention covers the correction window.',
      'Lambda verbindet einen schnellen Streaming-Weg mit einer Batch-Neuberechnung aus der unveränderlichen Historie. So lassen sich auch lange Backfills abgleichen, aber beide Rechenwege müssen übereinstimmen. Kappa schickt aufbewahrte Events noch einmal durch den Streaming-Job und baut die Sichten so neu auf. Teste vor der Wahl von Kappa, wie lange es dauert, die Historie erneut zu verarbeiten. Prüfe auch, ob Log oder Archiv den ganzen Zeitraum abdecken, in dem du noch korrigieren willst.',
      'Lambda, hızlı bir akış yolunu değişmeyen geçmişten yapılan toplu hesapla birleştirir. Uzun bir geçmişi yeniden doldurup karşılaştırabilir, ama iki hesap yolunun aynı sonucu vermesi gerekir. Kappa, tabloları yeniden kurmak için saklanan olayları akış işinden bir daha geçirir. Kappa’yı seçmeden önce geçmişi yeniden işlemenin ne kadar sürdüğünü test et. Günlük ya da arşiv, düzeltme yapabileceğin süreyi de kapsamalı.'),
    language: 'sh',
    code: `# Exercise the isolated repair path used for closed-hour reconciliation
python -m unittest discover -s tests -p test_reliability.py -v
# Exercise application-level replay and checkpoint behavior
python -m unittest discover -s tests -p test_recovery.py -v`,
    links: [
      { label: t('Backfill and replay', 'Backfill und erneute Verarbeitung', 'Yeniden doldurma ve yeniden işleme'), href: './reliability.html' },
      { label: t('Spark checkpoint and Kafka lag', 'Spark-Checkpoint und Kafka-Rückstand', 'Spark kontrol noktası ve Kafka gecikmesi'), href: repo + 'streaming/bench/src/main/scala/StreamingBench.scala' },
    ],
  },
  {
    title: t('Exactly-once effects', 'Exactly-once: genau eine Wirkung', 'Etkisi tam bir kez'),
    summary: t('Specify which duplicate effects the design prevents.', 'Benenne, welche doppelten Wirkungen der Entwurf verhindert.', 'Tasarımın hangi tekrarların etkisini önlediğini belirt.'),
    body: t('Producer idempotence covers protocol retries within its scope. Retrying the same business event as a new send can create another Kafka record. Use a stable business key, reconcile conflicting payloads, and make the sink replay-safe. A checkpoint records progress. A separate sink check proves whether the expected IDs appeared exactly once after restart.',
      'Die Idempotenz des Producers fängt nur Wiederholungen auf Protokollebene ab, und auch die nur innerhalb fester Grenzen. Schickt die Anwendung dasselbe fachliche Event als neue Nachricht, kann in Kafka ein zweiter Datensatz entstehen. Nutze einen stabilen fachlichen Schlüssel, kläre widersprüchliche Payloads und baue das Ziel so, dass es Wiederholungen verträgt. Ein Checkpoint hält den Fortschritt fest. Erst eine eigene Prüfung am Ziel beweist, dass die erwarteten IDs nach dem Neustart genau einmal da sind.',
      'Üreticinin eşsonuçluluğu (idempotence) yalnızca kendi kapsamındaki protokol tekrarlarını karşılar. Aynı iş olayını yeni bir gönderim olarak tekrarlamak Kafka’da ikinci bir kayıt oluşturabilir. Hiç değişmeyen bir iş anahtarı kullan, çelişen verileri uzlaştır ve hedefi tekrarlara dayanıklı yap. Kontrol noktası ilerlemeyi kaydeder. Beklenen kimliklerin yeniden başlamadan sonra tam bir kez göründüğünü ise hedefteki ayrı bir kontrol kanıtlar.'),
    language: 'sql',
    code: `-- DuckDB example: one authoritative record per business event.
-- Use only after the conflict gate confirms retries have the same payload.
WITH staged(event_id, delivery_seq, cents) AS (
  VALUES ('order-1', 1, 299), ('order-1', 2, 299), ('order-2', 3, 499)
)
SELECT event_id, cents FROM staged
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY event_id ORDER BY delivery_seq DESC
) = 1 ORDER BY event_id;`,
    links: [
      { label: t('Real Kafka and Spark recovery evidence', 'Nachweis: echte Wiederherstellung mit Kafka und Spark', 'Gerçek Kafka ve Spark kurtarma kanıtı'), href: './resilience.html' },
      { label: t('Duplicate and payload conflict checks', 'Prüfungen auf Duplikate und Widersprüche', 'Tekrar ve çelişki kontrolleri'), href: repo + 'pipeline/purchases.py' },
      { label: t('Spark Kafka integration reference', 'Referenz: Spark mit Kafka verbinden', 'Spark’ın Kafka bağlantısı, resmi belge'), href: 'https://spark.apache.org/docs/4.0.1/streaming/structured-streaming-kafka-integration.html' },
    ],
  },
  {
    title: t('Cloud and warehouse design', 'Cloud und Warehouse entwerfen', 'Bulut ve veri ambarı tasarımı'),
    summary: t('Choose where to ingest, retain and serve events.', 'Wähle, wo du Events annimmst, aufbewahrst und auslieferst.', 'Olayları nerede alacağını, saklayacağını ve sunacağını seç.'),
    body: t('An AWS design can pair managed Kafka with S3. A GCP design can pair Pub/Sub with Cloud Storage when consumer semantics can change. Retain raw events before warehouse transformations. Snowflake can serve curated dimensions and facts, while DuckDB can independently reconcile a sampled Parquet extract. Review regional availability, egress and provider-specific recovery before committing to a topology.',
      'Ein Entwurf für AWS kann ein verwaltetes Kafka mit S3 kombinieren. Ein Entwurf für GCP kann Pub/Sub mit Cloud Storage kombinieren, wenn sich die Consumer anders verhalten dürfen. Bewahre die rohen Events auf, bevor das Warehouse sie umformt. Snowflake kann kuratierte Dimensionen und Fakten ausliefern, während DuckDB unabhängig davon eine Stichprobe aus Parquet abgleicht. Prüfe die Verfügbarkeit in der Region, die Kosten für ausgehende Daten und wie die Wiederherstellung bei diesem Anbieter funktioniert, bevor du dich auf eine Topologie festlegst.',
      'Bir AWS tasarımı, yönetilen Kafka’yı S3 ile eşleştirebilir. Bir GCP tasarımı, tüketicinin davranışı değişebiliyorsa Pub/Sub ile Cloud Storage’ı eşleştirebilir. Ham olayları ambar dönüşümlerinden önce sakla. Snowflake hazır boyut ve olgu tablolarını sunarken DuckDB, örnek bir Parquet parçasıyla bağımsız bir mutabakat yapabilir. Bir yapıya karar vermeden önce bölgesel erişilebilirliği, veri çıkış ücretini ve sağlayıcının kurtarma yolunu incele.'),
    language: 'sql',
    code: `-- Snowflake example. Use an isolated warehouse and approved role.
-- The staging gate has already reconciled payload conflicts by event_id.
MERGE INTO fact_purchase AS target
USING (
  SELECT event_id, amount_cents, currency
  FROM purchase_stage
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY event_id ORDER BY ingest_sequence DESC
  ) = 1
) AS source
ON target.event_id = source.event_id
WHEN NOT MATCHED THEN
  INSERT (event_id, amount_cents, currency)
  VALUES (source.event_id, source.amount_cents, source.currency);`,
    links: [
      { label: t('Snowflake MERGE reference', 'Referenz: MERGE in Snowflake', 'Snowflake MERGE, resmi belge'), href: 'https://docs.snowflake.com/en/sql-reference/sql/merge' },
      { label: t('DuckDB archive verifier', 'Archivprüfung mit DuckDB', 'DuckDB arşiv denetleyicisi'), href: repo + 'pipeline/bronze_report.py' },
    ],
  },
  {
    title: t('Terraform modules and environments', 'Terraform-Module und Umgebungen', 'Terraform modülleri ve ortamları'),
    summary: t('Version the same module contract across isolated environments.', 'Nutze in allen isolierten Umgebungen denselben versionierten Modulvertrag.', 'Aynı modül sözleşmesini birbirinden ayrı ortamlarda sürümle.'),
    body: t('Define validated inputs and explicit outputs. Pin module revisions for deployed environments, restrict state access, and inspect the planned changes before apply. The public Terraform lab uses a local traffic module and exercises a disposable lifecycle. Use separate state and access boundaries for stages in a cloud design.',
      'Definiere geprüfte Eingaben und klare Ausgaben. Lege in ausgerollten Umgebungen die Revision des Moduls fest, beschränke den Zugriff auf den State und sieh dir die geplanten Änderungen vor dem Apply an. Das öffentliche Terraform-Labor nutzt ein lokales Traffic-Modul und spielt mit Wegwerf-Ressourcen einen ganzen Lebenszyklus durch. Gib in einem Cloud-Entwurf jeder Umgebung ihren eigenen State und eigene Zugriffsgrenzen.',
      'Doğrulanan girdiler ve açık çıktılar tanımla. Kurulu ortamlarda modülün sürümünü sabitle, state erişimini sınırla ve apply öncesinde planlanan değişiklikleri incele. Herkese açık Terraform laboratuvarı yerel bir trafik modülü kullanır ve geçici bir yaşam döngüsünü baştan sona çalıştırır. Bulut tasarımında her ortama ayrı state ve ayrı erişim sınırı ver.'),
    language: 'hcl',
    code: `# From infra/main.tf. Run bash infra/check.sh to exercise the module.
module "traffic" {
  source  = "./modules/traffic"
  traffic = var.traffic
}

output "traffic" {
  description = "Applied configuration for the local Python traffic simulation."
  value       = module.traffic.configuration
}`,
    links: [
      { label: t('Terraform root module call', 'Aufruf aus dem Terraform-Root-Modul', 'Terraform kök modülünün çağrısı'), href: repo + 'infra/main.tf' },
      { label: t('Terraform module contract', 'Vertrag des Terraform-Moduls', 'Terraform modülünün sözleşmesi'), href: repo + 'infra/modules/traffic/main.tf' },
      { label: t('HashiCorp module block reference', 'Referenz: module-Block von HashiCorp', 'HashiCorp modül bloğu, resmi belge'), href: 'https://developer.hashicorp.com/terraform/language/block/module' },
    ],
  },
  {
    title: t('CI/CD and recovery decisions', 'Entscheidungen zu CI/CD und Wiederherstellung', 'CI/CD ve kurtarma kararları'),
    summary: t('Tie release criteria to correctness, freshness and recovery.', 'Binde die Freigabe an Korrektheit, Aktualität und Wiederherstellung.', 'Yayın ölçütlerini doğruluğa, tazeliğe ve kurtarmaya bağla.'),
    body: t('Run contract, infrastructure and scheduler checks before publish. Require a known schema compatibility window and a response plan for failed validation. Use a previous verified artifact for code rollback when compatible. Plan data corrections independently. Validate RTO and RPO by measuring time to restore a usable service and identifying the newest recoverable event after a drill.',
      'Prüfe Vertrag, Infrastruktur und Scheduler, bevor du veröffentlichst. Es muss klar sein, wie lange Schemas kompatibel bleiben und was passiert, wenn eine Prüfung scheitert. Rolle den Code auf ein früheres geprüftes Artefakt zurück, wenn es noch passt. Plane Korrekturen an den Daten getrennt davon. Prüfe RTO und RPO mit einer Übung: Miss, wann der Dienst wieder nutzbar ist, und finde das neueste Event, das sich wiederherstellen lässt.',
      'Yayından önce sözleşme, altyapı ve zamanlayıcı kontrollerini çalıştır. Şemanın ne kadar süre uyumlu kalacağı ve doğrulama başarısız olursa ne yapılacağı belli olsun. Uyumluysa kodu geri almak için önceki doğrulanmış paketi kullan. Veri düzeltmelerini ayrıca planla. RTO ve RPO’yu bir tatbikatla doğrula: kullanılabilir bir hizmete dönüş süresini ölç ve kurtarılabilen en yeni olayı bul.'),
    language: 'sh',
    code: `# From an authenticated checkout, inspect the latest Portfolio CI result
gh run list --workflow ci.yml --limit 1 \
  --json conclusion,headSha,status,url
# Inspect the release artifact and all required jobs through its run link`,
    links: [
      { label: t('Portfolio CI workflow', 'CI-Workflow des Portfolios', 'Portföyün CI iş akışı'), href: repo + '.github/workflows/ci.yml' },
      { label: t('Operations and service objectives', 'Betrieb und Serviceziele', 'Operasyon ve hizmet hedefleri'), href: './operations.html' },
      { label: t('Observed recovery evidence', 'Nachweis zur Wiederherstellung', 'Gözlenen kurtarma kanıtı'), href: repo + 'docs/evidence/RESILIENCE-LAB.md' },
    ],
  },
  {
    title: t('Kafka partitions and Spark sizing', 'Kafka-Partitionen und Spark dimensionieren', 'Kafka bölümleri ve Spark boyutlandırması'),
    summary: t('Tie partition progress and executor headroom to measured bottlenecks.', 'Beurteile den Fortschritt der Partitionen und die Reserve der Executors anhand gemessener Engpässe.', 'Bölümlerin ilerlemesini ve executor payını ölçülen darboğazlara bağla.'),
    body: t('Set an initial event-per-trigger cap and monitor each partition backlog. Capacity depends on payload size, transformations, shuffle and sink writes. Inspect state size, spill and peak memory before tuning executor counts. This Scala excerpt uses the lab’s local Kafka source and takes its cap from the workload contract.',
      'Setze eine erste Obergrenze für Events pro Trigger und beobachte den Rückstau jeder Partition. Die Kapazität hängt von der Größe der Payload, den Transformationen, dem Shuffle und dem Schreiben ins Ziel ab. Sieh dir die Größe des States, den Spill und den höchsten Speicherverbrauch an, bevor du die Zahl der Executors änderst. Dieser Scala-Ausschnitt nutzt die lokale Kafka-Quelle des Labors und nimmt seine Obergrenze aus dem Vertrag für die Last.',
      'Tetik başına olay sayısına bir başlangıç sınırı koy ve her bölümün kuyruğunu izle. Kapasite; veri boyutuna, dönüşümlere, shuffle’a ve hedefe yazmaya bağlıdır. Executor sayısını ayarlamadan önce durum (state) boyutuna, diske taşmaya (spill) ve en yüksek belleğe bak. Bu Scala parçası laboratuvarın yerel Kafka kaynağını kullanır ve sınırını iş yükü sözleşmesinden alır.'),
    language: 'scala',
    code: `val stream = spark.readStream.format("kafka")
  .option("kafka.bootstrap.servers", Broker)
  .option("subscribe", topic)
  .option("startingOffsets", "earliest")
  .option("maxOffsetsPerTrigger", cap.toString)
  .load()
  .selectExpr("CAST(value AS STRING) AS id", "partition", "offset")`,
    links: [
      { label: t('Scala Spark benchmark source', 'Quellcode des Benchmarks in Scala und Spark', 'Scala Spark ölçümünün kaynak kodu'), href: repo + 'streaming/bench/src/main/scala/StreamingBench.scala' },
      { label: t('Compare measured partition strategies', 'Gemessene Partitionsstrategien vergleichen', 'Ölçülen bölüm stratejilerini karşılaştır'), href: './streaming.html' },
    ],
  },
  {
    title: t('Sizing and cost assumptions', 'Annahmen zu Größe und Kosten', 'Boyutlandırma ve maliyet varsayımları'),
    summary: t('Price the selected topology using independently stated units.', 'Berechne die Kosten der gewählten Topologie und gib jede Einheit einzeln an.', 'Seçtiğin yapının maliyetini her birimi ayrı belirterek hesapla.'),
    body: t('Start with average and peak events per second. Size partitions against measured service rates at your payload size and check skew. Estimate storage from daily bytes, retention, compression and copies. Account separately for broker and executor uptime, warehouse usage, storage and network transfer. Update illustrative unit rates for your region before presenting a budget.',
      'Beginne mit den Events pro Sekunde, im Mittel und in der Spitze. Dimensioniere die Partitionen nach der gemessenen Rate bei deiner Payload-Größe und prüfe, wie ungleich sich die Last auf sie verteilt. Schätze den Speicher aus Bytes pro Tag, Aufbewahrung, Kompression und Kopien. Berechne die Laufzeit von Brokern und Executors, die Warehouse-Nutzung, den Speicher und den Netzwerkverkehr getrennt. Setze die Preise deiner Region ein, bevor du ein Budget vorstellst.',
      'Saniyedeki ortalama ve tepe olay sayısıyla başla. Bölümleri, kendi veri boyutunda ölçülen işleme hızına göre boyutlandır ve dengesiz dağılıma bak. Depolamayı günlük bayttan, saklama süresinden, sıkıştırmadan ve kopya sayısından tahmin et. Broker ve executor çalışma süresini, ambar kullanımını, depolamayı ve ağ trafiğini ayrı ayrı hesapla. Bütçeyi sunmadan önce örnek birim ücretlerini kendi bölgene göre güncelle.'),
    language: 'python',
    code: `from math import ceil

daily_events = 10_000_000 * 60
peak_events_per_second = daily_events / 86_400 * 8
# Example rate after utilization headroom. Replace with target measurements.
effective_rate_per_partition = 1_500
print(ceil(peak_events_per_second / effective_rate_per_partition))`,
    links: [
      { label: t('Measured streaming results and sample limits', 'Gemessene Streaming-Ergebnisse und Grenzen der Stichprobe', 'Ölçülen akış sonuçları ve örnek sınırları'), href: repo + 'docs/evidence/STREAMING-LAB.md' },
    ],
  },
];

export const challenges = [
  {
    question: t('The game has 10 million DAU. During a live event, one region sends half the events and the busiest Kafka partition falls behind. What should you check first?',
      'Das Spiel hat 10 Millionen DAU. Bei einem Live-Event schickt eine Region die Hälfte aller Events, und die vollste Kafka-Partition kommt nicht mehr hinterher. Was prüfst du zuerst?',
      'Oyunun 10 milyon DAU’su var. Canlı bir etkinlikte olayların yarısı tek bir bölgeden geliyor ve en yoğun Kafka bölümü geride kalıyor. Önce neyi kontrol edersin?'),
    options: [t('Increase the retention period.', 'Ich verlängere die Aufbewahrung.', 'Saklama süresini uzatırım.'), t('Compare per-partition arrivals, drain rates and key skew.', 'Ich vergleiche je Partition, was ankommt und was abfließt, und wie ungleich die Schlüssel verteilt sind.', 'Bölümlere gelen olayları, erime hızlarını ve anahtar dağılımını karşılaştırırım.'), t('Increase warehouse compute.', 'Ich gebe dem Warehouse mehr Rechenleistung.', 'Veri ambarının işlem gücünü artırırım.')],
    answer: 1,
    explanation: t('The bottleneck is partition-specific. Confirm the skew and test the ordering requirements before changing partition keys or adding capacity.',
      'Der Engpass liegt in einer einzelnen Partition. Bestätige die ungleiche Verteilung und teste, welche Reihenfolge du wirklich brauchst, bevor du Schlüssel änderst oder Kapazität hinzufügst.',
      'Darboğaz tek bir bölümde. Bölüm anahtarını değiştirmeden ya da kapasite eklemeden önce dengesizliği doğrula ve sıralama ihtiyacını test et.'),
  },
  {
    question: t('An app retries a confirmed purchase with the same order ID after a timeout. The Kafka producer has idempotence enabled. What protects reported revenue?',
      'Eine App schickt nach einem Timeout einen bestätigten Kauf mit derselben Bestell-ID noch einmal. Beim Kafka-Producer ist die Idempotenz eingeschaltet. Was schützt den gemeldeten Umsatz?',
      'Bir uygulama, zaman aşımından sonra onaylanmış bir satın almayı aynı sipariş kimliğiyle yeniden gönderiyor. Kafka üreticisinde eşsonuçluluk (idempotence) açık. Raporlanan geliri ne korur?'),
    options: [t('Wait for the next Spark checkpoint.', 'Auf den nächsten Spark-Checkpoint warten.', 'Bir sonraki Spark kontrol noktasını beklemek.'), t('Increase the number of partitions.', 'Die Zahl der Partitionen erhöhen.', 'Bölüm sayısını artırmak.'), t('Reconcile and write each stable purchase ID once in the sink.', 'Im Ziel die stabilen Kauf-IDs abgleichen und jede nur einmal schreiben.', 'Hedefte satın alma kimliklerini karşılaştırıp her birini bir kez yazmak.')],
    answer: 2,
    explanation: t('The retailer observes one purchase. An application resend can be a separate Kafka operation, so preserve the business key, detect conflicts and make the sink replay-safe.',
      'Der Händler sieht einen einzigen Kauf. Schickt die App ihn erneut, kann das für Kafka ein eigener Vorgang sein. Behalte darum den fachlichen Schlüssel, erkenne Widersprüche und baue das Ziel so, dass es Wiederholungen verträgt.',
      'Mağaza tek bir satın alma görür. Uygulamanın yeniden gönderdiği olay ise Kafka için ayrı bir işlem olabilir. Bu yüzden iş anahtarını koru, çelişkileri bul ve hedefi tekrarlara dayanıklı yap.'),
  },
  {
    question: t('Store sales are due at 09:00 UTC. The most recent Bronze hour has no manifest. What should the reporting job do?',
      'Die Shop-Verkäufe sind um 09:00 UTC fällig. Zur neuesten Bronze-Stunde fehlt das Manifest. Was soll der Berichtsjob tun?',
      'Mağaza satışları 09:00 UTC’de raporlanmalı. En son Bronze saatinin manifest’i yok. Rapor işi ne yapmalı?'),
    options: [t('Flag the report as incomplete and reconcile the source interval before release.', 'Den Bericht als unvollständig markieren und das Intervall vor der Freigabe mit der Quelle abgleichen.', 'Raporu eksik diye işaretlemeli ve yayından önce o aralığı kaynakla karşılaştırmalı.'), t('Publish the missing hour as zero.', 'Die fehlende Stunde als null veröffentlichen.', 'Eksik saati sıfır olarak yayımlamalı.'), t('Replace the hour with yesterday’s value.', 'Für diese Stunde den Wert von gestern einsetzen.', 'O saatin yerine dünkü değeri koymalı.')],
    answer: 0,
    explanation: t('An absent manifest leaves the hour unverified. The team should distinguish missing input from genuinely zero sales and announce incomplete coverage.',
      'Ohne Manifest ist die Stunde nicht geprüft. Das Team sollte fehlende Eingaben von echten null Verkäufen unterscheiden und sagen, dass der Bericht lückenhaft ist.',
      'Manifest yoksa o saat doğrulanmamıştır. Ekip, eksik girdiyi gerçekten sıfır olan satıştan ayırmalı ve kapsamın eksik olduğunu bildirmeli.'),
  },
  {
    question: t('A fraud hold needs a decision in seconds and a corrected finance report needs full history. What architecture is defensible?',
      'Bei Betrugsverdacht muss in Sekunden eine Entscheidung fallen, ein korrigierter Finanzbericht braucht die ganze Historie. Welche Architektur kannst du vertreten?',
      'Dolandırıcılık kontrolü saniyeler içinde bir karar istiyor. Düzeltilmiş finans raporu ise bütün geçmişi istiyor. Hangi mimariyi savunabilirsin?'),
    options: [t('Refresh both outputs monthly.', 'Beide Ergebnisse einmal im Monat aktualisieren.', 'İki çıktıyı da ayda bir yenilemek.'), t('Use a low-latency path for holds and a reconciled historical path for finance.', 'Ein Weg mit niedriger Latenz für den Betrugsverdacht und ein abgeglichener Weg über die Historie für die Finanzen.', 'Kontrol için düşük gecikmeli bir yol, finans için geçmişin mutabakatını yapan ikinci bir yol.'), t('Use a separate copy of the event with a new business ID.', 'Eine eigene Kopie des Events mit einer neuen fachlichen ID.', 'Olayın yeni bir iş kimliği taşıyan ayrı bir kopyası.')],
    answer: 1,
    explanation: t('The workloads have different freshness and correctness needs. Use stable identifiers and common business rules to reconcile outcomes across both paths.',
      'Die beiden Aufgaben stellen unterschiedliche Anforderungen an Aktualität und Korrektheit. Mit stabilen IDs und gemeinsamen fachlichen Regeln kannst du die Ergebnisse beider Wege abgleichen.',
      'İki iş yükünün tazelik ve doğruluk ihtiyacı farklı. İki yolun sonuçlarını karşılaştırabilmek için değişmeyen kimlikler ve ortak iş kuralları kullan.'),
  },
  {
    question: t('The recovery objectives are RTO 30 minutes and RPO 5 minutes. A drill restores a usable report after 20 minutes from data that was 12 minutes behind at the failure. Which objective was met?',
      'Die Ziele sind RTO 30 Minuten und RPO 5 Minuten. In einer Übung ist nach 20 Minuten wieder ein brauchbarer Bericht da. Seine Daten lagen beim Ausfall 12 Minuten zurück. Welches Ziel wurde erreicht?',
      'Kurtarma hedefleri: RTO 30 dakika, RPO 5 dakika. Bir tatbikatta kullanılabilir rapor 20 dakikada geri geldi, verisi ise arıza anında 12 dakika gerideydi. Hangi hedef tuttu?'),
    options: [t('RTO and RPO.', 'RTO und RPO.', 'RTO ve RPO.'), t('RPO only.', 'Nur das RPO.', 'Yalnızca RPO.'), t('RTO only.', 'Nur das RTO.', 'Yalnızca RTO.')],
    answer: 2,
    explanation: t('The service returned in 20 minutes, meeting the 30-minute RTO. The recoverable data lag was 12 minutes, above the 5-minute RPO.',
      'Der Dienst war nach 20 Minuten zurück, das RTO von 30 Minuten ist erreicht. Die Daten, die sich wiederherstellen ließen, lagen 12 Minuten zurück. Das ist mehr als das RPO von 5 Minuten.',
      'Hizmet 20 dakikada geri geldi, yani 30 dakikalık RTO tuttu. Kurtarılabilen veri 12 dakika gerideydi ve bu, 5 dakikalık RPO’yu aşıyor.'),
  },
  {
    question: t('A new purchase schema adds a currency field. Old records were USD by contract. How should the migration treat them?',
      'Ein neues Schema für Käufe bekommt ein Feld für die Währung. Alte Datensätze waren laut Vertrag in USD. Wie soll die Migration mit ihnen umgehen?',
      'Yeni satın alma şemasına bir para birimi alanı ekleniyor. Eski kayıtlar sözleşme gereği USD idi. Geçişte onlara ne yapılmalı?'),
    options: [t('Keep v1 readable, apply the USD default and test v1 and v2 with their expected outcomes.', 'v1 lesbar halten, USD als Standard einsetzen und v1 und v2 mit ihren erwarteten Ergebnissen testen.', 'v1 okunabilir kalmalı, eksik alana USD yazılmalı, v1 ve v2 beklenen sonuçlarıyla test edilmeli.'), t('Infer currency from the current player region.', 'Die Währung aus der heutigen Region des Spielers ableiten.', 'Para birimi, oyuncunun bugünkü bölgesinden tahmin edilmeli.'), t('Drop all old purchases when the first v2 record arrives.', 'Alle alten Käufe verwerfen, sobald der erste v2-Datensatz ankommt.', 'İlk v2 kaydı gelince eski satın almaların hepsi atılmalı.')],
    answer: 0,
    explanation: t('A version-aware reader can apply the contract’s known historical default. Keep schema compatibility checks in CI and record unexpected events in a dead-letter queue.',
      'Ein Leser, der die Versionen kennt, kann den bekannten Standardwert des alten Vertrags einsetzen. Prüfe die Schema-Kompatibilität in der CI und halte unerwartete Events in einer Dead-Letter-Queue fest.',
      'Sürümü tanıyan bir okuyucu, eski sözleşmenin bilinen para birimini yazabilir. Şema uyumluluğunu CI’da kontrol et ve beklenmeyen olayları hatalı kayıt kuyruğuna (DLQ) yaz.'),
  },
  {
    question: t('After a release, streaming lag stays at zero but the most recent event is four hours old. What is the next diagnostic step?',
      'Nach einem Release bleibt der Rückstand im Streaming bei null, aber das neueste Event ist vier Stunden alt. Was prüfst du als Nächstes?',
      'Bir yayından sonra akışın gecikmesi sıfırda kalıyor, ama en yeni olay dört saatlik. Teşhis için sıradaki adım nedir?'),
    options: [t('Scale Spark immediately.', 'Spark sofort skalieren.', 'Spark’ı hemen büyütmek.'), t('Check source health and compare event-time freshness with arrival time.', 'Den Zustand der Quelle prüfen und die Eventzeit mit der Ankunftszeit vergleichen.', 'Kaynağın sağlığına bakmak ve olayların oluş zamanını varış zamanıyla karşılaştırmak.'), t('Set the latency dashboard to green.', 'Das Latenz-Dashboard auf Grün stellen.', 'Gecikme panosunu yeşile çevirmek.')],
    answer: 1,
    explanation: t('The queue can be empty when upstream stops delivering. Compare source availability and the timestamps of the newest published records.',
      'Die Queue ist auch dann leer, wenn die Quelle nichts mehr liefert. Vergleiche, ob die Quelle erreichbar ist und welche Zeitstempel die neuesten veröffentlichten Datensätze haben.',
      'Kaynak göndermeyi bırakınca kuyruk da boş kalır. Kaynağın erişilebilirliğini ve en yeni kayıtların zaman damgalarını karşılaştır.'),
  },
  {
    question: t('Two isolated trials show lower throughput with balanced routing. How would you defend a partition decision for launch?',
      'Zwei isolierte Versuche zeigen mit gleichmäßiger Verteilung weniger Durchsatz. Wie begründest du deine Entscheidung zu den Partitionen für den Launch?',
      'Ayrı ortamdaki iki denemede dengeli dağıtımın verimi daha düşük çıktı. Çıkış için bölüm kararını nasıl savunursun?'),
    options: [t('Choose balanced immediately because the broker counts look even.', 'Ich nehme sofort die gleichmäßige Verteilung, weil die Zahlen der Broker ausgeglichen aussehen.', 'Broker sayıları eşit göründüğü için hemen dengeliyi seçerim.'), t('Roll out the fastest trial result to production.', 'Ich bringe das Ergebnis des schnellsten Versuchs in Produktion.', 'En hızlı denemenin sonucunu doğrudan üretime alırım.'), t('Collect representative tests under sustained load and compare lag, tail latency and ordering requirements.',
      'Ich teste realistisch unter Dauerlast und vergleiche den Rückstand, die Latenz der langsamsten Events (Tail-Latenz) und die nötige Reihenfolge.',
      'Sürekli yük altında gerçeğe yakın testler yapar, gecikmeyi, en yavaş yanıtları ve sıralama ihtiyacını karşılaştırırım.')],
    answer: 2,
    explanation: t('The existing runs measured a bounded load. The launch decision needs evidence at representative event volumes, key distributions and recovery targets.',
      'Die vorhandenen Läufe haben eine begrenzte Last gemessen. Für den Launch brauchst du Nachweise mit realistischen Eventmengen, Schlüsselverteilungen und Zielen für die Wiederherstellung.',
      'Eldeki koşular sınırlı bir yükü ölçtü. Çıkış kararı; gerçeğe yakın olay sayısı, anahtar dağılımı ve kurtarma hedefleriyle toplanmış kanıt ister.'),
  },
];
