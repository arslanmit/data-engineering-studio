import {t, write} from './lab-words.js';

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

// The steps come from pipeline/reliability.py and are in English only. $1 stands for a number or an hour of the run.
const TURKISH = [
  [/^Establish a baseline$/, 'Başlangıcı kaydet'],
  [/^DuckDB verified (\d+) events across two closed UTC hours\.$/, 'DuckDB kapanmış iki UTC saatinde $1 olayı doğruladı.'],
  [/^Inject a late event$/, 'Geç bir olay ekle'],
  [/^A new arrival belongs to the previously published 11:00 UTC hour\.$/, 'Yeni gelen olay, daha önce yayımlanan 11:00 UTC saatine ait.'],
  [/^Block the stale publication$/, 'Eskimiş yayını durdur'],
  [/^The archive guard detected changed source rows and preserved the existing partition\.$/, 'Arşiv, kaynaktaki satırların değiştiğini fark etti ve eldeki bölüme dokunmadı.'],
  [/^Remove a partition$/, 'Bir bölümü kaldır'],
  [/^The 11:00 UTC partition moved aside in the disposable workspace\.$/, 'Geçici çalışma alanında 11:00 UTC bölümü kenara alındı.'],
  [/^Damage a partition$/, 'Bir bölümü boz'],
  [/^The lab changed the Parquet bytes while keeping the original manifest\.$/, 'Laboratuvar Parquet dosyasının baytlarını değiştirdi, manifest’e dokunmadı.'],
  [/^Block KPI publication$/, 'KPI yayınını durdur'],
  [/^The report stopped at (\S+) with reason missing\.$/, 'Rapor $1 saatinde durdu, çünkü bölüm yok.'],
  [/^The report stopped at (\S+) with reason checksum\.$/, 'Rapor $1 saatinde durdu, çünkü sağlama toplamı tutmuyor.'],
  [/^Backfill the affected hour$/, 'Etkilenen saati yeniden doldur'],
  [/^The bounded scheduler pass rebuilt 11:00 UTC from SQLite and kept 12:00 UTC unchanged\.$/, 'Zamanlayıcının sınırlı turu 11:00 UTC saatini SQLite’tan yeniden kurdu, 12:00 UTC saatine dokunmadı.'],
  [/^Verify recovery$/, 'Kurtarmayı doğrula'],
  [/^DuckDB matched (\d+) source events and all four KPIs across the repaired range\.$/, 'DuckDB onarılan aralıkta kaynaktaki $1 olayı ve dört KPI’ın hepsini eşleştirdi.'],
  [/^Prove idempotency$/, 'Eşsonuçluluğu kanıtla'],
  [/^Repeating the same pass changed neither partition files nor verified totals\.$/, 'Aynı turun tekrarı ne bölüm dosyalarını ne de doğrulanan toplamları değiştirdi.'],
];
function reported(words) {
  const [english, turkish] = TURKISH.find(([pattern]) => pattern.test(words)) ?? [words, words];
  return t(words, words.replace(english, turkish));
}

if (recorded) {
  set('reliability-mode', t('Recorded results from isolated Python and DuckDB runs', 'Ayrı ortamdaki Python ve DuckDB koşularından kaydedilen sonuçlar'));
  write(button, t('Replay recorded run', 'Kaydedilen koşuyu oynat'));
  write(feedback, t('Choose a scenario to replay its recorded checks.', 'Kaydedilen kontrollerini izlemek için bir senaryo seç.'));
}

function showResult(result, scenario) {
  set('events-before', result.before);
  set('events-after', result.recovered ? result.after : t('Unavailable', 'Yok'));
  set('gate-status', result.blocked ? t('Blocked', 'Durdurdu') : t('Open', 'Açık kaldı'));
  set('gate-check', result.gate === 'archive' ? t('Source snapshot', 'Kaynakla karşılaştırma') : t('DuckDB report', 'DuckDB raporu'));
  set('recovery-status', result.recovered ? t('Verified', 'Doğrulandı') : t('Failed', 'Başarısız'));
  set('retry-status', result.idempotent ? t('Unchanged', 'Değişmedi') : t('Changed', 'Değişti'));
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
    ? t('Fault detected. Verified reporting resumed and the retry left the output unchanged.', 'Hata yakalandı. Doğrulanmış rapor yeniden çıkıyor ve ikinci deneme çıktıyı değiştirmedi.')
    : t('At least one reliability check failed. Review the execution trace.', 'En az bir güvenilirlik kontrolü başarısız oldu. Aşağıdaki adımlara bak.'));
  feedback.dataset.outcome = passed ? 'correct' : 'error';
}

function clearResult() {
  trace.hidden = true;
  totals.hidden = true;
  delete feedback.dataset.outcome;
}

lab.addEventListener('change', () => {
  clearResult();
  write(feedback, recorded ? t('Replay the selected scenario to see its recorded checks.', 'Kaydedilen kontrollerini görmek için seçtiğin senaryoyu oynat.')
    : t('Run the selected scenario to inspect the result.', 'Sonucunu görmek için seçtiğin senaryoyu çalıştır.'));
});

lab.addEventListener('submit', async event => {
  event.preventDefault();
  const scenario = new FormData(lab).get('scenario');
  button.disabled = true;
  choices.disabled = true;
  clearResult();
  write(feedback, recorded ? t('Loading recorded results…', 'Kaydedilen sonuçlar yükleniyor…') : t('Verifying the isolated pipeline…', 'Ayrı ortamdaki veri hattı doğrulanıyor…'));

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
      ? t('Could not load recorded evidence. Reload the page and try again.', 'Kaydedilen kanıt yüklenemedi. Sayfayı yenile ve bir daha dene.')
      : t('Could not complete the isolated run. Check the Studio server and try again.', 'Koşu tamamlanamadı. Stüdyo’nun sunucusuna bak ve yeniden dene.'));
    feedback.dataset.outcome = 'error';
  } finally {
    choices.disabled = false;
    button.disabled = false;
  }
});

button.disabled = false;
