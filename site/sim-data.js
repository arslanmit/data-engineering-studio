// The browser plays fixed teaching scenarios. Existing technical diagrams link to the source and measured evidence.
import {t} from './lab-words.js';

const frame = (title, detail, values, active, step, options = {}) =>
  ({title, detail, values, active, step, stop: false, ...options});

function timeline(labels, frames) {
  return frames.map(({values, ...state}) => ({
    ...state,
    lanes: labels.map((label, index) => [label, values[index]])
  }));
}

function kafka(frames) {
  return timeline([t('Producer', 'Producer', 'Üretici'), ...[0, 1, 2].map(index => t('Partition ' + index, 'Partition ' + index, 'Bölüm ' + index)), t('Consumer group', 'Consumer-Gruppe', 'Tüketici grubu')], frames)
    .map(state => ({
      ...state,
      // The letter of the consumer that owns a partition. It is empty while nobody does.
      ownership: state.lanes.slice(1, 4).map(([, value]) => value.en.startsWith('Unassigned') ? '' : value.en[0])
    }));
}
const spark = (frames) => timeline(
  [t('Kafka source', 'Kafka-Quelle', 'Kafka kaynağı'), t('Micro-batch', 'Micro-Batch', 'Mikro parti'), t('Parquet sink', 'Parquet-Ziel', 'Parquet hedefi'), t('Checkpoint', 'Checkpoint', 'Kontrol noktası')],
  frames
);
const terraform = (frames) => timeline(
  [t('Module input', 'Moduleingabe', 'Modül girdisi'), t('Validation', 'Validierung', 'Doğrulama'), t('Saved plan', 'Gespeicherter Plan', 'Kayıtlı plan'), t('Local state', 'Lokaler State', 'Yerel state')],
  frames
);
function ci(frames) {
  // The stage shows the jobs instead of the lanes 1 to 3. The last five jobs share one status.
  return timeline([t('Trigger', 'Auslöser', 'Tetikleyici'), t('Python and Chromium', 'Python und Chromium', 'Python ve Chromium'), 'Scala', '', 'Pages'], frames)
    .map(state => {
      const status = state.lanes[3][1];
      return {
        ...state,
        jobs: [...state.lanes.slice(1, 3), ['Airflow', status], ['Terraform', status], ['Spark / Delta', status], [t('dbt warehouse', 'dbt-Warehouse', 'dbt ambarı'), status], [t('Release gate', 'Release Gate', 'Yayın kapısı'), status]]
      };
    });
}
const scala = (frames) => timeline(
  [t('JSONL input', 'JSONL-Eingabe', 'JSONL girdisi'), t('Parser', 'Parser', 'Ayrıştırıcı'), t('Typed contract', 'Typisierter Vertrag', 'Tipli sözleşme'), t('Decision', 'Entscheidung', 'Karar')],
  frames
);

const WAITING = t('Waiting', 'Wartet', 'Bekliyor'), PASSED = t('Passed', 'Erfolg', 'Geçti'), EMPTY = t('Empty', 'Leer', 'Boş');
const QUEUED = t('Queued', 'Wartet', 'Sırada'), RUNNING = t('Running', 'Läuft', 'Çalışıyor'), RECHECKING = t('Rechecking', 'Prüft erneut', 'Yeniden çalışıyor');
const PUSH = t('Push to main', 'Push auf main', 'main’e push'), CHECKS = t('Waiting on checks', 'Wartet auf Prüfungen', 'Kontrolleri bekliyor');
const owns = consumer => t(consumer + ' owns', 'Gehört ' + consumer, consumer + ' okuyor'), next = offset => t('Next offset ' + offset, 'Nächster Offset ' + offset, 'Sıradaki offset ' + offset);
const commits = (consumer, offset) => t(`${consumer} · next offset ${offset}`, `${consumer} · nächster Offset ${offset}`, `${consumer} · sıradaki offset ${offset}`);
const group = (members, state) => t(`${members} ${members === 1 ? 'member' : 'members'} · ${state.en}`, `${members} ${members === 1 ? 'Mitglied' : 'Mitglieder'} · ${state.de}`, `${members} üye · ${state.tr}`);
const STABLE = t('stable', 'stabil', 'kararlı'), lag = events => t('lag ' + events, 'Rückstand ' + events, 'gecikme ' + events);
const available = t('evt-042 available', 'evt-042 verfügbar', 'evt-042 hazır');
const batch = state => t('Batch 7 · ' + state.en, 'Batch 7 · ' + state.de, 'Parti 7 · ' + state.tr), rows = count => t(`${count} ${count === 1 ? 'row' : 'rows'} for evt-042`, `${count} ${count === 1 ? 'Zeile' : 'Zeilen'} für evt-042`, `evt-042 için ${count} satır`);
const profile = workers => t(`${workers} workers · balanced`, `${workers} Worker · gleichmäßig`, `${workers} işleyici · dengeli`);
const parsed = t('Object parsed', 'Objekt geparst', 'Nesne ayrıştırıldı');

