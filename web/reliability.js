import {reporter, t, write} from './lab-words.js';

const lab = document.getElementById('reliability');
const button = lab.querySelector('button[type="submit"]');
const choices = lab.querySelector('fieldset');
const feedback = document.getElementById('feedback');
const totals = document.getElementById('reliability-totals');
const trace = document.getElementById('reliability-trace');
const recorded = location.pathname.endsWith('/reliability.html');
const set = (id, words) => write(document.getElementById(id), words);

const lessons = {
  late: {
    concept: t('The event timestamp determines the partition. An arrival after closing still belongs to its original UTC hour. The scheduler detects a source snapshot mismatch and the lab rebuilds that hour.',
      'Der Zeitstempel des Events bestimmt die Partition. Auch wenn es nach dem Abschluss ankommt, gehört es zu seiner ursprünglichen UTC-Stunde. Der Scheduler merkt, dass Archiv und Quelle nicht mehr übereinstimmen, und das Labor baut diese Stunde neu auf.',
      'Bölümü olayın zaman damgası belirler. Saat kapandıktan sonra gelen olay yine kendi UTC saatine aittir. Zamanlayıcı, arşiv ile kaynağın birbirini tutmadığını fark eder ve laboratuvar o saati yeniden kurar.'),
    code: [
      'append_late_event_to_source()',
      'check = cycle(source, archive_root, now=boundary, lookback=2)',
      'if check detects a source snapshot mismatch:',
      '    rebuild_only_the_affected_hour_from_source()',
      'assert report(archive_root, start, end) matches the source',
      'assert retry leaves the verified output unchanged',
    ].join('\n'),
  },
  missing: {
    concept: t('The report requires a complete time range. An omitted hour could make a partial total look valid. The quality gate blocks the range until the scheduler backfills the missing hour.',
      'Der Bericht braucht einen lückenlosen Zeitraum. Fehlt eine Stunde, könnte eine Teilsumme richtig aussehen. Das Quality Gate sperrt den Zeitraum, bis der Scheduler die fehlende Stunde per Backfill gefüllt hat.',
      'Rapor eksiksiz bir zaman aralığı ister. Atlanan bir saat, eksik bir toplamı doğru gibi gösterebilir. Zamanlayıcı eksik saati yeniden doldurana kadar kalite kapısı bu aralığı durdurur.'),
    code: [
      'remove_one_partition_from_the_lab_archive()',
      'expect PartitionError from report(archive_root, start, end)',
      'cycle(source, archive_root, now=boundary, lookback=2)',
      'assert report(archive_root, start, end) matches the source',
      'assert retry leaves the verified output unchanged',
    ].join('\n'),
  },
  corrupt: {
    concept: t('A checksum detects changes to a Parquet file after publication. The recovery step moves the damaged partition aside and rebuilds it from source records before allowing the report.',
      'Eine Prüfsumme erkennt, ob sich eine Parquet-Datei nach der Veröffentlichung geändert hat. Die Wiederherstellung legt die beschädigte Partition zur Seite und baut sie aus den Quelldaten neu auf. Erst dann gibt sie den Bericht frei.',
      'Yayımlandıktan sonra değişen bir Parquet dosyasını sağlama toplamı (checksum) yakalar. Kurtarma adımı bozuk bölümü kenara alır ve kaynak kayıtlardan yeniden kurar. Rapor ancak ondan sonra çıkar.'),
    code: [
      'damage_a_parquet_file_in_the_lab_archive()',
      'expect PartitionError from report(archive_root, start, end)',
      'quarantine_the_affected_partition()',
      'cycle(source, archive_root, now=boundary, lookback=2)',
      'assert report(archive_root, start, end) matches the source',
      'assert retry leaves the verified output unchanged',
    ].join('\n'),
  },
};

