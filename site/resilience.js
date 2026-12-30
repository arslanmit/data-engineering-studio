import {count, glue, said, t, write} from './lab-words.js';

const element = id => document.getElementById(id);
const set = (id, words) => write(element(id), words);
const NONE = t('Unavailable', 'Kein Wert', 'Yok');
/** The text of a number in the language of the page. Whoever writes it into the page wraps it in a function. */
const numeric = (value, unit = '') => Number.isFinite(value) ? count(value, 3) + said(unit) : said(NONE);
const RATE = t(' events/s', ' Events/s', ' olay/sn');
const path = 'https://github.com/arslanmit/data-engineering-studio/blob/main/';
const scala = 'streaming/bench/src/main/scala/';
const selector = element('lab-case');
const stageSelector = element('trial-stage');
const state = { report: null, steps: [] };

/** The names of the columns. On a phone each number has its name beside it. */
const COLUMNS = [t('Trial', 'Versuch', 'Deneme'), t('Events/s', 'Events/s', 'Olay/sn'), 'P50', 'P95', 'P99', t('Samples', 'Messwerte', 'Örnek')];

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
  end_to_end: t('Send to completion of Spark trigger', 'Vom Senden bis zum Ende des Spark-Triggers', 'Göndermeden Spark tetiğinin bitişine kadar'),
  produce_ack: t('Producer send to Kafka acknowledgement', 'Vom Senden des Producers bis zur Bestätigung von Kafka', 'Üreticinin göndermesinden Kafka’nın onayına kadar'),
  kafka_to_batch: t('Kafka acknowledgement to batch start', 'Von der Bestätigung durch Kafka bis zum Start des Batches', 'Kafka’nın onayından partinin başlangıcına kadar'),
  batch_processing: t('Spark addBatch duration', 'Dauer von addBatch in Spark', 'Spark’ta addBatch süresi'),
};
const ROUTES = { baseline: t('Baseline', 'Ungleich', 'Dengesiz'), optimized: t('Balanced', 'Gleichmäßig', 'Dengeli') };
const routeOf = trial => trial.route === 'baseline' ? ROUTES.baseline : ROUTES.optimized;

