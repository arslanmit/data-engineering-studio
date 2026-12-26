import {count, said, t, write} from './lab-words.js';

const element = id => document.getElementById(id);
const set = (id, words) => write(element(id), words);
const NONE = t('Unavailable', 'Yok');
/** The text of a number in the language of the page. Whoever writes it into the page wraps it in a function. */
const numeric = (value, unit = '') => Number.isFinite(value) ? count(value, 3) + said(unit) : said(NONE);
const RATE = t(' events/s', ' olay/sn');
const path = 'https://github.com/arslanmit/data-engineering-studio/blob/main/';
const scala = 'streaming/bench/src/main/scala/';
const selector = element('lab-case');
const stageSelector = element('trial-stage');
const state = { report: null, steps: [] };

/** The names of the columns. On a phone each number has its name beside it. */
const COLUMNS = [t('Trial', 'Deneme'), t('Events/s', 'Olay/sn'), 'P50', 'P95', 'P99', t('Samples', 'Örnek')];

function row(values, summary = false) {
  const result = document.createElement('tr');
  for (const [index, value] of values.entries()) {
    const item = document.createElement(index === 0 ? 'th' : 'td');
    if (index === 0) item.scope = 'row';
    write(item, value);
    write(item, COLUMNS[index], 'data-column');
    result.append(item);
  }
  if (summary) result.classList.add('summary');
  return result;
}

const stageNames = {
  end_to_end: t('Send to completion of Spark trigger', 'Göndermeden Spark tetiğinin bitişine kadar'),
  produce_ack: t('Producer send to Kafka acknowledgement', 'Üreticinin göndermesinden Kafka’nın onayına kadar'),
  kafka_to_batch: t('Kafka acknowledgement to batch start', 'Kafka’nın onayından partinin başlangıcına kadar'),
  batch_processing: t('Spark addBatch duration', 'Spark’ta addBatch süresi'),
};
const ROUTES = { baseline: t('Baseline', 'Dengesiz'), optimized: t('Balanced', 'Dengeli') };
const routeOf = trial => trial.route === 'baseline' ? ROUTES.baseline : ROUTES.optimized;

function showTrials() {
  const { warmups, trials } = state.report.benchmark;
  const stage = stageSelector.value;
  const order = language => trials.map(trial => routeOf(trial)[language].toLocaleLowerCase(language)).join(' → ');
  set('trial-note', t(`${warmups} warm-up runs before ${trials.length} recorded trials. Recorded order: ${order('en')}.`,
    `Kaydedilen ${trials.length} denemeden önce ${warmups} ısınma koşusu yapıldı. Kayıttaki sıra: ${order('tr')}.`));
  set('trial-caption', t(`${stageNames[stage].en} · milliseconds`, `${stageNames[stage].tr} · milisaniye`));
  const rows = trials.map((trial, index) => {
    const duration = trial.stages_ms[stage], route = routeOf(trial);
    return row([
      t(`${index + 1} · ${route.en}`, `${index + 1} · ${route.tr}`), () => numeric(trial.throughput_eps),
      ...['p50', 'p95', 'p99', 'samples'].map(key => () => numeric(duration[key])),
    ]);
  });
  element('trial-rows').replaceChildren(...rows);
}

const code = {
  kafka: 'KafkaLab.scala',
  spark: 'CrashLab.scala',
  'event-time': 'CrashLab.scala',
  schema: 'KafkaLab.scala',
  benchmark: 'StreamingBench.scala',
  failover: null,
};