const routeEvent = frame(
  t('Route evt-042 to partition 0', 'evt-042 in Partition 0 schicken', 'evt-042’yi bölüm 0’a gönder'),
  t('The teaching producer routes by numeric ID modulo 3. Partition 0 now has offset 42, while its committed next offset remains 42.',
    'Der Producer in diesem Beispiel verteilt nach der Nummer in der ID, modulo 3. In Partition 0 steht jetzt Offset 42, der committete nächste Offset ist aber weiterhin 42.',
    'Örnek üretici, kimlikteki sayıyı 3’e bölüp kalana bakıyor. Bölüm 0’da artık offset 42 var, ama commit edilen sıradaki offset hâlâ 42.'),
  ['evt-042', t('A · offset 42 appended', 'A · Offset 42 angehängt', 'A · offset 42 eklendi'), t('A · idle', 'A · untätig', 'A · boşta'), t('A · idle', 'A · untätig', 'A · boşta'), group(1, lag(1))],
  [0, 1], 2
);
const groupReady = frame(
  t('Consumer A owns three partitions', 'Consumer A hat alle drei Partitionen', 'Üç bölümü de tüketici A okuyor'),
  t('The group has one active member. Each partition has exactly one owner within this group.',
    'Die Gruppe hat ein aktives Mitglied. Innerhalb dieser Gruppe gehört jede Partition genau einem Consumer.',
    'Grupta tek bir etkin üye var. Bir grubun içinde her bölümün yalnızca bir sahibi olur.'),
  [t('evt-042 queued', 'evt-042 wartet', 'evt-042 kuyrukta'), owns('A'), owns('A'), owns('A'), group(1, STABLE)],
  [1, 2, 3, 4], 0
);
const groupComplete = frame(
  t('Verify all partitions and the handoff', 'Alle Partitionen und die Übergabe prüfen', 'Bütün bölümleri ve devri doğrula'),
  t('Consumer B leaves and A owns all partitions again. The next offset is 43 on partition 0. The event is available to independent consumer groups, including the Spark example.',
    'Consumer B verlässt die Gruppe, und alle Partitionen gehören wieder A. Der nächste Offset in Partition 0 ist 43. Unabhängige Consumer-Gruppen können das Event ebenfalls lesen, auch das Spark-Beispiel.',
    'Tüketici B ayrılıyor ve bütün bölümler yeniden A’ya geçiyor. Bölüm 0’da sıradaki offset 43. Olayı bağımsız tüketici grupları da okuyabilir, Spark örneği bunlardan biri.'),
  [available, commits('A', 43), owns('A'), owns('A'), group(1, lag(0))],
  [1, 2, 3, 4], 4
);

const batchStarts = frame(
  t('Read a bounded offset range', 'Einen begrenzten Offset-Bereich lesen', 'Sınırlı bir offset aralığını oku'),
  t('The completed checkpoint identifies offset 42 as the next source offset on partition 0. This teaching batch covers offsets [42, 43) and contains evt-042.',
    'Laut dem abgeschlossenen Checkpoint ist 42 der nächste Offset der Quelle in Partition 0. Dieser Beispiel-Batch umfasst die Offsets [42, 43) und enthält evt-042.',
    'Tamamlanan kontrol noktası, bölüm 0’da sıradaki offset’in 42 olduğunu söylüyor. Bu örnek parti [42, 43) aralığını kapsıyor ve içinde evt-042 var.'),
  ['evt-042 · offset 42', batch(t('running', 'läuft', 'çalışıyor')), rows(0), next(42)],
  [0, 1], 0
);
const batchComplete = frame(
  t('Advance the completed checkpoint', 'Den Checkpoint weiterrücken', 'Kontrol noktasını ilerlet'),
  t('Spark records batch completion. A later run with the same checkpoint resumes from offset 43 in this partition.',
    'Spark hält fest, dass der Batch abgeschlossen ist. Ein späterer Lauf mit demselben Checkpoint macht in dieser Partition bei Offset 43 weiter.',
    'Spark, partinin bittiğini kaydediyor. Aynı kontrol noktasını kullanan sonraki koşu bu bölümde offset 43’ten devam eder.'),
  [next(43), batch(t('committed', 'committet', 'commit edildi')), rows(1), next(43)],
  [3], 2
);
const batchVerified = frame(
  t('Reconcile the output by event ID', 'Die Ausgabe anhand der Event-ID abgleichen', 'Çıktıyı olay kimliğine göre karşılaştır'),
  t('Check the expected event IDs against the sink. The example finds one evt-042 row, zero missing IDs and zero duplicate IDs.',
    'Vergleiche die erwarteten Event-IDs mit dem Ziel (Sink). Das Beispiel findet eine Zeile für evt-042, keine fehlende und keine doppelte ID.',
    'Beklenen olay kimliklerini hedeftekilerle karşılaştır. Örnekte evt-042 için tek satır var, eksik ya da tekrar eden kimlik yok.'),
  [t('evt-042 expected', 'evt-042 erwartet', 'beklenen: evt-042'), batch(t('reconciled', 'abgeglichen', 'kimlikler tuttu')), rows(1), next(43)],
  [2, 3], 3
);

