import {t} from './lab-words.js';

const repo = 'https://github.com/arslanmit/data-engineering-studio/blob/main/';

export const lessons = [
  {
    title: t('Gaming data model', 'Oyun veri modeli'),
    summary: t('Model player activity and revenue at separate grains.', 'Oyuncu etkinliğini ve geliri ayrı veri düzeylerinde modelle.'),
    body: t('Use one row per player per UTC day for activity and one row per transaction for purchases. Join each fact to player and date dimensions. Calculate DAU from the activity fact and aggregate revenue by currency before joining daily totals. A direct fact-to-fact join can multiply purchase amounts.',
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
    links: [{ label: t('DuckDB purchase reconciliation', 'DuckDB ile satın alma mutabakatı'), href: repo + 'pipeline/purchases.py' }],
  },
  {
    title: t('Data contracts and compatibility', 'Veri sözleşmeleri ve uyumluluk'),
    summary: t('Define what an event means before committing its schema.', 'Şemasını kesinleştirmeden önce bir olayın ne anlama geldiğini tanımla.'),
    body: t('Carry a stable event ID and a UTC event timestamp. Keep ingestion time separately. Version the payload and preserve producer identity for incident response. A v2 reader can normalize a v1 purchase to USD when the historical contract guarantees USD. Send unsupported versions and invalid amounts to a dead-letter queue with source offsets and the validation reason. Test both versions before releasing either producer or consumer.',
      'Her olay, hiç değişmeyen bir kimlik ve UTC zaman damgası taşısın. Alım zamanını ayrı tut. Veriye bir sürüm ver ve olay incelemesi için üreticinin kimliğini sakla. Eski sözleşme USD’yi garanti ediyorsa v2 okuyucusu bir v1 satın almayı USD ile tamamlayabilir. Desteklenmeyen sürümleri ve geçersiz tutarları, kaynaktaki offset’i ve ret nedeniyle birlikte hatalı kayıt kuyruğuna (DLQ) gönder. Üreticiyi ya da tüketiciyi yayımlamadan önce iki sürümü de test et.'),
    language: 'json',
    code: `{"version": 1, "event_id": "order-1", "amount_cents": 299}
{"version": 2, "event_id": "order-2", "amount_cents": 499, "currency": "EUR"}`,
    links: [
      { label: t('Scala contract and tests', 'Scala sözleşmesi ve testleri'), href: repo + 'scala/README.md' },
      { label: t('Kafka schema and dead-letter lab', 'Kafka şeması ve DLQ laboratuvarı'), href: './resilience.html' },
    ],
  },
  {
    title: t('Batch and streaming', 'Toplu işleme ve akış'),
    summary: t('Choose processing cadence from the product deadline.', 'İşleme sıklığını ürünün verdiği süreye göre seç.'),
    body: t('A fraud hold may need an event in seconds. A daily cohort report can use closed partitions. Streaming needs progress checkpoints, replay and late-data handling. Schedule closed-hour reconciliation in Airflow before serving aggregate KPIs. Decide which numbers are provisional and who owns the correction when late events move a metric.',
      'Dolandırıcılık şüphesinde bir olay saniyeler içinde gerekebilir. Günlük kohort raporu ise kapanmış bölümlerle yetinir. Akış; kontrol noktası, yeniden işleme ve geç veri için kural ister. Toplu KPI’ları sunmadan önce kapanmış saatlerin mutabakatını Airflow’da zamanla. Hangi sayıların geçici olduğuna karar ver. Geç olaylar bir metriği değiştirince düzeltmenin kimin işi olduğu da belli olsun.'),
    language: 'sh',
    code: `# From the repository root with the documented local dependencies
python -m unittest discover -s tests -p test_bronze_report.py
bash orchestration/smoke.sh`,
    links: [
      { label: t('Airflow isolated runs', 'Airflow’un ayrı ortamdaki çalıştırmaları'), href: repo + 'orchestration/README.md' },
      { label: t('DuckDB Bronze quality gate', 'DuckDB Bronze kalite kapısı'), href: repo + 'pipeline/bronze_report.py' },
      { label: t('Spark throughput and lag measurements', 'Spark verim ve gecikme ölçümleri'), href: './streaming.html' },
    ],
  },
  {
    title: t('Lambda and Kappa', 'Lambda ve Kappa'),
    summary: t('Make replay, correction and serving trade-offs explicit.', 'Yeniden işlemede, düzeltmede ve sunumda neyden vazgeçtiğini açıkça söyle.'),
    body: t('Lambda combines a fast streaming path with batch recomputation from immutable history. It can reconcile long backfills but needs agreement across both computation paths. Kappa replays retained events through the streaming job to rebuild views. Before choosing Kappa, test how long historical replays take and whether log or archived event retention covers the correction window.',
      'Lambda, hızlı bir akış yolunu değişmeyen geçmişten yapılan toplu hesapla birleştirir. Uzun bir geçmişi yeniden doldurup karşılaştırabilir, ama iki hesap yolunun aynı sonucu vermesi gerekir. Kappa, tabloları yeniden kurmak için saklanan olayları akış işinden bir daha geçirir. Kappa’yı seçmeden önce geçmişi yeniden işlemenin ne kadar sürdüğünü test et. Günlük ya da arşiv, düzeltme yapabileceğin süreyi de kapsamalı.'),
    language: 'sh',
    code: `# Exercise the isolated repair path used for closed-hour reconciliation
python -m unittest discover -s tests -p test_reliability.py -v
# Exercise application-level replay and checkpoint behavior
python -m unittest discover -s tests -p test_recovery.py -v`,
    links: [
      { label: t('Backfill and replay', 'Yeniden doldurma ve yeniden işleme'), href: './reliability.html' },
      { label: t('Spark checkpoint and Kafka lag', 'Spark kontrol noktası ve Kafka gecikmesi'), href: repo + 'streaming/bench/src/main/scala/StreamingBench.scala' },
    ],
  },
  {
    title: t('Exactly-once effects', 'Etkisi tam bir kez'),
    summary: t('Specify which duplicate effects the design prevents.', 'Tasarımın hangi tekrarların etkisini önlediğini belirt.'),
    body: t('Producer idempotence covers protocol retries within its scope. Retrying the same business event as a new send can create another Kafka record. Use a stable business key, reconcile conflicting payloads, and make the sink replay-safe. A checkpoint records progress. A separate sink check proves whether the expected IDs appeared exactly once after restart.',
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
      { label: t('Real Kafka and Spark recovery evidence', 'Gerçek Kafka ve Spark kurtarma kanıtı'), href: './resilience.html' },
      { label: t('Duplicate and payload conflict checks', 'Tekrar ve çelişki kontrolleri'), href: repo + 'pipeline/purchases.py' },
      { label: t('Spark Kafka integration reference', 'Spark’ın Kafka bağlantısı, resmi belge'), href: 'https://spark.apache.org/docs/4.0.1/streaming/structured-streaming-kafka-integration.html' },
    ],
  },
  {
    title: t('Cloud and warehouse design', 'Bulut ve veri ambarı tasarımı'),
    summary: t('Choose where to ingest, retain and serve events.', 'Olayları nerede alacağını, saklayacağını ve sunacağını seç.'),
    body: t('An AWS design can pair managed Kafka with S3. A GCP design can pair Pub/Sub with Cloud Storage when consumer semantics can change. Retain raw events before warehouse transformations. Snowflake can serve curated dimensions and facts, while DuckDB can independently reconcile a sampled Parquet extract. Review regional availability, egress and provider-specific recovery before committing to a topology.',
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
      { label: t('Snowflake MERGE reference', 'Snowflake MERGE, resmi belge'), href: 'https://docs.snowflake.com/en/sql-reference/sql/merge' },
      { label: t('DuckDB archive verifier', 'DuckDB arşiv denetleyicisi'), href: repo + 'pipeline/bronze_report.py' },
    ],
  },
  {
    title: t('Terraform modules and environments', 'Terraform modülleri ve ortamları'),
    summary: t('Version the same module contract across isolated environments.', 'Aynı modül sözleşmesini birbirinden ayrı ortamlarda sürümle.'),
    body: t('Define validated inputs and explicit outputs. Pin module revisions for deployed environments, restrict state access, and inspect the planned changes before apply. The public Terraform lab uses a local traffic module and exercises a disposable lifecycle. Use separate state and access boundaries for stages in a cloud design.',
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
      { label: t('Terraform root module call', 'Terraform kök modülünün çağrısı'), href: repo + 'infra/main.tf' },
      { label: t('Terraform module contract', 'Terraform modülünün sözleşmesi'), href: repo + 'infra/modules/traffic/main.tf' },
      { label: t('HashiCorp module block reference', 'HashiCorp modül bloğu, resmi belge'), href: 'https://developer.hashicorp.com/terraform/language/block/module' },
    ],
  },
  {
    title: t('CI/CD and recovery decisions', 'CI/CD ve kurtarma kararları'),
    summary: t('Tie release criteria to correctness, freshness and recovery.', 'Yayın ölçütlerini doğruluğa, tazeliğe ve kurtarmaya bağla.'),
    body: t('Run contract, infrastructure and scheduler checks before publish. Require a known schema compatibility window and a response plan for failed validation. Use a previous verified artifact for code rollback when compatible. Plan data corrections independently. Validate RTO and RPO by measuring time to restore a usable service and identifying the newest recoverable event after a drill.',
      'Yayından önce sözleşme, altyapı ve zamanlayıcı kontrollerini çalıştır. Şemanın ne kadar süre uyumlu kalacağı ve doğrulama başarısız olursa ne yapılacağı belli olsun. Uyumluysa kodu geri almak için önceki doğrulanmış paketi kullan. Veri düzeltmelerini ayrıca planla. RTO ve RPO’yu bir tatbikatla doğrula: kullanılabilir bir hizmete dönüş süresini ölç ve kurtarılabilen en yeni olayı bul.'),
    language: 'sh',
    code: `# From an authenticated checkout, inspect the latest Portfolio CI result
gh run list --workflow ci.yml --limit 1 \
  --json conclusion,headSha,status,url
# Inspect the release artifact and all required jobs through its run link`,
    links: [
      { label: t('Portfolio CI workflow', 'Portföyün CI iş akışı'), href: repo + '.github/workflows/ci.yml' },
      { label: t('Operations and service objectives', 'Operasyon ve hizmet hedefleri'), href: './operations.html' },
      { label: t('Observed recovery evidence', 'Gözlenen kurtarma kanıtı'), href: repo + 'docs/evidence/RESILIENCE-LAB.md' },
    ],
  },
  {
    title: t('Kafka partitions and Spark sizing', 'Kafka bölümleri ve Spark boyutlandırması'),
    summary: t('Tie partition progress and executor headroom to measured bottlenecks.', 'Bölümlerin ilerlemesini ve executor payını ölçülen darboğazlara bağla.'),
    body: t('Set an initial event-per-trigger cap and monitor each partition backlog. Capacity depends on payload size, transformations, shuffle and sink writes. Inspect state size, spill and peak memory before tuning executor counts. This Scala excerpt uses the lab’s local Kafka source and takes its cap from the workload contract.',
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
      { label: t('Scala Spark benchmark source', 'Scala Spark ölçümünün kaynak kodu'), href: repo + 'streaming/bench/src/main/scala/StreamingBench.scala' },
      { label: t('Compare measured partition strategies', 'Ölçülen bölüm stratejilerini karşılaştır'), href: './streaming.html' },
    ],
  },
  {
    title: t('Sizing and cost assumptions', 'Boyutlandırma ve maliyet varsayımları'),
    summary: t('Price the selected topology using independently stated units.', 'Seçtiğin yapının maliyetini her birimi ayrı belirterek hesapla.'),
    body: t('Start with average and peak events per second. Size partitions against measured service rates at your payload size and check skew. Estimate storage from daily bytes, retention, compression and copies. Account separately for broker and executor uptime, warehouse usage, storage and network transfer. Update illustrative unit rates for your region before presenting a budget.',
      'Saniyedeki ortalama ve tepe olay sayısıyla başla. Bölümleri, kendi veri boyutunda ölçülen işleme hızına göre boyutlandır ve dengesiz dağılıma bak. Depolamayı günlük bayttan, saklama süresinden, sıkıştırmadan ve kopya sayısından tahmin et. Broker ve executor çalışma süresini, ambar kullanımını, depolamayı ve ağ trafiğini ayrı ayrı hesapla. Bütçeyi sunmadan önce örnek birim ücretlerini kendi bölgene göre güncelle.'),
    language: 'python',
    code: `from math import ceil

daily_events = 10_000_000 * 60
peak_events_per_second = daily_events / 86_400 * 8
# Example rate after utilization headroom. Replace with target measurements.
effective_rate_per_partition = 1_500
print(ceil(peak_events_per_second / effective_rate_per_partition))`,
    links: [
      { label: t('Measured streaming results and sample limits', 'Ölçülen akış sonuçları ve örnek sınırları'), href: repo + 'docs/evidence/STREAMING-LAB.md' },
    ],
  },
];

export const challenges = [
  {
    question: t('The game has 10 million DAU. During a live event, one region sends half the events and the busiest Kafka partition falls behind. What should you check first?',
      'Oyunun 10 milyon DAU’su var. Canlı bir etkinlikte olayların yarısı tek bir bölgeden geliyor ve en yoğun Kafka bölümü geride kalıyor. Önce neyi kontrol edersin?'),
    options: [t('Increase the retention period.', 'Saklama süresini uzatırım.'), t('Compare per-partition arrivals, drain rates and key skew.', 'Bölümlere gelen olayları, erime hızlarını ve anahtar dağılımını karşılaştırırım.'), t('Increase warehouse compute.', 'Veri ambarının işlem gücünü artırırım.')],
    answer: 1,
    explanation: t('The bottleneck is partition-specific. Confirm the skew and test the ordering requirements before changing partition keys or adding capacity.',
      'Darboğaz tek bir bölümde. Bölüm anahtarını değiştirmeden ya da kapasite eklemeden önce dengesizliği doğrula ve sıralama ihtiyacını test et.'),
  },
  {
    question: t('An app retries a confirmed purchase with the same order ID after a timeout. The Kafka producer has idempotence enabled. What protects reported revenue?',
      'Bir uygulama, zaman aşımından sonra onaylanmış bir satın almayı aynı sipariş kimliğiyle yeniden gönderiyor. Kafka üreticisinde eşsonuçluluk (idempotence) açık. Raporlanan geliri ne korur?'),
    options: [t('Wait for the next Spark checkpoint.', 'Bir sonraki Spark kontrol noktasını beklemek.'), t('Increase the number of partitions.', 'Bölüm sayısını artırmak.'), t('Reconcile and write each stable purchase ID once in the sink.', 'Hedefte satın alma kimliklerini karşılaştırıp her birini bir kez yazmak.')],
    answer: 2,
    explanation: t('The retailer observes one purchase. An application resend can be a separate Kafka operation, so preserve the business key, detect conflicts and make the sink replay-safe.',
      'Mağaza tek bir satın alma görür. Uygulamanın yeniden gönderdiği olay ise Kafka için ayrı bir işlem olabilir. Bu yüzden iş anahtarını koru, çelişkileri bul ve hedefi tekrarlara dayanıklı yap.'),
  },
  {
    question: t('Store sales are due at 09:00 UTC. The most recent Bronze hour has no manifest. What should the reporting job do?',
      'Mağaza satışları 09:00 UTC’de raporlanmalı. En son Bronze saatinin manifest’i yok. Rapor işi ne yapmalı?'),
    options: [t('Flag the report as incomplete and reconcile the source interval before release.', 'Raporu eksik diye işaretlemeli ve yayından önce o aralığı kaynakla karşılaştırmalı.'), t('Publish the missing hour as zero.', 'Eksik saati sıfır olarak yayımlamalı.'), t('Replace the hour with yesterday’s value.', 'O saatin yerine dünkü değeri koymalı.')],
    answer: 0,
    explanation: t('An absent manifest leaves the hour unverified. The team should distinguish missing input from genuinely zero sales and announce incomplete coverage.',
      'Manifest yoksa o saat doğrulanmamıştır. Ekip, eksik girdiyi gerçekten sıfır olan satıştan ayırmalı ve kapsamın eksik olduğunu bildirmeli.'),
  },
  {
    question: t('A fraud hold needs a decision in seconds and a corrected finance report needs full history. What architecture is defensible?',
      'Dolandırıcılık kontrolü saniyeler içinde bir karar istiyor. Düzeltilmiş finans raporu ise bütün geçmişi istiyor. Hangi mimariyi savunabilirsin?'),
    options: [t('Refresh both outputs monthly.', 'İki çıktıyı da ayda bir yenilemek.'), t('Use a low-latency path for holds and a reconciled historical path for finance.', 'Kontrol için düşük gecikmeli bir yol, finans için geçmişin mutabakatını yapan ikinci bir yol.'), t('Use a separate copy of the event with a new business ID.', 'Olayın yeni bir iş kimliği taşıyan ayrı bir kopyası.')],
    answer: 1,
    explanation: t('The workloads have different freshness and correctness needs. Use stable identifiers and common business rules to reconcile outcomes across both paths.',
      'İki iş yükünün tazelik ve doğruluk ihtiyacı farklı. İki yolun sonuçlarını karşılaştırabilmek için değişmeyen kimlikler ve ortak iş kuralları kullan.'),
  },
  {
    question: t('The recovery objectives are RTO 30 minutes and RPO 5 minutes. A drill restores a usable report after 20 minutes from data that was 12 minutes behind at the failure. Which objective was met?',
      'Kurtarma hedefleri: RTO 30 dakika, RPO 5 dakika. Bir tatbikatta kullanılabilir rapor 20 dakikada geri geldi, verisi ise arıza anında 12 dakika gerideydi. Hangi hedef tuttu?'),
    options: [t('RTO and RPO.', 'RTO ve RPO.'), t('RPO only.', 'Yalnızca RPO.'), t('RTO only.', 'Yalnızca RTO.')],
    answer: 2,
    explanation: t('The service returned in 20 minutes, meeting the 30-minute RTO. The recoverable data lag was 12 minutes, above the 5-minute RPO.',
      'Hizmet 20 dakikada geri geldi, yani 30 dakikalık RTO tuttu. Kurtarılabilen veri 12 dakika gerideydi ve bu, 5 dakikalık RPO’yu aşıyor.'),
  },
  {
    question: t('A new purchase schema adds a currency field. Old records were USD by contract. How should the migration treat them?',
      'Yeni satın alma şemasına bir para birimi alanı ekleniyor. Eski kayıtlar sözleşme gereği USD idi. Geçişte onlara ne yapılmalı?'),
    options: [t('Keep v1 readable, apply the USD default and test v1 and v2 with their expected outcomes.', 'v1 okunabilir kalmalı, eksik alana USD yazılmalı, v1 ve v2 beklenen sonuçlarıyla test edilmeli.'), t('Infer currency from the current player region.', 'Para birimi, oyuncunun bugünkü bölgesinden tahmin edilmeli.'), t('Drop all old purchases when the first v2 record arrives.', 'İlk v2 kaydı gelince eski satın almaların hepsi atılmalı.')],
    answer: 0,
    explanation: t('A version-aware reader can apply the contract’s known historical default. Keep schema compatibility checks in CI and record unexpected events in a dead-letter queue.',
      'Sürümü tanıyan bir okuyucu, eski sözleşmenin bilinen para birimini yazabilir. Şema uyumluluğunu CI’da kontrol et ve beklenmeyen olayları hatalı kayıt kuyruğuna (DLQ) yaz.'),
  },
  {
    question: t('After a release, streaming lag stays at zero but the most recent event is four hours old. What is the next diagnostic step?',
      'Bir yayından sonra akışın gecikmesi sıfırda kalıyor, ama en yeni olay dört saatlik. Teşhis için sıradaki adım nedir?'),
    options: [t('Scale Spark immediately.', 'Spark’ı hemen büyütmek.'), t('Check source health and compare event-time freshness with arrival time.', 'Kaynağın sağlığına bakmak ve olayların oluş zamanını varış zamanıyla karşılaştırmak.'), t('Set the latency dashboard to green.', 'Gecikme panosunu yeşile çevirmek.')],
    answer: 1,
    explanation: t('The queue can be empty when upstream stops delivering. Compare source availability and the timestamps of the newest published records.',
      'Kaynak göndermeyi bırakınca kuyruk da boş kalır. Kaynağın erişilebilirliğini ve en yeni kayıtların zaman damgalarını karşılaştır.'),
  },
  {
    question: t('Two isolated trials show lower throughput with balanced routing. How would you defend a partition decision for launch?',
      'Ayrı ortamdaki iki denemede dengeli dağıtımın verimi daha düşük çıktı. Çıkış için bölüm kararını nasıl savunursun?'),
    options: [t('Choose balanced immediately because the broker counts look even.', 'Broker sayıları eşit göründüğü için hemen dengeliyi seçerim.'), t('Roll out the fastest trial result to production.', 'En hızlı denemenin sonucunu doğrudan üretime alırım.'), t('Collect representative tests under sustained load and compare lag, tail latency and ordering requirements.',
      'Sürekli yük altında gerçeğe yakın testler yapar, gecikmeyi, en yavaş yanıtları ve sıralama ihtiyacını karşılaştırırım.')],
    answer: 2,
    explanation: t('The existing runs measured a bounded load. The launch decision needs evidence at representative event volumes, key distributions and recovery targets.',
      'Eldeki koşular sınırlı bir yükü ölçtü. Çıkış kararı; gerçeğe yakın olay sayısı, anahtar dağılımı ve kurtarma hedefleriyle toplanmış kanıt ister.'),
  },
];
