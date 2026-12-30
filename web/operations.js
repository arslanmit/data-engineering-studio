import {count, glue, reporter, said, t, write} from './lab-words.js';

const element = id => document.getElementById(id);
const set = (id, words) => write(element(id), words);
const recorded = location.pathname.endsWith('/operations.html');
const button = element('run-measurement');
const feedback = element('measurement-status');
const scenario = element('scenario');
const slider = element('time-step');
const timeline = element('timeline');
const action = {
  slow_consumer: t('Restore drain capacity, then check whether lag returns to zero while throughput keeps up with incoming events.',
    'Stelle die Kapazität zum Abarbeiten wieder her. Prüfe dann, ob der Rückstand auf null zurückgeht und der Durchsatz mit den neuen Events mithält.',
    'Kuyruğu eritecek kapasiteyi geri getir. Sonra gecikmenin sıfıra dönüp dönmediğine ve verimin gelen olaylara yetişip yetişmediğine bak.'),
  stale_source: t('Investigate upstream delivery and verify that the latest committed event becomes fresh again when input resumes.',
    'Untersuche, warum die Quelle nicht liefert. Prüfe, ob das zuletzt committete Event wieder aktuell ist, sobald neue Daten kommen.',
    'Kaynağın neden göndermediğini araştır. Girdi yeniden başlayınca commit edilen son olayın yine taze olduğunu doğrula.'),
};
// The report comes from pipeline/operations.py and has these words in English only.
const TWINS = [
  t('Consumer slowdown and recovery', 'Consumer wird langsamer', 'Tüketici yavaşlıyor'),
  t('Upstream delivery stalls', 'Die Quelle stockt', 'Kaynaktan veri gelmiyor'),
  t('Input rate stayed flat while consumer capacity fell. The queue grew and older events took longer to reach the consumer. Restored capacity above the input rate cleared the backlog.',
    'Der Eingang blieb gleich, aber die Kapazität des Consumers sank. Die Queue wuchs, und ältere Events kamen später beim Consumer an. Erst als die Kapazität wieder über dem Eingang lag, baute sich der Rückstau ab.',
    'Girdi hızı aynı kaldı ama tüketicinin kapasitesi düştü. Kuyruk büyüdü ve eski olaylar tüketiciye daha geç ulaştı. Kapasite girdi hızının üstüne çıkınca kuyruk eridi.'),
  t('The source stopped producing events while consumer capacity stayed available. Lag remained at zero even as published data grew stale. Delivery resumed after the source recovered.',
    'Die Quelle erzeugte keine Events mehr. Der Consumer hatte weiter freie Kapazität. Der Rückstand blieb bei null, während die veröffentlichten Daten veralteten. Als die Quelle wieder lief, kamen auch wieder Events an.',
    'Tüketicinin kapasitesi yerindeyken kaynak olay üretmeyi bıraktı. Yayımlanan veri eskidi ama gecikme sıfırda kaldı. Kaynak toparlanınca veri yeniden gelmeye başladı.'),
  t('Baseline', 'Normalzustand', 'Normal durum'),
  t('Consumer slows', 'Consumer bremst ab', 'Tüketici yavaşlıyor'),
  t('Queue grows', 'Queue wächst', 'Kuyruk büyüyor'),
  t('Capacity restored', 'Kapazität zurück', 'Kapasite geri geldi'),
  t('Backlog cleared', 'Rückstau abgebaut', 'Kuyruk eridi'),
  t('Recovered', 'Erholt', 'Toparlandı'),
  t('Source pauses', 'Quelle pausiert', 'Kaynak duruyor'),
  t('Freshness warning', 'Daten werden alt', 'Tazelik uyarısı'),
  t('Source still paused', 'Quelle pausiert noch', 'Kaynak hâlâ duruyor'),
  t('Freshness breach', 'Daten zu alt', 'Tazelik sınırı aşıldı'),
  t('Delivery resumes', 'Quelle liefert wieder', 'Veri yeniden geliyor'),
  t('Data freshness exceeded the SLO', 'Die Daten sind älter, als das SLO erlaubt', 'Verinin yaşı SLO sınırını aştı'),
  t('Consumer lag exceeded the SLO', 'Der Rückstand ist größer, als das SLO erlaubt', 'Tüketici gecikmesi SLO sınırını aştı'),
  t('P95 latency exceeded the SLO', 'Die P95-Latenz ist höher, als das SLO erlaubt', 'P95 gecikme süresi SLO sınırını aştı'),
  t('One or more consumer commits failed', 'Mindestens ein Commit des Consumers schlug fehl', 'Tüketicinin en az bir commit’i başarısız oldu'),
  t('Healthy', 'Gesund', 'Sağlıklı'),
  t('Degraded', 'Warnung', 'Aksıyor'),
  t('Critical', 'Kritisch', 'Kritik'),
];
const reported = reporter(TWINS);
const SECONDS = t('s', 's', 'sn'), EVENTS = t('events', 'Events', 'olay'), RATE = t('events/s', 'Events/s', 'olay/sn');
let report;