const tfInput = frame(
  t('Pass inputs to the traffic module', 'Eingaben an das Traffic-Modul übergeben', 'Girdileri trafik modülüne ver'),
  t('The root module passes two workers and balanced routing to the child module. The child module stores the settings in a local terraform_data resource.',
    'Das Root-Modul übergibt dem Child-Modul zwei Worker und eine gleichmäßige Verteilung. Das Child-Modul speichert die Einstellungen in einer lokalen Ressource vom Typ terraform_data.',
    'Kök modül, alt modüle iki işleyici ve dengeli dağıtım veriyor. Alt modül bu ayarları yerel bir terraform_data kaynağında saklıyor.'),
  [profile(2), WAITING, '—', EMPTY],
  [0], 0
);
const tfValidate = frame(
  t('Validate the profile', 'Das Profil validieren', 'Profili doğrula'),
  t('The worker count is a whole number from one to four, and balanced is an allowed routing value.',
    'Die Zahl der Worker ist eine ganze Zahl von eins bis vier, und „balanced“ ist ein erlaubter Wert für die Verteilung.',
    'İşleyici sayısı birle dört arasında bir tam sayı. Dengeli dağıtım da izin verilen bir değer.'),
  [profile(2), PASSED, '—', EMPTY],
  [1], 1
);
const tfCleanup = frame(
  t('Remove the exercise resource', 'Die Ressource der Übung entfernen', 'Alıştırmanın kaynağını sil'),
  t('Destroy the local teaching resource and verify that the state list is empty.',
    'Lösche die lokale Ressource der Übung mit destroy und prüfe, dass die Liste im State leer ist.',
    'Yerel alıştırma kaynağını sil ve state listesinin boş olduğunu doğrula.'),
  [profile(2), PASSED, t('Destroy applied', 'Destroy ausgeführt', 'Silme uygulandı'), EMPTY],
  [2, 3], 4
);

const ciTrigger = frame(
  t('Start checks for a push to main', 'Prüfungen nach einem Push auf main starten', 'main’e push gelince kontrolleri başlat'),
  t('The workflow checks one revision. The release depends on every required verification job.',
    'Der Workflow prüft genau eine Revision. Das Release hängt von allen vorgeschriebenen Prüfungen ab.',
    'İş akışı tek bir sürümü denetliyor. Yayın, gerekli kontrol işlerinin hepsine bağlı.'),
  [PUSH, QUEUED, QUEUED, QUEUED, CHECKS],
  [0], 0
);
const ciRunning = frame(
  t('Run the seven required jobs in parallel', 'Die sieben vorgeschriebenen Jobs parallel ausführen', 'Gerekli yedi işi aynı anda çalıştır'),
  t('Python and Chromium, Scala, Airflow, Terraform, Delta, the dbt warehouse and the release gate each report a result. The last five jobs share a diagram lane.',
    'Python und Chromium, Scala, Airflow, Terraform, Delta, das dbt-Warehouse und das Release Gate melden je ein eigenes Ergebnis. Die letzten fünf Jobs teilen sich im Diagramm eine Spur.',
    'Python ve Chromium, Scala, Airflow, Terraform, Delta, dbt ambarı ve yayın kapısı ayrı ayrı sonuç bildiriyor. Son beş iş diyagramda aynı şeridi paylaşıyor.'),
  [PUSH, RUNNING, RUNNING, RUNNING, CHECKS],
  [1, 2, 3], 1
);
const ciBuild = frame(
  t('Build the Pages artifact', 'Das Pages-Artefakt bauen', 'Pages paketini oluştur'),
  t('All seven checks passed for this main revision. The Pages workflow builds the static files and writes the commit SHA to revision.txt.',
    'Diese Revision auf main hat alle sieben Prüfungen bestanden. Der Pages-Workflow baut die statischen Dateien und schreibt den Commit-SHA in revision.txt.',
    'main’deki bu sürüm yedi kontrolün hepsinden geçti. Pages iş akışı statik dosyaları oluşturuyor ve commit’in SHA’sını revision.txt dosyasına yazıyor.'),
  [PUSH, PASSED, PASSED, PASSED, t('Artifact ready', 'Artefakt bereit', 'Paket hazır')],
  [4], 3
);
const ciPublish = frame(
  t('Publish and verify the revision', 'Die Revision veröffentlichen und prüfen', 'Sürümü yayımla ve doğrula'),
  t('After publishing, compare the live revision.txt value to the expected commit SHA.',
    'Vergleiche nach dem Veröffentlichen den Wert in revision.txt auf der Website mit dem erwarteten Commit-SHA.',
    'Yayımladıktan sonra canlı sitedeki revision.txt değerini, beklenen commit’in SHA’sıyla karşılaştır.'),
  [PUSH, PASSED, PASSED, PASSED, t('SHA matched', 'SHA stimmt', 'SHA tuttu')],
  [4], 4
);