function showTrials() {
  const { warmups, trials } = state.report.benchmark;
  const stage = stageSelector.value;
  const order = language => trials.map(trial => routeOf(trial)[language].toLocaleLowerCase(language)).join(' → ');
  set('trial-note', t(`${warmups} warm-up runs before ${trials.length} recorded trials. Recorded order: ${order('en')}.`,
    `${warmups} ${warmups === 1 ? 'Aufwärmlauf' : 'Aufwärmläufe'} vor ${trials.length} aufgezeichneten Versuchen. Reihenfolge der Aufzeichnung: ${order('de')}.`,
    `Kaydedilen ${trials.length} denemeden önce ${warmups} ısınma koşusu yapıldı. Kayıttaki sıra: ${order('tr')}.`));
  set('trial-caption', glue(stageNames[stage], t(' · milliseconds', ' · Millisekunden', ' · milisaniye')));
  const rows = trials.map((trial, index) => {
    const duration = trial.stages_ms[stage], route = routeOf(trial);
    return row([
      glue(`${index + 1} · `, route), () => numeric(trial.throughput_eps),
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
  const assignments = rebalance.partition_counts.map(counts => t(counts.join(' and '), counts.join(' und '), counts.join(' ve ')));
  return {
    title: t('Consumer membership and producer delivery', 'Mitglieder der Gruppe und Zustellung des Producers', 'Tüketici grubu ve üreticinin teslimatı'),
    description: t('Observe partition ownership as a Kafka group gains and loses a member. Compare protocol idempotence with business event identity.',
      'Beobachte, wem die Partitionen gehören, wenn ein Mitglied in die Kafka-Gruppe kommt und wieder geht. Vergleiche die Idempotenz des Protokolls mit der ID des fachlichen Events.',
      'Bir üye Kafka grubuna girip çıkarken bölümlerin kime geçtiğini izle. Protokolün eşsonuçluluğunu (idempotence) iş olayının kimliğiyle karşılaştır.'),
    steps: [
      [t('Start', 'Start', 'Başlangıç'), t(`One member received ${assignments[0].en} partitions.`, `Das einzige Mitglied bekam ${assignments[0].de} Partitionen.`, `Tek üye ${assignments[0].tr} bölüm aldı.`)],
      [t('Join', 'Beitritt', 'Katılma'), t(`After a second consumer joined, member partition counts were ${assignments[1].en}.`,
        `Nachdem ein zweiter Consumer dazukam, verteilten sich die Partitionen so auf die beiden Mitglieder: ${assignments[1].de}.`,
        `İkinci tüketici katılınca üyelere düşen bölüm sayısı ${assignments[1].tr} oldu.`)],
      [t('Leave', 'Austritt', 'Ayrılma'), t(`After the second consumer left, the remaining member received ${assignments[2].en} partitions.`,
        `Nachdem der zweite Consumer gegangen war, bekam das verbliebene Mitglied ${assignments[2].de} Partitionen.`,
        `İkinci tüketici ayrılınca kalan üye ${assignments[2].tr} bölüm aldı.`)],
      [t('Reconcile', 'Abgleich', 'Mutabakat'), t(`The group processed ${rebalance.events} events with ${rebalance.missing} missing and ${rebalance.duplicates} duplicate records. Final group lag was ${rebalance.group_lag_after}.`,
        `Die Gruppe hat ${rebalance.events} Events verarbeitet. Fehlende Datensätze: ${rebalance.missing}, doppelte: ${rebalance.duplicates}. Rückstand der Gruppe am Ende: ${rebalance.group_lag_after}.`,
        `Grup ${rebalance.events} olay işledi. ${rebalance.missing} kayıt eksik, ${rebalance.duplicates} kayıt tekrar. Grubun son gecikmesi ${rebalance.group_lag_after}.`)],
      [t('Check identity', 'IDs prüfen', 'Kimlik kontrolü'), t(`A producer with idempotence enabled stored ${idempotence.physical_records} Kafka records. The payloads contained ${idempotence.unique_event_ids} unique event IDs because the application repeated a send.`,
        `Ein Producer mit eingeschalteter Idempotenz schrieb ${idempotence.physical_records} Datensätze nach Kafka. Darin stecken nur ${idempotence.unique_event_ids} verschiedene Event-IDs, weil die Anwendung eine Nachricht noch einmal geschickt hat.`,
        `Eşsonuçluluğu açık olan bir üretici Kafka’ya ${idempotence.physical_records} kayıt yazdı. Bunlarda ${idempotence.unique_event_ids} farklı olay kimliği var, çünkü uygulama bir gönderimi yineledi.`)],
    ],
    metrics: [
      [t('Group members', 'Mitglieder', 'Gruptaki üye'), members], [t('Final lag', 'Rückstand am Ende', 'Son gecikme'), rebalance.group_lag_after],
      [t('Producer idempotence', 'Idempotenz im Producer', 'Üreticinin eşsonuçluluğu'), idempotence.enabled ? t('Enabled', 'Ein', 'Açık') : t('Disabled', 'Aus', 'Kapalı')],
      [t('Broker sequence', 'Letzte Sequenz\u00adnummer', 'Broker’daki sıra numarası'), idempotence.broker_last_sequence], [t('Logical duplicate events', 'Fachliche Duplikate', 'Mantıksal tekrar'), idempotence.application_duplicates],
      [t('Observed client retries', 'Retries im Client', 'Görülen yeniden deneme'), idempotence.retries_observed ?? NONE],
    ],
    question: t('When a second consumer joins, what proves a rebalance happened? Which duplicate can still reach the sink?',
      'Ein zweiter Consumer kommt dazu. Was beweist, dass die Partitionen neu verteilt wurden (Rebalance)? Und welches Duplikat kann trotzdem im Ziel landen?',
      'İkinci bir tüketici katılınca bölümlerin yeniden dağıtıldığını (rebalance) ne kanıtlar? Hangi tekrar yine de hedefe ulaşabilir?'),
    answer: t('Inspect the assignments before and after membership changes. Producer idempotence deduplicates protocol retries for the producer session. An application issuing separate send requests with the same event ID can write both records, so a sink may still need an identity check.',
      'Vergleiche die Zuteilung vor und nach dem Wechsel der Mitglieder. Die Idempotenz des Producers verhindert Duplikate durch Wiederholungen auf Protokollebene, aber nur innerhalb seiner Sitzung. Schickt eine Anwendung zwei getrennte Nachrichten mit derselben Event-ID, können beide geschrieben werden. Deshalb muss das Ziel die ID vielleicht trotzdem prüfen.',
      'Üyelik değişmeden önceki ve sonraki atamalara bak. Üreticinin eşsonuçluluğu, kendi oturumundaki protokol tekrarlarını ayıklar. Uygulama aynı olay kimliğiyle iki ayrı gönderim yaparsa iki kayıt da yazılabilir. Bu yüzden hedefin de kimliğe bakması gerekebilir.'),
  };
}

function sparkCase(report) {
  const run = report.spark.crash;
  return {
    title: t('Abrupt termination and checkpoint recovery', 'Harter Stopp und Wiederherstellung vom Checkpoint', 'Ani durdurma ve kontrol noktasından kurtarma'),
    description: t('A driver processes a synthetic file stream, receives a kill signal, and restarts from the same checkpoint.',
      'Ein Driver verarbeitet einen synthetischen Dateistream, bekommt ein Kill-Signal und startet mit demselben Checkpoint neu.',
      'Spark’ı yöneten süreç (driver) uydurma bir dosya akışını işler, durdurma sinyali alır ve aynı kontrol noktasından yeniden başlar.'),
    steps: [
      [t('Write checkpoint', 'Checkpoint schreiben', 'Kontrol noktasını yaz'), t(`${run.first_committed} events reached the sink before termination.`, `Vor dem Stopp kamen ${run.first_committed} Events im Ziel an.`, `Durdurmadan önce hedefe ${run.first_committed} olay ulaştı.`)],
      [t('Kill the driver', 'Driver hart stoppen', 'Süreci durdur'), t(`The lab sent ${run.signal} and recorded exit status ${run.exit_code}.`, `Das Labor schickte ${run.signal} und hielt den Exit-Code ${run.exit_code} fest.`, `Laboratuvar ${run.signal} gönderdi ve ${run.exit_code} çıkış kodunu kaydetti.`)],
      [t('Restart', 'Neustart', 'Yeniden başlat'), t(`Persistent query ID preserved: ${run.same_query_id ? 'yes' : 'no'}. Execution run ID changed: ${run.changed_run_id ? 'yes' : 'no'}.`,
        `Dauerhafte Query-ID erhalten: ${run.same_query_id ? 'ja' : 'nein'}. Run-ID der Ausführung geändert: ${run.changed_run_id ? 'ja' : 'nein'}.`,
        `Kalıcı sorgu kimliği korundu mu: ${run.same_query_id ? 'evet' : 'hayır'}. Koşu kimliği değişti mi: ${run.changed_run_id ? 'evet' : 'hayır'}.`)],
      [t('Compare IDs', 'IDs vergleichen', 'Kimlikleri karşılaştır'), t(`The recovered sink contained ${run.after_restart_committed} records. Reconciliation found ${run.missing_ids} missing and ${run.duplicate_ids} duplicated IDs.`,
        `Nach der Wiederherstellung enthielt das Ziel ${run.after_restart_committed} Datensätze. Der Abgleich ergab: fehlende IDs ${run.missing_ids}, doppelte IDs ${run.duplicate_ids}.`,
        `Kurtarılan hedefte ${run.after_restart_committed} kayıt var. Mutabakat ${run.missing_ids} eksik ve ${run.duplicate_ids} tekrar eden kimlik buldu.`)],
    ],
    metrics: [
      [t('Exit status', 'Exit-Code', 'Çıkış kodu'), `${run.signal} · ${run.exit_code}`], [t('Recovery time', 'Dauer der Wieder\u00adherstellung', 'Kurtarma süresi'), () => numeric(run.recovery_ms, ' ms')],
      [t('Committed before kill', 'Vor dem Stopp committet', 'Durdurmadan önce commit edilen'), run.first_committed], [t('Cumulative after restart', 'Nach dem Neustart insgesamt', 'Yeniden başladıktan sonra toplam'), run.after_restart_committed],
      [t('Missing IDs', 'Fehlende IDs', 'Eksik kimlik'), run.missing_ids], [t('Duplicate IDs', 'Doppelte IDs', 'Tekrar eden kimlik'), run.duplicate_ids],
    ],
    question: t('What shows the new Spark process used the previous query checkpoint?', 'Woran siehst du, dass der neue Spark-Prozess den Checkpoint der vorherigen Query benutzt hat?', 'Yeni Spark sürecinin önceki sorgunun kontrol noktasını kullandığını ne gösterir?'),
    answer: t('The persistent query ID survives the restart, the execution run ID changes, and an independent sink reconciliation proves the expected records arrived exactly once in this fixture.',
      'Die dauerhafte Query-ID übersteht den Neustart, die Run-ID ändert sich. Ein unabhängiger Abgleich am Ziel beweist, dass in diesem Test alle erwarteten Datensätze genau einmal angekommen sind.',
      'Kalıcı sorgu kimliği yeniden başlayınca aynı kalır, koşu kimliği ise değişir. Hedefteki bağımsız mutabakat da bu testte beklenen kayıtların tam bir kez ulaştığını kanıtlar.'),
  };
}

function eventTimeCase(report) {
  const run = report.spark.watermark;
  return {
    title: t('Event time, watermarks and late records', 'Eventzeit, Watermarks und verspätete Datensätze', 'Olay zamanı, filigran ve geç kayıtlar'),
    description: t('The Spark windowed query advances its event-time watermark before the lab sends late events.',
      'Die Spark-Abfrage zählt in Zeitfenstern. Ihre Watermark rückt vor, bevor das Labor verspätete Events schickt.',
      'Pencerelerle sayan Spark sorgusu, laboratuvar geç olayları göndermeden önce filigranını (watermark) ilerletir.'),
    steps: [
      [t('Advance watermark', 'Watermark vorrücken', 'Filigranı ilerlet'), t(`With an event-time delay of ${run.delay_seconds} seconds, the reported watermark before late input was ${run.watermark_before_late}.`,
        `Die Watermark folgt der neuesten Eventzeit mit ${run.delay_seconds} Sekunden Abstand. Vor den verspäteten Events meldete Spark ${run.watermark_before_late}.`,
        `Filigran en yeni olayın ${run.delay_seconds} saniye gerisinden gelir. Geç girdiden önce bildirilen değeri: ${run.watermark_before_late}.`)],
      [t('Submit late records', 'Verspätete Events schicken', 'Geç kayıtları gönder'), t(`An existing window accepted ${run.accepted_late} late event. A closed window dropped ${run.dropped_late} late event.`,
        `Ein offenes Fenster hat ${run.accepted_late} verspätetes Event angenommen. Ein geschlossenes Fenster hat ${run.dropped_late} verspätetes Event verworfen.`,
        `Açık bir pencere ${run.accepted_late} geç olayı kabul etti. Kapanmış bir pencere ${run.dropped_late} geç olayı düşürdü.`)],
      [t('Finalise windows', 'Fenster abschließen', 'Pencereleri kapat'), t(`The checked window counted ${run.finalized_event_count} events. Spark reported ${run.rejected_late_count} record dropped by the watermark.`,
        `Das geprüfte Fenster zählte ${run.finalized_event_count} Events. Spark meldete ${run.rejected_late_count} Datensatz, den die Watermark aussortiert hat.`,
        `Kontrol edilen pencere ${run.finalized_event_count} olay saydı. Spark, filigran yüzünden ${run.rejected_late_count} kaydın düştüğünü bildirdi.`)],
    ],
    metrics: [
      [t('Watermark delay', 'Abstand der Watermark', 'Filigranın payı'), () => numeric(run.delay_seconds, t(' s', ' s', ' sn'))], [t('Accepted late events', 'Verspätet, angenommen', 'Kabul edilen geç olay'), run.accepted_late],
      [t('Dropped late events', 'Verspätet, verworfen', 'Düşen geç olay'), run.dropped_late], [t('Finalised event count', 'Endgültige Eventzahl', 'Kesinleşen olay sayısı'), run.finalized_event_count],
    ],
    question: t('What distinguishes an out-of-order event that still updates an open window from one dropped by Spark?',
      'Ein Event kommt in falscher Reihenfolge an und ändert trotzdem noch ein offenes Fenster. Was unterscheidet es von einem, das Spark verwirft?',
      'Sırasız gelip açık bir pencereyi hâlâ güncelleyen olay, Spark’ın düşürdüğü olaydan nasıl ayrılır?'),
    answer: t('Compare the window with the watermark in effect when the micro-batch starts. In this fixture, subsequent data advances the watermark and closes the earlier window. The report checks both the finalized count and the dropped-row metric.',
      'Vergleiche das Fenster mit der Watermark, die beim Start des Micro-Batches gilt. In diesem Test schieben spätere Daten die Watermark vor und schließen das ältere Fenster. Der Bericht prüft sowohl die endgültige Zahl als auch die Metrik für verworfene Zeilen.',
      'Pencereyi, mikro parti başladığında geçerli olan filigranla karşılaştır. Bu testte sonradan gelen veri filigranı ilerletir ve önceki pencereyi kapatır. Rapor hem kesinleşen sayıya hem de düşen satırların ölçümüne bakar.'),
  };
}

function schemaCase(report) {
  const run = report.kafka.schema;
  return {
    title: t('Schema compatibility and dead-letter routing', 'Kompatible Schemas und der Weg in die Dead-Letter-Queue', 'Şema uyumluluğu ve hatalı kayıtların yolu'),
    description: t('The validator reads two compatible event versions and routes rejected records to a Kafka dead-letter topic.',
      'Die Prüfung liest zwei kompatible Event-Versionen und schickt abgelehnte Datensätze in ein eigenes Kafka-Topic, die Dead-Letter-Queue (DLQ).',
      'Doğrulayıcı birbiriyle uyumlu iki olay sürümünü okur. Reddettiği kayıtları ayrı bir Kafka topic’ine, hatalı kayıt kuyruğuna (DLQ) yollar.'),
    steps: [
      [t('Read v1', 'v1 lesen', 'v1’i oku'), t(`The validator accepted ${run.accepted_v1} record and supplied ${run.v1_default_currency} as the default currency.`,
        `Die Prüfung hat ${run.accepted_v1} Datensatz angenommen und als Währung den Standardwert ${run.v1_default_currency} eingesetzt.`,
        `Doğrulayıcı ${run.accepted_v1} kaydı kabul etti ve eksik para birimi yerine ${run.v1_default_currency} yazdı.`)],
      [t('Read v2', 'v2 lesen', 'v2’yi oku'), t(`The validator accepted ${run.accepted_v2} record and preserved the provided currency, ${run.v2_currency}.`,
        `Die Prüfung hat ${run.accepted_v2} Datensatz angenommen und die mitgelieferte Währung ${run.v2_currency} behalten.`,
        `Doğrulayıcı ${run.accepted_v2} kaydı kabul etti ve gelen para birimini korudu: ${run.v2_currency}.`)],
      [t('Read dead letters', 'Dead Letters lesen', 'Hatalı kayıtları oku'), t(`The Kafka DLQ contained ${run.dlq_records} records. Observed reason codes were ${run.dlq_reasons.join(', ')}.`,
        `In der Kafka-DLQ lagen ${run.dlq_records} Datensätze. Gefundene Fehlercodes: ${run.dlq_reasons.join(', ')}.`,
        `Kafka’daki DLQ’da ${run.dlq_records} kayıt vardı. Görülen neden kodları: ${run.dlq_reasons.join(', ')}.`)],
    ],
    metrics: [
      [t('Accepted v1', 'Angenommen, v1', 'Kabul edilen v1'), run.accepted_v1], [t('Accepted v2', 'Angenommen, v2', 'Kabul edilen v2'), run.accepted_v2], [t('DLQ records', 'Datensätze in der DLQ', 'DLQ’daki kayıt'), run.dlq_records],
      [t('DLQ reason codes', 'Fehlercodes in der DLQ', 'DLQ neden kodları'), run.dlq_reasons.join(' · ')],
    ],
    question: t('How does the pipeline keep an older producer working and leave rejected records available for investigation?',
      'Wie sorgt die Pipeline dafür, dass ein älterer Producer weiter funktioniert und abgelehnte Datensätze für die Untersuchung erhalten bleiben?',
      'Veri hattı eski bir üreticinin çalışmasını nasıl sürdürür ve reddedilen kayıtları nasıl incelemeye açık tutar?'),
    answer: t('Version 1 receives a defined default for its missing field. Version 2 carries the field explicitly. Rejected Kafka records enter a separate topic with reason codes that support diagnosis.',
      'Version 1 bekommt für das fehlende Feld einen festgelegten Standardwert. Version 2 bringt das Feld selbst mit. Abgelehnte Kafka-Datensätze landen in einem eigenen Topic, mit Fehlercodes, die bei der Diagnose helfen.',
      'Sürüm 1, eksik alanı için önceden tanımlanmış bir değer alır. Sürüm 2 bu alanı kendisi taşır. Reddedilen Kafka kayıtları, teşhise yardım eden neden kodlarıyla ayrı bir topic’e gider.'),
  };
}

function benchmarkCase(report) {
  const { trials, warmups } = report.benchmark;
  return {
    title: t('Repeat both Kafka partition routes', 'Beide Verteilungen in Kafka mehrfach messen', 'İki dağıtımı da tekrar ölç'),
    description: t('The benchmark warms the JVM and alternates the recorded order across routing strategies. The table shows each measured trial.',
      'Der Benchmark wärmt die JVM auf und wechselt in der Aufzeichnung die Reihenfolge der beiden Strategien. Die Tabelle zeigt jeden gemessenen Versuch.',
      'Ölçüm önce JVM’i ısıtır, sonra iki dağıtım stratejisini değişen bir sırayla kaydeder. Tablo ölçülen her denemeyi gösterir.'),
    steps: [
      [t('Warm up', 'Aufwärmen', 'Isınma'), t(`${warmups} warm-up runs precede the recorded trials.`, `Vor den aufgezeichneten Versuchen ${warmups === 1 ? 'läuft' : 'laufen'} ${warmups} ${warmups === 1 ? 'Aufwärmlauf' : 'Aufwärmläufe'}.`, `Kaydedilen denemelerden önce ${warmups} ısınma koşusu yapılır.`)],
      ...trials.map((trial, index) => [
        glue(t(`Trial ${index + 1}`, `Versuch ${index + 1}`, `Deneme ${index + 1}`), ' · ', routeOf(trial)),
        () => t(`Partition counts were ${trial.partition_counts.join(' / ')}. The Spark backlog fell from ${trial.peak_stream_lag} to ${trial.final_stream_lag}. Restart throughput was ${numeric(trial.throughput_eps, RATE)}.`,
          `Events je Partition: ${trial.partition_counts.join(' / ')}. Der Rückstau in Spark sank von ${trial.peak_stream_lag} auf ${trial.final_stream_lag} Events. Durchsatz nach dem Neustart: ${numeric(trial.throughput_eps, RATE)}.`,
          `Bölümlerdeki olay sayısı ${trial.partition_counts.join(' / ')}. Spark’ın kuyruğu ${trial.peak_stream_lag} olaydan ${trial.final_stream_lag} olaya indi. Yeniden başladıktan sonraki verim ${numeric(trial.throughput_eps, RATE)}.`),
      ]),
    ],
    metrics: [
      [t('Warm-up runs', 'Aufwärmläufe', 'Isınma koşusu'), warmups], [t('Measured trials', 'Gemessene Versuche', 'Ölçülen deneme'), trials.length],
      [t('Events per trial', 'Events pro Versuch', 'Deneme başına olay'), trials[0].events], [t('Total missing IDs', 'Fehlende IDs insgesamt', 'Toplam eksik kimlik'), trials.reduce((sum, trial) => sum + trial.recovery.missing, 0)],
      [t('Total duplicate IDs', 'Doppelte IDs insgesamt', 'Toplam tekrar eden kimlik'), trials.reduce((sum, trial) => sum + trial.recovery.duplicates, 0)],
    ],
    question: t('Do these trials establish that balanced routing is always faster?', 'Belegen diese Versuche, dass eine gleichmäßige Verteilung immer schneller ist?', 'Bu denemeler dengeli dağıtımın her zaman daha hızlı olduğunu kanıtlar mı?'),
    answer: t('Compare the spread across trials, the run order, and each timing stage. These measurements characterize a bounded workload on the isolated runner. A production decision requires evidence across representative loads and infrastructure.',
      'Sieh dir an, wie weit die Versuche auseinanderliegen, in welcher Reihenfolge sie liefen und wie lange jeder Abschnitt dauerte. Diese Messungen beschreiben eine begrenzte Last auf dem isolierten Runner. Für eine Entscheidung über die Produktion brauchst du Nachweise mit realistischer Last und Infrastruktur.',
      'Denemeler arasındaki farka, koşuların sırasına ve her aşamanın süresine bak. Bu ölçümler ayrı bir ortamdaki sınırlı bir iş yükünü anlatır. Üretim kararı için gerçeğe yakın yüklerden ve altyapıdan toplanmış kanıt gerekir.'),
  };
}

const FAILOVER = t('Kafka broker failover', 'Broker-Failover', 'Kafka’da liderin değişmesi (failover)');

function failoverCase(report) {
  const run = report.failover;
  if (!run) return {
    title: FAILOVER,
    description: t('This capture does not include verified broker failover evidence.', 'Diese Aufzeichnung enthält keinen geprüften Nachweis für einen Broker-Failover.', 'Bu kayıtta liderin değiştiğini gösteren doğrulanmış bir kanıt yok.'),
    metrics: [], steps: [],
    question: t('Which checks would establish that a replica became leader and the broker kept serving the partition?', 'Welche Prüfungen würden belegen, dass ein Replikat zum Leader wurde und der Broker die Partition weiter bedient hat?', 'Bir kopyanın lider olduğunu ve bölümün okunmaya devam ettiğini hangi kontroller gösterir?'),
    answer: t('Record the original leader, stop that test broker, observe the elected leader, and verify both the original and subsequent record from the surviving brokers.',
      'Halte den ursprünglichen Leader fest, stoppe diesen Testbroker und beobachte, wer als neuer Leader gewählt wird. Prüfe dann auf den verbliebenen Brokern den ursprünglichen und den späteren Datensatz.',
      'İlk lideri kaydet, o test broker’ını durdur ve seçilen yeni lidere bak. Hem önceki hem sonraki kaydı ayakta kalan broker’lardan okuyup doğrula.'),
  };
  return {
    title: FAILOVER,
    description: t('The lab stops the leader of a replicated Kafka partition and verifies the next leader and both records.',
      'Das Labor stoppt den Leader einer replizierten Kafka-Partition und prüft den nächsten Leader und beide Datensätze.',
      'Laboratuvar, kopyaları olan bir Kafka bölümünün liderini durdurur. Sonra yeni lideri ve iki kaydı doğrular.'),
    steps: [
      [t('Identify leader', 'Leader bestimmen', 'Lideri bul'), t(`Broker ${run.leader_before} led a partition configured with ${run.replicas} replicas.`, `Broker ${run.leader_before} war Leader einer Partition mit ${run.replicas} Replikaten.`, `${run.replicas} kopyası olan bölümün lideri Broker ${run.leader_before} idi.`)],
      [t('Stop leader', 'Leader stoppen', 'Lideri durdur'), t(`Broker ${run.leader_after} became leader after the isolated test stopped the original broker.`,
        `Broker ${run.leader_after} wurde Leader, nachdem der isolierte Test den ursprünglichen Broker gestoppt hatte.`,
        `Ayrı ortamdaki test ilk broker’ı durdurunca Broker ${run.leader_after} lider oldu.`)],
      [t('Read records', 'Datensätze lesen', 'Kayıtları oku'), t(`The surviving brokers served ${run.verified_messages} verified messages.`, `Die verbliebenen Broker lieferten ${run.verified_messages} geprüfte Nachrichten.`, `Ayakta kalan broker’lardan ${run.verified_messages} mesaj okundu ve doğrulandı.`)],
    ],
    metrics: [
      [t('Leader before', 'Leader vorher', 'Önceki lider'), run.leader_before], [t('Leader after', 'Leader nachher', 'Sonraki lider'), run.leader_after],
      [t('Replicas', 'Replikate', 'Kopya'), run.replicas], [t('Verified messages', 'Geprüfte Nachrichten', 'Doğrulanan mesaj'), run.verified_messages],
    ],
    question: t('What evidence distinguishes a successful leader election from a successful data-path recovery?',
      'Welcher Nachweis unterscheidet eine erfolgreiche Wahl des Leaders von einem Datenpfad, der wirklich wieder funktioniert?',
      'Başarılı bir lider seçimini, veri yolunun gerçekten kurtulmasından hangi kanıt ayırır?'),
    answer: t('A different elected leader proves the leadership change. Reading the original record and an acknowledged post-failover write exercises the data path.',
      'Ein anderer gewählter Leader beweist nur, dass der Leader gewechselt hat. Den Datenpfad testest du erst, wenn du den ursprünglichen Datensatz liest und dazu einen, dessen Schreiben nach dem Failover bestätigt wurde.',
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
    set('evidence-status', t(`Measured on an isolated runner · ${captured} · Synthetic inputs`, `Auf einem isolierten Runner gemessen · ${captured} · Synthetische Eingaben`, `Ayrı bir ortamda ölçüldü · ${captured} · Uydurma girdiler`));
  } catch {
    selector.disabled = true;
    element('case-result').hidden = true;
    set('evidence-status', t('Recorded evidence is unavailable. The lab source remains available below.', 'Der aufgezeichnete Nachweis ist nicht erreichbar. Den Quellcode des Labors findest du weiter unten.', 'Kaydedilen kanıta ulaşılamıyor. Laboratuvarın kaynak kodunu aşağıda bulabilirsin.'));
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