// The steps come from pipeline/reliability.py and are in English only. {} stands for a number or an hour of the run.
const reported = reporter([
  t('Establish a baseline', 'Ausgangslage festhalten', 'Başlangıcı kaydet'),
  t('DuckDB verified {} events across two closed UTC hours.', 'DuckDB hat {} Events in zwei abgeschlossenen UTC-Stunden geprüft.', 'DuckDB kapanmış iki UTC saatinde {} olayı doğruladı.'),
  t('Inject a late event', 'Verspätetes Event einbauen', 'Geç bir olay ekle'),
  t('A new arrival belongs to the previously published 11:00 UTC hour.', 'Ein neues Event gehört zur Stunde 11:00 UTC, die schon veröffentlicht ist.', 'Yeni gelen olay, daha önce yayımlanan 11:00 UTC saatine ait.'),
  t('Block the stale publication', 'Veraltete Veröffentlichung sperren', 'Eskimiş yayını durdur'),
  t('The archive guard detected changed source rows and preserved the existing partition.', 'Die Archivprüfung hat geänderte Zeilen in der Quelle erkannt und die vorhandene Partition nicht angetastet.', 'Arşiv, kaynaktaki satırların değiştiğini fark etti ve eldeki bölüme dokunmadı.'),
  t('Remove a partition', 'Partition entfernen', 'Bir bölümü kaldır'),
  t('The 11:00 UTC partition moved aside in the disposable workspace.', 'Die Partition 11:00 UTC liegt jetzt abseits im Wegwerf-Workspace.', 'Geçici çalışma alanında 11:00 UTC bölümü kenara alındı.'),
  t('Damage a partition', 'Partition beschädigen', 'Bir bölümü boz'),
  t('The lab changed the Parquet bytes while keeping the original manifest.', 'Das Labor hat Bytes der Parquet-Datei geändert und das ursprüngliche Manifest behalten.', 'Laboratuvar Parquet dosyasının baytlarını değiştirdi, manifest’e dokunmadı.'),
  t('Block KPI publication', 'KPIs zurückhalten', 'KPI yayınını durdur'),
  t('The report stopped at {} with reason missing.', 'Der Bericht hat bei {} angehalten, weil die Partition fehlt.', 'Rapor {} saatinde durdu, çünkü bölüm yok.'),
  t('The report stopped at {} with reason checksum.', 'Der Bericht hat bei {} angehalten, weil die Prüfsumme nicht stimmt.', 'Rapor {} saatinde durdu, çünkü sağlama toplamı tutmuyor.'),
  t('Backfill the affected hour', 'Betroffene Stunde per Backfill füllen', 'Etkilenen saati yeniden doldur'),
  t('The bounded scheduler pass rebuilt 11:00 UTC from SQLite and kept 12:00 UTC unchanged.',
    'Der begrenzte Durchgang des Schedulers hat 11:00 UTC aus SQLite neu aufgebaut und 12:00 UTC nicht verändert.',
    'Zamanlayıcının sınırlı turu 11:00 UTC saatini SQLite’tan yeniden kurdu, 12:00 UTC saatine dokunmadı.'),
  t('Verify recovery', 'Wiederherstellung prüfen', 'Kurtarmayı doğrula'),
  t('DuckDB matched {} source events and all four KPIs across the repaired range.', 'DuckDB stimmt im reparierten Zeitraum mit {} Events der Quelle und allen vier KPIs überein.', 'DuckDB onarılan aralıkta kaynaktaki {} olayı ve dört KPI’ın hepsini eşleştirdi.'),
  t('Prove idempotency', 'Idempotenz beweisen', 'Eşsonuçluluğu kanıtla'),
  t('Repeating the same pass changed neither partition files nor verified totals.', 'Derselbe Durchgang noch einmal: Weder die Dateien der Partitionen noch die geprüften Summen haben sich geändert.', 'Aynı turun tekrarı ne bölüm dosyalarını ne de doğrulanan toplamları değiştirdi.'),
]);

if (recorded) {
  set('reliability-mode', t('Recorded results from isolated Python and DuckDB runs', 'Aufgezeichnete Ergebnisse aus isolierten Läufen mit Python und DuckDB', 'Ayrı ortamdaki Python ve DuckDB koşularından kaydedilen sonuçlar'));
  write(button, t('Replay recorded run', 'Aufzeichnung abspielen', 'Kaydedilen koşuyu oynat'));
  write(feedback, t('Choose a scenario to replay its recorded checks.', 'Wähle ein Szenario und spiele seine aufgezeichneten Prüfungen ab.', 'Kaydedilen kontrollerini izlemek için bir senaryo seç.'));
}