const metric = (value, unit) => () => Number.isFinite(value) ? `${count(value, 3)} ${said(unit)}` : '—';

function healthLabel(value) {
  return reported(value.charAt(0).toUpperCase() + value.slice(1));
}

function showMetrics(prefix, sample) {
  set(`${prefix}-freshness`, metric(sample.freshness_s, SECONDS));
  set(`${prefix}-lag`, metric(sample.lag, EVENTS));
  set(`${prefix}-throughput`, metric(sample.throughput_eps, RATE));
  for (const percentile of ['p50', 'p95', 'p99']) {
    set(`${prefix}-${percentile}`, metric(sample.latency_ms[percentile], 'ms'));
  }
}

function showMeasurement(measured) {
  showMetrics('measured', measured);
  set('measured-health', healthLabel(measured.health));
  element('measured-alerts').hidden = measured.alerts.length === 0;
  set('measured-alerts', () => measured.alerts.map(message => said(reported(message))).join(' · '));
  set('measured-peak', metric(measured.peak_lag, EVENTS));
  const captured = new Date(measured.captured_at).toISOString();
  const capture = recorded ? t('Build-time measurement', 'Beim Build gemessen', 'Derleme sırasında ölçüldü') : t('Measurement completed', 'Messung fertig', 'Ölçüm tamamlandı');
  write(feedback, glue(capture, ` · ${captured} · `, t(`${measured.events} events committed.`, `${measured.events} Events committet.`, `${measured.events} olay commit edildi.`)));
  element('measured-metrics').hidden = false;
  set('measured-samples', () => t(`${measured.samples} latency samples · ${measured.attempts} attempts · ${count(measured.error_rate * 100, 3)} % errors.`,
    `${measured.samples} Latenz-Messwerte · ${measured.attempts} Versuche · ${count(measured.error_rate * 100, 3)}\u00a0% Fehler.`,
    `${measured.samples} süre örneği · ${measured.attempts} deneme · %${count(measured.error_rate * 100, 3)} hata.`));
  const rows = [[t('Queue', 'Queue', 'Kuyruk'), measured.stages_ms.queue], [t('Processing', 'Verarbeitung', 'İşleme'), measured.stages_ms.processing]];
  element('measured-stages').replaceChildren(...rows.map(([name, latencies]) => {
    const row = document.createElement('tr');
    const label = document.createElement('th');
    label.scope = 'row';
    write(label, name);
    row.append(label);
    for (const percentile of ['p50', 'p95', 'p99']) {
      const cell = document.createElement('td');
      write(cell, metric(latencies[percentile], 'ms'));
      row.append(cell);
    }
    return row;
  }));
  element('stage-measurements').hidden = false;
}

function showWindow(index) {
  const window = report.simulations[scenario.value].timeline[index], stage = reported(window.stage);
  slider.value = index;
  write(slider, glue(t(`Second ${window.second}`, `Sekunde ${window.second}`, `${window.second}. saniye`), ', ', stage), 'aria-valuetext');
  set('time-label', t(`t+${window.second}s`, `t+${window.second} s`, `t+${window.second} sn`));
  set('stage', stage);
  const health = element('pipeline-health');
  write(health, healthLabel(window.health));
  health.toggleAttribute('data-alert', window.alerts.length > 0);
  showMetrics('sim', window);
  set('sim-arrivals', metric(window.arrivals, RATE));
  set('sim-capacity', metric(window.capacity, RATE));
  const alerts = window.alerts.length ? window.alerts.map(reported) : [t('No active alerts', 'Keine aktiven Alarme', 'Açık uyarı yok')];
  element('alerts').replaceChildren(...alerts.map(message => write(document.createElement('li'), message)));
  for (const item of timeline.querySelectorAll('button')) {
    if (Number(item.dataset.index) === index) item.setAttribute('aria-current', 'step');
    else item.removeAttribute('aria-current');
  }
}

const targetSummary = ({met, good, eligible, percent, target}) => () => t(
  `${met ? 'Met' : 'Missed'} · ${good}/${eligible} good windows · ${percent}% vs. ${target}% target`,
  `${met ? 'Erreicht' : 'Verfehlt'} · ${good}/${eligible} gute Fenster · ${count(percent)}\u00a0%, Ziel ${count(target)}\u00a0%`,
  `${met ? 'Tutturuldu' : 'Kaçırıldı'} · ${good}/${eligible} iyi pencere · %${count(percent)}, hedef %${count(target)}`);