const readScala = frame(
  t('Read the evt-042 input line', 'Die Eingabezeile von evt-042 lesen', 'evt-042’nin girdi satırını oku'),
  t('An example JSONL line includes schema version 1, event type level_started and the player’s level. The reader carries the source line number into validation.',
    'Die JSONL-Zeile im Beispiel enthält die Schemaversion 1, den Event-Typ level_started und das Level des Spielers. Der Reader gibt die Zeilennummer der Quelle an die Validierung weiter.',
    'Örnek JSONL satırında şema sürümü 1, olay türü level_started ve oyuncunun seviyesi var. Okuyucu, kaynaktaki satır numarasını doğrulamaya da taşıyor.'),
  ['evt-042 · JSONL', WAITING, WAITING, WAITING],
  [0], 0, {line: 3}
);
const parseScala = frame(
  t('Parse a JSON object', 'Ein JSON-Objekt parsen', 'JSON nesnesini ayrıştır'),
  t('The JSON parser forwards the object to contract validation. An invalid field can still fail the contract even when the JSON parses.',
    'Der JSON-Parser gibt das Objekt an die Vertragsprüfung weiter. Auch wenn sich das JSON parsen lässt, kann ein ungültiges Feld den Vertrag verletzen.',
    'JSON ayrıştırıcısı nesneyi sözleşme doğrulamasına iletiyor. JSON düzgün ayrıştırılsa bile geçersiz bir alan sözleşmeye takılabilir.'),
  ['evt-042 · JSONL', parsed, WAITING, WAITING],
  [1], 1, {line: 4}
);
const validateScala = frame(
  t('Construct a typed Event', 'Ein typisiertes Event erzeugen', 'Tipli olayı oluştur'),
  t('With a valid event ID, supported event type and integer level 7, the validator returns a Right containing the typed event.',
    'Die Event-ID ist gültig, der Event-Typ wird unterstützt, und Level 7 ist eine ganze Zahl. Der Validator gibt ein Right zurück, das das typisierte Event enthält.',
    'Olay kimliği geçerli, olay türü destekleniyor ve seviye 7 bir tam sayı. Doğrulayıcı tipli olayı Right(Event) olarak döndürüyor.'),
  ['evt-042 · JSONL', parsed, 'Right(Event)', WAITING],
  [2], 2, {line: 8}
);
const acceptScala = frame(
  t('Emit the accepted decision', 'Die Entscheidung „angenommen“ ausgeben', 'Kabul kararını yaz'),
  t('The output keeps the normalized event fields and labels the source line accepted. The Kafka example follows the same synthetic event ID.',
    'Die Ausgabe behält die normalisierten Felder des Events und markiert die Quellzeile als angenommen. Das Kafka-Beispiel folgt derselben synthetischen Event-ID.',
    'Çıktı, olayın düzenlenmiş alanlarını tutuyor ve kaynaktaki satırı kabul edildi diye işaretliyor. Kafka örneği aynı uydurma olay kimliğini izliyor.'),
  ['evt-042 · JSONL', parsed, 'Right(Event)', t('Accepted · evt-042', 'Angenommen · evt-042', 'Kabul edildi · evt-042')],
  [3], 3, {line: 3}
);