function kafkaCase(report) {
  const { rebalance, idempotence } = report.kafka;
  const members = rebalance.member_counts.join(' → ');
  const assignments = rebalance.partition_counts.map(counts => t(counts.join(' and '), counts.join(' ve ')));
  return {
    title: t('Consumer membership and producer delivery', 'Tüketici grubu ve üreticinin teslimatı'),
    description: t('Observe partition ownership as a Kafka group gains and loses a member. Compare protocol idempotence with business event identity.',
      'Bir üye Kafka grubuna girip çıkarken bölümlerin kime geçtiğini izle. Protokolün eşsonuçluluğunu (idempotence) iş olayının kimliğiyle karşılaştır.'),
    steps: [
      [t('Start', 'Başlangıç'), t(`One member received ${assignments[0].en} partitions.`, `Tek üye ${assignments[0].tr} bölüm aldı.`)],
      [t('Join', 'Katılma'), t(`After a second consumer joined, member partition counts were ${assignments[1].en}.`,
        `İkinci tüketici katılınca üyelere düşen bölüm sayısı ${assignments[1].tr} oldu.`)],
      [t('Leave', 'Ayrılma'), t(`After the second consumer left, the remaining member received ${assignments[2].en} partitions.`,
        `İkinci tüketici ayrılınca kalan üye ${assignments[2].tr} bölüm aldı.`)],
      [t('Reconcile', 'Mutabakat'), t(`The group processed ${rebalance.events} events with ${rebalance.missing} missing and ${rebalance.duplicates} duplicate records. Final group lag was ${rebalance.group_lag_after}.`,
        `Grup ${rebalance.events} olay işledi. ${rebalance.missing} kayıt eksik, ${rebalance.duplicates} kayıt tekrar. Grubun son gecikmesi ${rebalance.group_lag_after}.`)],
      [t('Check identity', 'Kimlik kontrolü'), t(`A producer with idempotence enabled stored ${idempotence.physical_records} Kafka records. The payloads contained ${idempotence.unique_event_ids} unique event IDs because the application repeated a send.`,
        `Eşsonuçluluğu açık olan bir üretici Kafka’ya ${idempotence.physical_records} kayıt yazdı. Bunlarda ${idempotence.unique_event_ids} farklı olay kimliği var, çünkü uygulama bir gönderimi yineledi.`)],
    ],
    metrics: [
      [t('Group members', 'Gruptaki üye'), members], [t('Final lag', 'Son gecikme'), rebalance.group_lag_after],
      [t('Producer idempotence', 'Üreticinin eşsonuçluluğu'), idempotence.enabled ? t('Enabled', 'Açık') : t('Disabled', 'Kapalı')],
      [t('Broker sequence', 'Broker’daki sıra numarası'), idempotence.broker_last_sequence], [t('Logical duplicate events', 'Mantıksal tekrar'), idempotence.application_duplicates],
      [t('Observed client retries', 'Görülen yeniden deneme'), idempotence.retries_observed ?? NONE],
    ],
    question: t('When a second consumer joins, what proves a rebalance happened? Which duplicate can still reach the sink?',
      'İkinci bir tüketici katılınca bölümlerin yeniden dağıtıldığını (rebalance) ne kanıtlar? Hangi tekrar yine de hedefe ulaşabilir?'),
    answer: t('Inspect the assignments before and after membership changes. Producer idempotence deduplicates protocol retries for the producer session. An application issuing separate send requests with the same event ID can write both records, so a sink may still need an identity check.',
      'Üyelik değişmeden önceki ve sonraki atamalara bak. Üreticinin eşsonuçluluğu, kendi oturumundaki protokol tekrarlarını ayıklar. Uygulama aynı olay kimliğiyle iki ayrı gönderim yaparsa iki kayıt da yazılabilir. Bu yüzden hedefin de kimliğe bakması gerekebilir.'),
  };
}