function showScenario() {
  const incident = report.simulations[scenario.value];
  // Both incidents share one scale. Otherwise a small queue would look like a large one.
  const peak = Math.max(1, ...Object.values(report.simulations).flatMap(({timeline}) => timeline.map(window => window.lag)));
  slider.max = incident.timeline.length - 1;
  timeline.replaceChildren(...incident.timeline.map((window, index) => {
    const item = document.createElement('li');
    const step = document.createElement('button');
    const track = document.createElement('span');
    const bar = document.createElement('span');
    const label = document.createElement('span');
    step.type = 'button';
    step.dataset.index = index;
    step.toggleAttribute('data-alert', window.alerts.length > 0);
    const stage = reported(window.stage);
    write(step, glue(t(`Second ${window.second}`, `Sekunde ${window.second}`, `${window.second}. saniye`), ', ', stage, ', ', t(`lag ${window.lag}`, `Rückstand ${window.lag}`, `gecikme ${window.lag}`)), 'aria-label');
    track.className = 'bar-track';
    track.setAttribute('aria-hidden', 'true');
    bar.className = 'bar';
    bar.style.setProperty('--lag-height', `${window.lag / peak * 100}%`);
    track.style.setProperty('--limit', `${report.thresholds.lag / peak * 100}%`);
    write(label, t(`+${window.second}s`, `+${window.second} s`, `+${window.second} sn`));
    track.append(bar);
    step.append(track, label);
    step.addEventListener('click', () => showWindow(index));
    item.append(step);
    return item;
  }));
  const thresholds = report.thresholds;
  set('thresholds', t(`The SLO requires freshness ≤ ${thresholds.freshness_s} s, lag ≤ ${thresholds.lag} events and observed P95 ≤ ${thresholds.p95_ms} ms. The example SLA allows freshness up to ${thresholds.sla_freshness_s} s.`,
    `Das SLO verlangt: Daten höchstens ${thresholds.freshness_s} s alt, Rückstand ≤ ${thresholds.lag} Events und beobachtetes P95 ≤ ${thresholds.p95_ms} ms. Im Beispiel-SLA dürfen die Daten bis zu ${thresholds.sla_freshness_s} s alt sein.`,
    `SLO’ya göre verinin yaşı ≤ ${thresholds.freshness_s} sn, gecikme ≤ ${thresholds.lag} olay ve gözlenen P95 ≤ ${thresholds.p95_ms} ms olmalı. Örnek SLA, verinin ${thresholds.sla_freshness_s} saniyeye kadar eskimesine izin verir.`));
  set('slo', targetSummary(incident.slo));
  set('sla', targetSummary(incident.sla));
  set('root-cause', reported(incident.root_cause));
  set('next-step', action[scenario.value]);
  element('diagnosis').open = false;
  showWindow(0);
}

async function loadReport() {
  button.disabled = true;
  feedback.removeAttribute('data-error');
  element('measured-metrics').hidden = true;
  element('stage-measurements').hidden = true;
  element('simulation').hidden = true;
  write(feedback, recorded ? t('Loading the published build capture…', 'Lädt die veröffentlichte Aufzeichnung …', 'Yayımlanan derleme kaydı yükleniyor…') : t('Measuring the isolated pipeline…', 'Misst die isolierte Pipeline …', 'Ayrı ortamdaki veri hattı ölçülüyor…'));

  try {
    const response = recorded
      ? await fetch('./operations.json')
      : await fetch('./api/operations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: '{}',
      });
    if (!response.ok) throw new Error('Report request failed');
    const payload = await response.json();
    const incidents = Object.entries(payload.simulations);
    if (payload.measured.source !== 'measured' || !incidents.length
      || incidents.some(([, incident]) => incident.source !== 'simulation' || !incident.timeline.length)) {
      throw new Error('Invalid report origins or empty timeline');
    }
    report = payload;
    const previous = scenario.value;
    scenario.replaceChildren(...incidents.map(([id, incident]) => write(new Option('', id), reported(incident.title))));
    if (Object.hasOwn(report.simulations, previous)) scenario.value = previous;
    showMeasurement(report.measured);
    showScenario();
    element('simulation').hidden = false;
  } catch {
    element('measured-metrics').hidden = true;
    element('stage-measurements').hidden = true;
    element('simulation').hidden = true;
    write(feedback, recorded
      ? t('Could not load the build capture. Reload the evidence to try again.', 'Die Aufzeichnung ließ sich nicht laden. Lade den Nachweis neu, um es noch einmal zu versuchen.', 'Derleme kaydı yüklenemedi. Yeniden denemek için kanıtı bir daha yükle.')
      : t('Could not complete the isolated measurement. Check the Studio server and try again.', 'Die isolierte Messung wurde nicht fertig. Prüfe den Server des Studios und versuch es noch einmal.', 'Ölçüm tamamlanamadı. Stüdyo’nun sunucusuna bak ve yeniden dene.'));
    feedback.setAttribute('data-error', '');
  } finally {
    button.disabled = false;
  }
}

scenario.addEventListener('change', showScenario);
slider.addEventListener('input', () => showWindow(Number(slider.value)));
button.addEventListener('click', loadReport);
button.disabled = false;
if (recorded) {
  write(button, t('Reload published evidence', 'Nachweis neu laden', 'Yayımlanan kanıtı yeniden yükle'));
  loadReport();
}