function showResult(result, scenario) {
  set('events-before', result.before);
  set('events-after', result.recovered ? result.after : t('Unavailable', 'Kein Wert', 'Yok'));
  set('gate-status', result.blocked ? t('Blocked', 'Gesperrt', 'Durdurdu') : t('Open', 'Offen', 'Açık kaldı'));
  set('gate-check', result.gate === 'archive' ? t('Source snapshot', 'Vergleich mit der Quelle', 'Kaynakla karşılaştırma') : t('DuckDB report', 'DuckDB-Bericht', 'DuckDB raporu'));
  set('recovery-status', result.recovered ? t('Verified', 'Geprüft', 'Doğrulandı') : t('Failed', 'Fehlgeschlagen', 'Başarısız'));
  set('retry-status', result.idempotent ? t('Unchanged', 'Unverändert', 'Değişmedi') : t('Changed', 'Geändert', 'Değişti'));
  document.getElementById('lab-steps').replaceChildren(...result.steps.map(step => {
    const item = document.createElement('li');
    const title = document.createElement('strong');
    const detail = document.createElement('p');
    write(title, reported(step.title));
    write(detail, reported(step.detail));
    item.append(title, detail);
    return item;
  }));
  set('lab-concept', lessons[scenario].concept);
  document.getElementById('lab-code').textContent = lessons[scenario].code;
  totals.hidden = false;
  trace.hidden = false;

  const passed = result.blocked && result.recovered && result.idempotent;
  write(feedback, passed
    ? t('Fault detected. Verified reporting resumed and the retry left the output unchanged.', 'Fehler erkannt. Der geprüfte Bericht läuft wieder, und der neue Versuch hat am Ergebnis nichts geändert.', 'Hata yakalandı. Doğrulanmış rapor yeniden çıkıyor ve ikinci deneme çıktıyı değiştirmedi.')
    : t('At least one reliability check failed. Review the execution trace.', 'Mindestens eine Prüfung ist fehlgeschlagen. Sieh dir unten die einzelnen Schritte an.', 'En az bir güvenilirlik kontrolü başarısız oldu. Aşağıdaki adımlara bak.'));
  feedback.dataset.outcome = passed ? 'correct' : 'error';
}

function clearResult() {
  trace.hidden = true;
  totals.hidden = true;
  delete feedback.dataset.outcome;
}

lab.addEventListener('change', () => {
  clearResult();
  write(feedback, recorded ? t('Replay the selected scenario to see its recorded checks.', 'Spiele das gewählte Szenario ab, um seine aufgezeichneten Prüfungen zu sehen.', 'Kaydedilen kontrollerini görmek için seçtiğin senaryoyu oynat.')
    : t('Run the selected scenario to inspect the result.', 'Starte das gewählte Szenario, um das Ergebnis zu sehen.', 'Sonucunu görmek için seçtiğin senaryoyu çalıştır.'));
});

lab.addEventListener('submit', async event => {
  event.preventDefault();
  const scenario = new FormData(lab).get('scenario');
  button.disabled = true;
  choices.disabled = true;
  clearResult();
  write(feedback, recorded ? t('Loading recorded results…', 'Lädt aufgezeichnete Ergebnisse …', 'Kaydedilen sonuçlar yükleniyor…') : t('Verifying the isolated pipeline…', 'Prüft die isolierte Pipeline …', 'Ayrı ortamdaki veri hattı doğrulanıyor…'));

  try {
    const response = recorded
      ? await fetch('./reliability.json')
      : await fetch('./api/reliability', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scenario }),
      });
    if (!response.ok) throw new Error('Reliability results unavailable');
    const payload = await response.json();
    const result = recorded ? payload[scenario] : payload;
    if (result?.scenario !== scenario || !Array.isArray(result.steps)) throw new Error('Invalid scenario result');
    showResult(result, scenario);
  } catch {
    clearResult();
    write(feedback, recorded
      ? t('Could not load recorded evidence. Reload the page and try again.', 'Der aufgezeichnete Nachweis ließ sich nicht laden. Lade die Seite neu und versuch es noch einmal.', 'Kaydedilen kanıt yüklenemedi. Sayfayı yenile ve bir daha dene.')
      : t('Could not complete the isolated run. Check the Studio server and try again.', 'Der isolierte Lauf wurde nicht fertig. Prüfe den Server des Studios und versuch es noch einmal.', 'Koşu tamamlanamadı. Stüdyo’nun sunucusuna bak ve yeniden dene.'));
    feedback.dataset.outcome = 'error';
  } finally {
    choices.disabled = false;
    button.disabled = false;
  }
});

button.disabled = false;