function sparkCase(report) {
  const run = report.spark.crash;
  return {
    title: t('Abrupt termination and checkpoint recovery', 'Ani durdurma ve kontrol noktasından kurtarma'),
    description: t('A driver processes a synthetic file stream, receives a kill signal, and restarts from the same checkpoint.',
      'Spark’ı yöneten süreç (driver) uydurma bir dosya akışını işler, durdurma sinyali alır ve aynı kontrol noktasından yeniden başlar.'),
    steps: [
      [t('Write checkpoint', 'Kontrol noktasını yaz'), t(`${run.first_committed} events reached the sink before termination.`, `Durdurmadan önce hedefe ${run.first_committed} olay ulaştı.`)],
      [t('Kill the driver', 'Süreci durdur'), t(`The lab sent ${run.signal} and recorded exit status ${run.exit_code}.`, `Laboratuvar ${run.signal} gönderdi ve ${run.exit_code} çıkış kodunu kaydetti.`)],
      [t('Restart', 'Yeniden başlat'), t(`Persistent query ID preserved: ${run.same_query_id ? 'yes' : 'no'}. Execution run ID changed: ${run.changed_run_id ? 'yes' : 'no'}.`,
        `Kalıcı sorgu kimliği korundu mu: ${run.same_query_id ? 'evet' : 'hayır'}. Koşu kimliği değişti mi: ${run.changed_run_id ? 'evet' : 'hayır'}.`)],
      [t('Compare IDs', 'Kimlikleri karşılaştır'), t(`The recovered sink contained ${run.after_restart_committed} records. Reconciliation found ${run.missing_ids} missing and ${run.duplicate_ids} duplicated IDs.`,
        `Kurtarılan hedefte ${run.after_restart_committed} kayıt var. Mutabakat ${run.missing_ids} eksik ve ${run.duplicate_ids} tekrar eden kimlik buldu.`)],
    ],
    metrics: [
      [t('Exit status', 'Çıkış kodu'), `${run.signal} · ${run.exit_code}`], [t('Recovery time', 'Kurtarma süresi'), () => numeric(run.recovery_ms, ' ms')],
      [t('Committed before kill', 'Durdurmadan önce commit edilen'), run.first_committed], [t('Cumulative after restart', 'Yeniden başladıktan sonra toplam'), run.after_restart_committed],
      [t('Missing IDs', 'Eksik kimlik'), run.missing_ids], [t('Duplicate IDs', 'Tekrar eden kimlik'), run.duplicate_ids],
    ],
    question: t('What shows the new Spark process used the previous query checkpoint?', 'Yeni Spark sürecinin önceki sorgunun kontrol noktasını kullandığını ne gösterir?'),
    answer: t('The persistent query ID survives the restart, the execution run ID changes, and an independent sink reconciliation proves the expected records arrived exactly once in this fixture.',
      'Kalıcı sorgu kimliği yeniden başlayınca aynı kalır, koşu kimliği ise değişir. Hedefteki bağımsız mutabakat da bu testte beklenen kayıtların tam bir kez ulaştığını kanıtlar.'),
  };
}

function eventTimeCase(report) {
  const run = report.spark.watermark;
  return {
    title: t('Event time, watermarks and late records', 'Olay zamanı, filigran ve geç kayıtlar'),
    description: t('The Spark windowed query advances its event-time watermark before the lab sends late events.',
      'Pencerelerle sayan Spark sorgusu, laboratuvar geç olayları göndermeden önce filigranını (watermark) ilerletir.'),
    steps: [
      [t('Advance watermark', 'Filigranı ilerlet'), t(`With an event-time delay of ${run.delay_seconds} seconds, the reported watermark before late input was ${run.watermark_before_late}.`,
        `Filigran en yeni olayın ${run.delay_seconds} saniye gerisinden gelir. Geç girdiden önce bildirilen değeri: ${run.watermark_before_late}.`)],
      [t('Submit late records', 'Geç kayıtları gönder'), t(`An existing window accepted ${run.accepted_late} late event. A closed window dropped ${run.dropped_late} late event.`,
        `Açık bir pencere ${run.accepted_late} geç olayı kabul etti. Kapanmış bir pencere ${run.dropped_late} geç olayı düşürdü.`)],
      [t('Finalise windows', 'Pencereleri kapat'), t(`The checked window counted ${run.finalized_event_count} events. Spark reported ${run.rejected_late_count} record dropped by the watermark.`,
        `Kontrol edilen pencere ${run.finalized_event_count} olay saydı. Spark, filigran yüzünden ${run.rejected_late_count} kaydın düştüğünü bildirdi.`)],
    ],
    metrics: [
      [t('Watermark delay', 'Filigranın payı'), () => numeric(run.delay_seconds, t(' s', ' sn'))], [t('Accepted late events', 'Kabul edilen geç olay'), run.accepted_late],
      [t('Dropped late events', 'Düşen geç olay'), run.dropped_late], [t('Finalised event count', 'Kesinleşen olay sayısı'), run.finalized_event_count],
    ],
    question: t('What distinguishes an out-of-order event that still updates an open window from one dropped by Spark?',
      'Sırasız gelip açık bir pencereyi hâlâ güncelleyen olay, Spark’ın düşürdüğü olaydan nasıl ayrılır?'),
    answer: t('Compare the window with the watermark in effect when the micro-batch starts. In this fixture, subsequent data advances the watermark and closes the earlier window. The report checks both the finalized count and the dropped-row metric.',
      'Pencereyi, mikro parti başladığında geçerli olan filigranla karşılaştır. Bu testte sonradan gelen veri filigranı ilerletir ve önceki pencereyi kapatır. Rapor hem kesinleşen sayıya hem de düşen satırların ölçümüne bakar.'),
  };
}