export const scenarios = {
  kafka: {
    title: t('Partition routing and rebalance', 'Verteilung auf Partitionen und Rebalance', 'Bölümlere dağıtım ve yeniden paylaşım (rebalance)'),
    fault: t('Consumer leaves before commit', 'Consumer verlässt die Gruppe vor dem Commit', 'Tüketici commit etmeden ayrılıyor'),
    question: t('Which position can another consumer resume from if the first consumer finishes a write before committing its offset?',
      'Der erste Consumer hat fertig geschrieben, aber seinen Offset noch nicht committet. Ab welcher Position kann ein anderer Consumer weiterlesen?',
      'İlk tüketici yazmayı bitirir ama offset’ini commit etmeden giderse, başka bir tüketici hangi konumdan devam edebilir?'),
    normal: kafka([
      groupReady,
      routeEvent,
      frame(t('Consumer B joins', 'Consumer B kommt dazu', 'Tüketici B katılıyor'), t('Once the group stabilizes, A owns partition 0 and B owns partitions 1 and 2. The partition IDs here illustrate one possible assignment.',
        'Sobald die Gruppe stabil ist, gehört Partition 0 zu A, und die Partitionen 1 und 2 gehören zu B. Das ist nur eine von mehreren möglichen Zuteilungen.',
        'Grup kararlı duruma gelince bölüm 0 A’da, bölüm 1 ve 2 B’de oluyor. Bu, olası paylaşımlardan yalnızca biri.'),
        [available, owns('A'), owns('B'), owns('B'), group(2, STABLE)], [2, 3, 4], 1),
      frame(t('Commit the next offset', 'Den nächsten Offset committen', 'Sıradaki offset’i commit et'), t('After processing evt-042, A commits next offset 43. Lag on partition 0 reaches zero.',
        'Nachdem A evt-042 verarbeitet hat, committet A den nächsten Offset 43. Der Rückstand (Lag) in Partition 0 sinkt auf null.',
        'A, evt-042’yi işledikten sonra sıradaki offset olarak 43’ü commit ediyor. Bölüm 0’daki gecikme sıfıra iniyor.'),
        [available, commits('A', 43), owns('B'), owns('B'), group(2, lag(0))], [1, 4], 3),
      groupComplete
    ]),
    incident: kafka([
      groupReady,
      routeEvent,
      frame(t('A disconnects before committing', 'A verliert vor dem Commit die Verbindung', 'A commit etmeden kopuyor'), t('The sink write completed, but next offset 43 has not been committed. The coordinator revokes A’s assignment and waits for a member.',
        'Das Schreiben ins Ziel ist abgeschlossen, aber der nächste Offset 43 ist noch nicht committet. Der Koordinator entzieht A die Partitionen und wartet auf ein Mitglied.',
        'Hedefe yazma tamamlandı, ama sıradaki offset 43 henüz commit edilmedi. Koordinatör A’nın bölümlerini geri alıyor ve yeni bir üye bekliyor.'),
        [available, t('Unassigned · next offset 42', 'Ohne Consumer · nächster Offset 42', 'Sahipsiz · sıradaki offset 42'), t('Unassigned', 'Ohne Consumer', 'Sahipsiz'), t('Unassigned', 'Ohne Consumer', 'Sahipsiz'), group(0, lag(1))],
        [1, 4], 3, {stop: true}),
      frame(t('B replays from the committed position', 'B liest ab der committeten Position erneut', 'B commit edilen konumdan yeniden okuyor'), t('B joins and starts from committed offset 42. The existing business key evt-042 makes the repeated sink write a no-op.',
        'B kommt dazu und beginnt beim committeten Offset 42. Der fachliche Schlüssel evt-042 steht schon im Ziel, darum bewirkt das wiederholte Schreiben nichts.',
        'B katılıyor ve commit edilen offset 42’den başlıyor. İş anahtarı evt-042 hedefte zaten olduğu için ikinci yazma hiçbir şeyi değiştirmiyor.'),
        [t('evt-042 replayed', 'evt-042 erneut gelesen', 'evt-042 yeniden okunuyor'), t('B · replaying offset 42', 'B · liest Offset 42 erneut', 'B · offset 42 yeniden okunuyor'), owns('B'), owns('B'), group(1, lag(1))], [1, 2, 3, 4], 1),
      frame(t('Commit and verify the sink', 'Committen und das Ziel prüfen', 'Commit et ve hedefi doğrula'), t('B commits next offset 43 after checking the write. The group lag is zero and the sink has exactly one row for evt-042.',
        'B prüft das Geschriebene und committet dann den nächsten Offset 43. Der Rückstand der Gruppe ist null, und im Ziel steht genau eine Zeile für evt-042.',
        'B yazmayı kontrol ettikten sonra sıradaki offset olarak 43’ü commit ediyor. Grubun gecikmesi sıfır ve hedefte evt-042 için yalnızca bir satır var.'),
        [available, commits('B', 43), owns('B'), owns('B'), group(1, lag(0))], [1, 4], 4)
    ])
  },
  spark: {
    title: t('Micro-batch progress and checkpoint recovery', 'Fortschritt im Micro-Batch und Neustart vom Checkpoint', 'Mikro partinin ilerleyişi ve kontrol noktasından kurtarma'),
    fault: t('Driver stops during a batch', 'Driver stoppt mitten im Batch', 'Spark’ı yöneten süreç (driver) bir partinin ortasında duruyor'),
    question: t('What must the restarted query reuse, and which batch can it process again?', 'Was muss die neu gestartete Abfrage wiederverwenden, und welchen Batch kann sie noch einmal verarbeiten?', 'Yeniden başlayan sorgu neyi yeniden kullanmalı ve hangi partiyi bir daha işleyebilir?'),
    normal: spark([
      batchStarts,
      frame(t('Publish the Parquet batch', 'Den Parquet-Batch veröffentlichen', 'Parquet partisini yayımla'), t('The sink publishes batch 7. The query still has to record successful completion of that batch.',
        'Das Ziel veröffentlicht Batch 7. Die Abfrage muss noch festhalten, dass dieser Batch erfolgreich abgeschlossen ist.',
        'Hedef, parti 7’yi yayımlıyor. Sorgunun bu partinin başarıyla bittiğini ayrıca kaydetmesi gerekiyor.'),
        ['evt-042 · offset 42', batch(t('writing complete', 'fertig geschrieben', 'yazma bitti')), rows(1), next(42)], [2], 1),
      batchComplete,
      batchVerified
    ]),
    incident: spark([
      batchStarts,
      frame(t('The driver stops before the sink commit', 'Der Driver stoppt vor dem Commit im Ziel', 'Süreç, hedefteki commit’ten önce duruyor'), t('The persisted query progress still points to the unfinished batch. The example stops before publishing output for batch 7.',
        'Der gespeicherte Fortschritt der Abfrage zeigt noch auf den unfertigen Batch. Das Beispiel stoppt, bevor die Ausgabe von Batch 7 veröffentlicht ist.',
        'Sorgunun kayıtlı ilerlemesi hâlâ bitmemiş partiyi gösteriyor. Örnek, parti 7’nin çıktısı yayımlanmadan önce duruyor.'),
        ['evt-042 · offset 42', batch(t('interrupted', 'unterbrochen', 'yarıda kaldı')), rows(0), next(42)], [1], 1, {stop: true}),
      frame(t('Restart with the original checkpoint', 'Mit dem ursprünglichen Checkpoint neu starten', 'Aynı kontrol noktasıyla yeniden başlat'), t('With the original checkpoint and sink paths, the restarted query reprocesses the unfinished range. This example keeps the input available for replay.',
        'Checkpoint und Ziel haben noch dieselben Pfade, darum verarbeitet die neu gestartete Abfrage den unfertigen Bereich erneut. In diesem Beispiel bleibt die Eingabe dafür verfügbar.',
        'Kontrol noktasının ve hedefin yolu aynı kalınca, yeniden başlayan sorgu bitmemiş aralığı bir daha işliyor. Bu örnekte girdi, yeniden okunabilsin diye saklanıyor.'),
        ['evt-042 · offset 42', batch(t('retried', 'wiederholt', 'yeniden denendi')), rows(1), next(42)], [1, 2, 3], 2),
      batchComplete,
      batchVerified
    ])
  },
  terraform: {
    title: t('Validate, plan, apply and destroy', 'Validieren, planen, anwenden und löschen', 'Doğrula, planla, uygula ve sil'),
    fault: t('Worker count exceeds the module limit', 'Mehr Worker, als das Modul erlaubt', 'İşleyici sayısı modülün sınırını aşıyor'),
    question: t('Where does validation stop this plan, and what should already exist in state at that point?', 'An welcher Stelle stoppt die Validierung diesen Plan, und was sollte dann schon im State stehen?', 'Doğrulama bu planı nerede durdurur ve o anda state’te ne bulunmalı?'),
    normal: terraform([
      tfInput,
      tfValidate,
      frame(t('Inspect the saved plan', 'Den gespeicherten Plan ansehen', 'Kayıtlı planı incele'), t('An empty local state makes this a create plan for one terraform_data resource. Review the proposed action before applying.',
        'Der lokale State ist leer, darum legt dieser Plan eine Ressource vom Typ terraform_data an. Sieh dir die geplante Aktion an, bevor du sie anwendest.',
        'Yerel state boş olduğu için bu plan bir terraform_data kaynağı oluşturacak. Uygulamadan önce önerilen işlemi gözden geçir.'),
        [profile(2), PASSED, t('Create 1', '1 anlegen', '1 kaynak ekle'), EMPTY], [2], 2),
      frame(t('Apply the reviewed plan', 'Den geprüften Plan anwenden', 'İncelediğin planı uygula'), t('Apply the saved plan and inspect the resulting local state. The module output can configure the Traffic Storm exercise.',
        'Wende den gespeicherten Plan an und sieh dir den neuen lokalen State an. Die Ausgabe des Moduls kann die Übung Traffic Storm konfigurieren.',
        'Kayıtlı planı uygula ve ortaya çıkan yerel state’e bak. Modülün çıktısı Traffic Storm alıştırmasını ayarlayabilir.'),
        [profile(2), PASSED, t('Applied', 'Angewendet', 'Uygulandı'), t('1 local resource', '1 lokale Ressource', '1 yerel kaynak')], [3], 3),
      tfCleanup
    ]),
    incident: terraform([
      frame(t('A profile requests five workers', 'Ein Profil verlangt fünf Worker', 'Bir profil beş işleyici istiyor'), t('The root module forwards the requested profile to the child module.', 'Das Root-Modul gibt das verlangte Profil an das Child-Modul weiter.', 'Kök modül, istenen profili alt modüle iletiyor.'),
        [profile(5), WAITING, '—', EMPTY], [0], 0),
      frame(t('Variable validation fails', 'Die Validierung der Variable schlägt fehl', 'Değişkenin doğrulaması başarısız'), t('Five exceeds the supported range. Planning stops before a valid plan is saved.',
        'Fünf liegt außerhalb des erlaubten Bereichs. Die Planung stoppt, bevor ein gültiger Plan gespeichert ist.',
        'Beş, desteklenen aralığın dışında. Planlama, geçerli bir plan kaydedilmeden duruyor.'),
        [profile(5), t('Rejected', 'Abgelehnt', 'Reddedildi'), t('Unavailable', 'Nicht vorhanden', 'Yok'), EMPTY], [1], 1, {stop: true}),
      frame(t('Correct and revalidate the profile', 'Das Profil korrigieren und neu validieren', 'Profili düzelt ve yeniden doğrula'), t('Reduce the worker count to two and run validation again. The corrected profile passes.',
        'Verringere die Zahl der Worker auf zwei und starte die Validierung noch einmal. Das korrigierte Profil besteht die Prüfung.',
        'İşleyici sayısını ikiye indir ve doğrulamayı yeniden çalıştır. Düzeltilen profil geçiyor.'),
        [profile(2), PASSED, '—', EMPTY], [0, 1], 1),
      frame(t('Save a fresh plan and review it', 'Einen neuen Plan speichern und prüfen', 'Yeni bir plan kaydet ve incele'), t('Plan against the same empty local state with the corrected inputs. One local resource will be created.',
        'Plane mit den korrigierten Eingaben gegen denselben leeren lokalen State. Eine lokale Ressource wird angelegt.',
        'Düzeltilmiş girdilerle, aynı boş yerel state’e göre yeniden planla. Bir yerel kaynak oluşturulacak.'),
        [profile(2), PASSED, t('Create 1', '1 anlegen', '1 kaynak ekle'), EMPTY], [2], 2),
      frame(t('Apply the reviewed plan', 'Den geprüften Plan anwenden', 'İncelediğin planı uygula'), t('Apply the saved plan after reviewing the proposed resource. State now tracks the local teaching resource.',
        'Sieh dir die geplante Ressource an und wende dann den gespeicherten Plan an. Ab jetzt steht die lokale Ressource der Übung im State.',
        'Önerilen kaynağı inceledikten sonra kayıtlı planı uygula. State artık yerel alıştırma kaynağını izliyor.'),
        [profile(2), PASSED, t('Applied', 'Angewendet', 'Uygulandı'), t('1 local resource', '1 lokale Ressource', '1 yerel kaynak')], [3], 3),
      tfCleanup
    ])
  },
  ci: {
    title: t('Parallel checks and release gates', 'Parallele Prüfungen und Release Gates', 'Paralel kontroller ve yayın kapıları'),
    fault: t('Scala check fails', 'Scala-Prüfung schlägt fehl', 'Scala kontrolü başarısız oluyor'),
    question: t('Should Pages build when Scala fails and all other checks pass?', 'Soll Pages bauen, wenn die Scala-Prüfung fehlschlägt und alle anderen Prüfungen erfolgreich sind?', 'Scala başarısız olur ve diğer bütün kontroller geçerse Pages paketi oluşturulmalı mı?'),
    normal: ci([ciTrigger, ciRunning, ciBuild, ciPublish]),
    incident: ci([
      ciTrigger,
      ciRunning,
      frame(t('The release gate blocks the revision', 'Das Release Gate sperrt die Revision', 'Yayın kapısı sürümü durduruyor'), t('The Scala contract check fails. Its result prevents the dependent release job from starting even though the other jobs passed.',
        'Die Prüfung der Scala-Verträge schlägt fehl. Darum startet der abhängige Release-Job nicht, obwohl die anderen Jobs erfolgreich waren.',
        'Scala sözleşme kontrolü başarısız. Diğer işler geçse de bu sonuç, ona bağlı yayın işinin başlamasını engelliyor.'),
        [PUSH, PASSED, t('Failed', 'Fehler', 'Başarısız'), PASSED, t('Skipped', 'Übersprungen', 'Atlandı')], [2, 4], 2, {stop: true}),
      frame(t('Verify a new revision', 'Eine neue Revision prüfen', 'Yeni bir sürümü doğrula'), t('Correct the expected Scala behavior and push a new revision. The workflow checks it again before evaluating the release gate.',
        'Korrigiere das Verhalten in Scala und pushe eine neue Revision. Der Workflow prüft sie noch einmal, bevor er das Release Gate auswertet.',
        'Scala’nın beklenen davranışını düzelt ve yeni bir sürüm gönder. İş akışı, yayın kapısına bakmadan önce bu yeni sürümü baştan denetliyor.'),
        [t('New push to main', 'Neuer Push auf main', 'main’e yeni push'), RECHECKING, RECHECKING, RECHECKING, CHECKS], [0, 1, 2, 3], 1),
      ciBuild,
      ciPublish
    ])
  },
  scala: {
    title: t('JSONL to typed event', 'Von JSONL zum typisierten Event', 'JSONL’den tipli olaya'),
    fault: t('The producer sends a fractional level', 'Der Producer schickt ein Level mit Kommastelle', 'Üretici küsuratlı bir seviye gönderiyor'),
    question: t('Which line produces the rejection, and what should the decision contain so the event can be corrected?',
      'Welche Zeile lehnt das Event ab, und was sollte in der Entscheidung stehen, damit man es korrigieren kann?',
      'Reddi hangi satır üretiyor ve olay düzeltilebilsin diye kararda neler bulunmalı?'),
    normal: scala([readScala, parseScala, validateScala, acceptScala]),
    incident: scala([
      readScala,
      parseScala,
      frame(t('The integer check returns InvalidLevel', 'Die Prüfung auf ganze Zahlen gibt InvalidLevel zurück', 'Tam sayı kontrolü InvalidLevel döndürüyor'), t('Level 7.5 parses as JSON but fails the integer range check. The validator returns a Left describing the rejection.',
        'Level 7.5 lässt sich als JSON parsen, besteht aber die Prüfung auf ganze Zahlen im erlaubten Bereich nicht. Der Validator gibt ein Left zurück, das die Ablehnung beschreibt.',
        'Seviye 7.5 JSON olarak ayrıştırılıyor, ama tam sayı aralığı kontrolünden geçmiyor. Doğrulayıcı ret nedenini Left(InvalidLevel) olarak döndürüyor.'),
        [t('evt-042 · level 7.5', 'evt-042 · Level 7.5', 'evt-042 · seviye 7.5'), parsed, 'Left(InvalidLevel)', WAITING], [2], 2, {stop: true, line: 7}),
      frame(t('Record the quarantine decision', 'Die Quarantäne festhalten', 'Karantina kararını kaydet'), t('The rejected decision keeps the original text and the invalid_level reason so the source can be corrected.',
        'Die Ablehnung behält den Originaltext und den Grund invalid_level, damit sich die Quelle korrigieren lässt.',
        'Ret kararı özgün metni ve invalid_level nedenini saklıyor. Böylece kaynak düzeltilebiliyor.'),
        [t('evt-042 · level 7.5', 'evt-042 · Level 7.5', 'evt-042 · seviye 7.5'), parsed, 'Left(InvalidLevel)', t('Quarantined · invalid_level', 'In Quarantäne · invalid_level', 'Karantinada · invalid_level')], [3], 3, {line: 9}),
      frame(t('Read the corrected input', 'Die korrigierte Eingabe lesen', 'Düzeltilmiş girdiyi oku'), t('The producer resubmits evt-042 with integer level 7. The original quarantine entry remains an audit record.',
        'Der Producer schickt evt-042 noch einmal, jetzt mit dem ganzzahligen Level 7. Der ursprüngliche Eintrag in der Quarantäne bleibt für das Audit erhalten.',
        'Üretici evt-042’yi bu kez tam sayı olan seviye 7 ile yeniden gönderiyor. İlk karantina kaydı denetim için yerinde kalıyor.'),
        [t('evt-042 · level 7', 'evt-042 · Level 7', 'evt-042 · seviye 7'), WAITING, WAITING, WAITING], [0], 0, {line: 3}),
      parseScala,
      validateScala,
      acceptScala
    ])
  }
};