function schemaCase(report) {
  const run = report.kafka.schema;
  return {
    title: t('Schema compatibility and dead-letter routing', 'Şema uyumluluğu ve hatalı kayıtların yolu'),
    description: t('The validator reads two compatible event versions and routes rejected records to a Kafka dead-letter topic.',
      'Doğrulayıcı birbiriyle uyumlu iki olay sürümünü okur. Reddettiği kayıtları ayrı bir Kafka topic’ine, hatalı kayıt kuyruğuna (DLQ) yollar.'),
    steps: [
      [t('Read v1', 'v1’i oku'), t(`The validator accepted ${run.accepted_v1} record and supplied ${run.v1_default_currency} as the default currency.`,
        `Doğrulayıcı ${run.accepted_v1} kaydı kabul etti ve eksik para birimi yerine ${run.v1_default_currency} yazdı.`)],
      [t('Read v2', 'v2’yi oku'), t(`The validator accepted ${run.accepted_v2} record and preserved the provided currency, ${run.v2_currency}.`,
        `Doğrulayıcı ${run.accepted_v2} kaydı kabul etti ve gelen para birimini korudu: ${run.v2_currency}.`)],
      [t('Read dead letters', 'Hatalı kayıtları oku'), t(`The Kafka DLQ contained ${run.dlq_records} records. Observed reason codes were ${run.dlq_reasons.join(', ')}.`,
        `Kafka’daki DLQ’da ${run.dlq_records} kayıt vardı. Görülen neden kodları: ${run.dlq_reasons.join(', ')}.`)],
    ],
    metrics: [
      [t('Accepted v1', 'Kabul edilen v1'), run.accepted_v1], [t('Accepted v2', 'Kabul edilen v2'), run.accepted_v2], [t('DLQ records', 'DLQ’daki kayıt'), run.dlq_records],
      [t('DLQ reason codes', 'DLQ neden kodları'), run.dlq_reasons.join(' · ')],
    ],
    question: t('How does the pipeline keep an older producer working and leave rejected records available for investigation?',
      'Veri hattı eski bir üreticinin çalışmasını nasıl sürdürür ve reddedilen kayıtları nasıl incelemeye açık tutar?'),
    answer: t('Version 1 receives a defined default for its missing field. Version 2 carries the field explicitly. Rejected Kafka records enter a separate topic with reason codes that support diagnosis.',
      'Sürüm 1, eksik alanı için önceden tanımlanmış bir değer alır. Sürüm 2 bu alanı kendisi taşır. Reddedilen Kafka kayıtları, teşhise yardım eden neden kodlarıyla ayrı bir topic’e gider.'),
  };
}

function benchmarkCase(report) {
  const { trials, warmups } = report.benchmark;
  return {
    title: t('Repeat both Kafka partition routes', 'İki dağıtımı da tekrar ölç'),
    description: t('The benchmark warms the JVM and alternates the recorded order across routing strategies. The table shows each measured trial.',
      'Ölçüm önce JVM’i ısıtır, sonra iki dağıtım stratejisini değişen bir sırayla kaydeder. Tablo ölçülen her denemeyi gösterir.'),
    steps: [
      [t('Warm up', 'Isınma'), t(`${warmups} warm-up runs precede the recorded trials.`, `Kaydedilen denemelerden önce ${warmups} ısınma koşusu yapılır.`)],
      ...trials.map((trial, index) => [
        t(`Trial ${index + 1} · ${routeOf(trial).en}`, `Deneme ${index + 1} · ${routeOf(trial).tr}`),
        () => t(`Partition counts were ${trial.partition_counts.join(' / ')}. The Spark backlog fell from ${trial.peak_stream_lag} to ${trial.final_stream_lag}. Restart throughput was ${numeric(trial.throughput_eps, RATE)}.`,
          `Bölümlerdeki olay sayısı ${trial.partition_counts.join(' / ')}. Spark’ın kuyruğu ${trial.peak_stream_lag} olaydan ${trial.final_stream_lag} olaya indi. Yeniden başladıktan sonraki verim ${numeric(trial.throughput_eps, RATE)}.`),
      ]),
    ],
    metrics: [
      [t('Warm-up runs', 'Isınma koşusu'), warmups], [t('Measured trials', 'Ölçülen deneme'), trials.length],
      [t('Events per trial', 'Deneme başına olay'), trials[0].events], [t('Total missing IDs', 'Toplam eksik kimlik'), trials.reduce((sum, trial) => sum + trial.recovery.missing, 0)],
      [t('Total duplicate IDs', 'Toplam tekrar eden kimlik'), trials.reduce((sum, trial) => sum + trial.recovery.duplicates, 0)],
    ],
    question: t('Do these trials establish that balanced routing is always faster?', 'Bu denemeler dengeli dağıtımın her zaman daha hızlı olduğunu kanıtlar mı?'),
    answer: t('Compare the spread across trials, the run order, and each timing stage. These measurements characterize a bounded workload on the isolated runner. A production decision requires evidence across representative loads and infrastructure.',
      'Denemeler arasındaki farka, koşuların sırasına ve her aşamanın süresine bak. Bu ölçümler ayrı bir ortamdaki sınırlı bir iş yükünü anlatır. Üretim kararı için gerçeğe yakın yüklerden ve altyapıdan toplanmış kanıt gerekir.'),
  };
}

const FAILOVER = t('Kafka broker failover', 'Kafka’da liderin değişmesi (failover)');

function failoverCase(report) {
  const run = report.failover;
  if (!run) return {
    title: FAILOVER,
    description: t('This capture does not include verified broker failover evidence.', 'Bu kayıtta liderin değiştiğini gösteren doğrulanmış bir kanıt yok.'),
    metrics: [], steps: [],
    question: t('Which checks would establish that a replica became leader and the broker kept serving the partition?', 'Bir kopyanın lider olduğunu ve bölümün okunmaya devam ettiğini hangi kontroller gösterir?'),
    answer: t('Record the original leader, stop that test broker, observe the elected leader, and verify both the original and subsequent record from the surviving brokers.',
      'İlk lideri kaydet, o test broker’ını durdur ve seçilen yeni lidere bak. Hem önceki hem sonraki kaydı ayakta kalan broker’lardan okuyup doğrula.'),
  };
  return {
    title: FAILOVER,
    description: t('The lab stops the leader of a replicated Kafka partition and verifies the next leader and both records.',
      'Laboratuvar, kopyaları olan bir Kafka bölümünün liderini durdurur. Sonra yeni lideri ve iki kaydı doğrular.'),
    steps: [
      [t('Identify leader', 'Lideri bul'), t(`Broker ${run.leader_before} led a partition configured with ${run.replicas} replicas.`, `${run.replicas} kopyası olan bölümün lideri Broker ${run.leader_before} idi.`)],
      [t('Stop leader', 'Lideri durdur'), t(`Broker ${run.leader_after} became leader after the isolated test stopped the original broker.`,
        `Ayrı ortamdaki test ilk broker’ı durdurunca Broker ${run.leader_after} lider oldu.`)],
      [t('Read records', 'Kayıtları oku'), t(`The surviving brokers served ${run.verified_messages} verified messages.`, `Ayakta kalan broker’lardan ${run.verified_messages} mesaj okundu ve doğrulandı.`)],
    ],
    metrics: [
      [t('Leader before', 'Önceki lider'), run.leader_before], [t('Leader after', 'Sonraki lider'), run.leader_after],
      [t('Replicas', 'Kopya'), run.replicas], [t('Verified messages', 'Doğrulanan mesaj'), run.verified_messages],
    ],
    question: t('What evidence distinguishes a successful leader election from a successful data-path recovery?',
      'Başarılı bir lider seçimini, veri yolunun gerçekten kurtulmasından hangi kanıt ayırır?'),
    answer: t('A different elected leader proves the leadership change. Reading the original record and an acknowledged post-failover write exercises the data path.',
      'Başka bir liderin seçilmesi yalnızca liderliğin değiştiğini kanıtlar. Veri yolunu sınamak için ilk kaydı ve değişimden sonra onaylanan yazmayı okumak gerekir.'),
  };
}

const chapters = {
  kafka: kafkaCase, spark: sparkCase, 'event-time': eventTimeCase,
  schema: schemaCase, benchmark: benchmarkCase, failover: failoverCase,
};

function showStep(index) {
  set('checkpoint', state.steps[index]?.[1] ?? '');
  for (const button of element('case-timeline').querySelectorAll('button')) {
    if (Number(button.dataset.index) === index) button.setAttribute('aria-current', 'step');
    else button.removeAttribute('aria-current');
  }
}

function showChapter() {
  const key = selector.value;
  const chapter = chapters[key](state.report);
  set('case-title', chapter.title);
  set('case-description', chapter.description);
  set('interview-question', chapter.question);
  set('reasoning', chapter.answer);
  set('case-excerpt', excerpts[key] ?? '');
  element('case-source').href = path + (code[key] ? scala + code[key] : 'streaming/resilience.sh');
  element('interview-answer').open = false;
  element('case-code').open = false;
  element('case-metrics').replaceChildren(...chapter.metrics.map(([label, value]) => {
    const pair = document.createElement('div');
    const term = document.createElement('dt');
    const data = document.createElement('dd');
    write(term, label);
    write(data, value ?? NONE);
    pair.classList.toggle('long', String(value).length > 20 && typeof value === 'string');
    pair.append(term, data);
    return pair;
  }));
  state.steps = chapter.steps;
  element('case-timeline').replaceChildren(...chapter.steps.map(([label], index) => {
    const item = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.index = index;
    write(button, label);
    button.addEventListener('click', () => showStep(index));
    item.append(button);
    return item;
  }));
  showStep(0);
  element('benchmark-trials').hidden = key !== 'benchmark';
  if (key === 'benchmark') showTrials();
}

async function loadEvidence() {
  try {
    const response = await fetch('./resilience.json');
    if (!response.ok) throw new Error('Evidence unavailable');
    const report = await response.json();
    if (report.source !== 'measured' || !Number.isFinite(Date.parse(report.captured_at))
        || !report.failover || !report.spark?.crash || !report.spark?.watermark || !report.kafka?.rebalance
        || !report.kafka?.idempotence || !report.kafka?.schema || report.benchmark?.trials?.length !== 4) {
      throw new Error('Invalid measured evidence');
    }
    state.report = report;
    showChapter();
    element('case-result').hidden = false;
    element('raw-evidence').hidden = false;
    selector.disabled = false;
    const captured = new Date(report.captured_at).toISOString();
    set('evidence-status', t(`Measured on an isolated runner · ${captured} · Synthetic inputs`, `Ayrı bir ortamda ölçüldü · ${captured} · Uydurma girdiler`));
  } catch {
    selector.disabled = true;
    element('case-result').hidden = true;
    set('evidence-status', t('Recorded evidence is unavailable. The lab source remains available below.', 'Kaydedilen kanıta ulaşılamıyor. Laboratuvarın kaynak kodunu aşağıda bulabilirsin.'));
  }
}

// Excerpts match the implementation linked in each chapter.
const excerpts = {
  "kafka": "val groupState = admin.describeConsumerGroups(Collections.singleton(group)).all().get(20, SECONDS).get(group)\n      require(groupState.state() == ConsumerGroupState.STABLE && groupState.members().size() == members.size,\n        \"Broker reported an unexpected group assignment\")\n      val counts = groupState.members().asScala.toVector.map(_.assignment().topicPartitions().size()).sorted\n      require(counts == (if (members.size == 2) Vector(1, 2) else Vector(3)), \"Invalid partition distribution\")\n      memberCounts += groupState.members().size()\n      partitionCounts += counts\n\nUsing.resource(new KafkaProducer(producerConfig, new StringSerializer, new StringSerializer)) { producer =>\n      val ids = Seq(\"payment-a\", \"payment-b\", \"payment-b\", \"payment-c\")\n      val writes = ids.map(id => send(producer, topic, 0, id, id))\n      require(writes.map(_.offset()) == (0L until 4L), \"Unexpected producer offsets\")\n      val partition = new TopicPartition(topic, 0)\n      val states = admin.describeProducers(Collections.singleton(partition))\n        .partitionResult(partition).get(20, SECONDS).activeProducers().asScala.toVector\n      require(states.size == 1 && states.head.producerId() >= 0 && states.head.lastSequence() == 3,\n        \"Broker did not track the idempotent producer sequence\")",
  "spark": "val before = withChild(root, \"before\") { process =>\n      val evidence = awaitMarker(process, root.resolve(\"before.json\"))\n      require(process.isAlive && Files.isRegularFile(root.resolve(\"checkpoint/commits/0\")),\n        \"Initial Spark query must be active with its first durable commit\")\n      process.destroyForcibly()\n      require(process.waitFor(10, SECONDS) && process.exitValue() == 137,\n        \"Spark driver did not terminate with SIGKILL\")\n      evidence\n    }\n    writeIds(root, \"second.json\", InitialCount until TotalCount)\n    val resumeStarted = System.nanoTime()\n    val after = withChild(root, \"after\") { process =>\n      val evidence = awaitMarker(process, root.resolve(\"after.json\"))\n      require(process.waitFor(20, SECONDS) && process.exitValue() == 0, \"Spark restart failed\")\n      evidence\n    }",
  "event-time": "val windows = spark.readStream.schema(\"event_time TIMESTAMP\").json(input.toString)\n      .withWatermark(\"event_time\", \"10 seconds\")\n      .groupBy(window(col(\"event_time\"), \"10 seconds\"))\n      .count()",
  "schema": "decoded match {\n        case Right(value) => accepted += value\n        case Left(reason) =>\n          val envelope = Json.createObjectNode()\n          envelope.put(\"reason\", reason)\n          envelope.put(\"source_topic\", source)\n          envelope.put(\"source_partition\", record.partition())\n          envelope.put(\"source_offset\", record.offset())\n          envelope.put(\"original_payload\", record.value())\n          val encoded = Json.writeValueAsString(envelope)\n          send(producer, target, 0, record.key(), encoded)\n          rejected += encoded\n      }",
  "benchmark": "val trials = report.putArray(\"trials\")\n            val order = Seq(\"baseline\", \"optimized\", \"baseline\", \"optimized\", \"optimized\", \"baseline\")\n            order.zipWithIndex.foreach { case (route, index) =>\n              val result = runCase(admin, spark, workspace, events, cap, s\"$route-$index\",\n                id => if (route == \"baseline\") 0 else id % Partitions)\n              result.put(\"route\", route)\n              if (index >= 2) trials.add(result)\n            }\n            report.put(\"warmups\", 2)",
  "failover": "before=$(leader)\n[[ $before =~ ^[123]$ ]]\nprintf 'before\\n' | kafka console-producer --topic \"$topic\" --sync --producer-property acks=all\nclient=$((before%3+1))\ndocker kill \"${nodes[$before]}\"\nfor i in {1..15}; do\n  after=$(leader || true)\n  if [[ $after =~ ^[123]$ && $before != \"$after\" ]]; then break; fi\n  sleep 2\ndone\n[[ $after =~ ^[123]$ && $before != \"$after\" ]]\nprintf 'after\\n' | kafka console-producer --topic \"$topic\" --sync --producer-property acks=all\nmessages=$(kafka console-consumer --topic \"$topic\" --partition 0 --offset earliest --max-messages 2 --timeout-ms 20000)\n[[ $messages == $'before\\nafter' ]]"
};

if (location.pathname.endsWith('/resilience')) element('streaming-link').href = './streaming';
selector.addEventListener('change', showChapter);
stageSelector.addEventListener('change', showTrials);
loadEvidence();
