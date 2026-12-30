import {count, said, t, write} from './lab-words.js';

const element = id => document.getElementById(id);
const set = (id, words) => write(element(id), words);
const scenario = element('scenario');
const slider = element('time-step');
const timeline = element('timeline');
const stageNames = {
  produce_ack: t('Producer acknowledgement', 'Ack an den Producer', 'Üretici onayı'),
  kafka_to_batch: t('Kafka to Spark batch', 'Kafka bis Spark-Batch', 'Kafka’dan Spark partisine'),
  batch_processing: t('Batch processing', 'Zeit im Batch', 'Parti işleme'),
  end_to_end: t('End to end', 'Ende zu Ende', 'Uçtan uca'),
};
const EVENTS = t('events', 'Events', 'olay'), RATE = t('events/s', 'Events/s', 'olay/sn');
const percentiles = ['p50', 'p95', 'p99'];
let report;
let checkpoints = [];

/** The text of a number in the language of the page. Whoever writes it into the page wraps it in a function. */
function number(value, unit = '') {
  return Number.isFinite(value) ? `${count(value, 3)}${unit ? ` ${said(unit)}` : ''}` : '—';
}

const percent = value => said(t(`${number(value)} %`, `${number(value)}\u00a0%`, `%${number(value)}`));

function isCount(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

function isMetric(value) {
  return Number.isFinite(value) && value >= 0;
}

function isLag(value) {
  return isCount(value) || (Array.isArray(value) && value.length > 0 && value.every(isCount));
}

function validRun(run) {
  return run && isCount(run.events) && run.events > 0
    && Array.isArray(run.partition_counts) && run.partition_counts.length > 0 && run.partition_counts.every(isCount)
    && run.partition_counts.reduce((accumulator, count) => accumulator + count, 0) === run.events
    && ['peak_stream_lag', 'final_stream_lag'].every(key => isCount(run[key]))
    && ['group_lag_before', 'group_lag_after'].every(key => isLag(run[key]))
    && isMetric(run.throughput_eps) && isMetric(run.error_rate) && run.error_rate <= 1
    && Object.keys(stageNames).every(key => percentiles.every(p => isMetric(run.stages_ms?.[key]?.[p])))
    && ['first_committed', 'after_restart_committed', 'duplicates', 'missing'].every(key => isCount(run.recovery?.[key]))
    && Array.isArray(run.batches) && run.batches.length > 0
    && run.batches.every(batch => ['id', 'rows', 'remaining'].every(key => isCount(batch[key])));
}

function validReport(candidate) {
  return candidate?.source === 'measured' && Number.isFinite(Date.parse(candidate.captured_at))
    && validRun(candidate.cases?.baseline) && validRun(candidate.cases?.optimized)
    && candidate.cases.baseline.events === candidate.cases.optimized.events;
}

function showDistribution(run) {
  const busiest = Math.max(...run.partition_counts);
  const share = () => percent(100 * busiest / run.events);
  set('partition-skew', () => t(`The busiest partition received ${share()} of ${number(run.events)} events.`, `Die vollste Partition bekam ${share()} der ${number(run.events)} Events.`, `En yoğun bölümün payı ${share()}. Toplam ${number(run.events)} olay var.`));
  element('partition-chart').replaceChildren(...run.partition_counts.map((events, index) => {
    const item = document.createElement('li');
    const label = document.createElement('span');
    const track = document.createElement('span');
    const bar = document.createElement('span');
    const total = document.createElement('span');
    write(label, t(`Partition ${index}`, `Partition ${index}`, `Bölüm ${index}`));
    track.className = 'track';
    track.setAttribute('aria-hidden', 'true');
    bar.className = 'bar';
    bar.style.setProperty('--size', `${100 * events / run.events}%`);
    write(total, () => number(events, EVENTS));
    track.append(bar);
    item.append(label, track, total);
    return item;
  }));
}

function showLatencies(run) {
  const rows = Object.entries(stageNames).map(([key, label]) => {
    const row = document.createElement('tr');
    const heading = document.createElement('th');
    heading.scope = 'row';
    write(heading, label);
    row.append(heading);
    for (const percentile of percentiles) {
      const cell = document.createElement('td');
      write(cell, () => number(run.stages_ms[key][percentile]));
      row.append(cell);
    }
    return row;
  });
  element('stage-latency').tBodies[0].replaceChildren(...rows);
}

function showCheckpoint(index) {
  const checkpoint = checkpoints[index];
  if (!checkpoint) return;
  slider.value = index;
  write(slider, checkpoint.label, 'aria-valuetext');
  set('checkpoint', checkpoint.detail);
  for (const button of timeline.querySelectorAll('button')) {
    if (Number(button.dataset.index) === index) button.setAttribute('aria-current', 'step');
    else button.removeAttribute('aria-current');
  }
}

function lagTotal(lag) {
  return Array.isArray(lag) ? lag.reduce((sum, count) => sum + count, 0) : lag;
}

function showTimeline(run) {
  const { first_committed, after_restart_committed, duplicates, missing } = run.recovery;
  let cumulative = 0;
  checkpoints = [];
  for (const batch of run.batches) {
    cumulative += batch.rows;
    checkpoints.push({
      label: t(`Batch ${batch.id}`, `Batch ${batch.id}`, `Parti ${batch.id}`),
      detail: () => t(`Batch ${batch.id} committed ${number(batch.rows)} rows. ${number(batch.remaining)} events remained from that query's available input.`,
        `Batch ${batch.id} hat ${number(batch.rows)} Zeilen committet. Von der Eingabe, die für diese Query bereitlag, blieben ${number(batch.remaining)} Events übrig.`,
        `Parti ${batch.id}, ${number(batch.rows)} satır commit etti. O sorgunun önündeki girdiden geriye ${number(batch.remaining)} olay kaldı.`),
    });
    if (cumulative === first_committed) {
      checkpoints.push({
        label: t('Restart query', 'Query neu starten', 'Yeniden başlatma'),
        detail: () => t(`Spark stopped after ${number(first_committed)} committed rows. The producer added the remaining ${number(run.events - first_committed)} events. Spark restarted using the same checkpoint.`,
          `Spark hielt nach ${number(first_committed)} committeten Zeilen an. Der Producer schickte die restlichen ${number(run.events - first_committed)} Events. Spark startete mit demselben Checkpoint neu.`,
          `Spark ${number(first_committed)} satır commit ettikten sonra durdu. Üretici geri kalan ${number(run.events - first_committed)} olayı ekledi. Spark aynı kontrol noktasından yeniden başladı.`),
      });
    }
  }
  checkpoints.push({
    label: t('Sink verification', 'Prüfung im Ziel', 'Hedefin kontrolü'),
    detail: () => t(`After restart: ${number(after_restart_committed)} cumulative rows. Sink comparison found ${number(duplicates)} duplicates and ${number(missing)} missing events.`,
      `Nach dem Neustart: insgesamt ${number(after_restart_committed)} Zeilen. Der Vergleich im Ziel ergab: Duplikate ${number(duplicates)}, fehlende Events ${number(missing)}.`,
      `Yeniden başladıktan sonra toplam ${number(after_restart_committed)} satır var. Hedefteki karşılaştırma ${number(duplicates)} tekrar ve ${number(missing)} eksik olay buldu.`),
  });
  slider.max = checkpoints.length - 1;
  timeline.replaceChildren(...checkpoints.map(({ label }, index) => {
    const item = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.index = index;
    write(button, label);
    button.addEventListener('click', () => showCheckpoint(index));
    item.append(button);
    return item;
  }));
  const [before, after] = [run.group_lag_before, run.group_lag_after].map(lagTotal);
  set('group-offsets', () => t(`The independent Kafka audit group’s lag went from ${number(before)} to ${number(after)} events. Spark progress was recovered from its checkpoint.`,
    `Der Rückstand der unabhängigen Prüfgruppe in Kafka lag erst bei ${number(before)}, dann bei ${number(after)} Events. Spark hat seinen Fortschritt aus dem eigenen Checkpoint wiederhergestellt.`,
    `Bağımsız Kafka denetim grubunun gecikmesi önce ${number(before)}, sonra ${number(after)} olaydı. Spark ise ilerlemesini kendi kontrol noktasından geri aldı.`));
  showCheckpoint(0);
}

function showScenario() {
  const run = report.cases[scenario.value];
  set('throughput', () => number(run.throughput_eps, RATE));
  set('peak-lag', () => number(run.peak_stream_lag, EVENTS));
  set('final-lag', () => number(run.final_stream_lag, EVENTS));
  set('error-rate', () => percent(run.error_rate * 100));
  showDistribution(run);
  showLatencies(run);
  showTimeline(run);
  const { baseline, optimized } = report.cases;
  const delta = (a, b) => {
    if (!a) return t('no relative comparison', 'nicht berechenbar', 'oran hesaplanamaz');
    const pct = 100 * (b / a - 1), size = Math.abs(pct).toFixed(1);
    return pct === 0 ? t('unchanged', 'unverändert', 'aynı') : t(`${size}% ${pct > 0 ? 'higher' : 'lower'}`, `${size.replace('.', ',')}\u00a0% ${pct > 0 ? 'höher' : 'niedriger'}`, `%${size.replace('.', ',')} daha ${pct > 0 ? 'yüksek' : 'düşük'}`);
  };
  const speed = delta(baseline.throughput_eps, optimized.throughput_eps);
  const tail = delta(baseline.stages_ms.end_to_end.p95, optimized.stages_ms.end_to_end.p95);
  set('comparison', () => t(`Skewed → balanced · Restart throughput: ${number(baseline.throughput_eps)} → ${number(optimized.throughput_eps)} events/s (${speed.en}). End-to-end P95: ${tail.en}. Which trade-off matters for your SLA?`,
    `Ungleich → gleichmäßig · Durchsatz nach dem Neustart: ${number(baseline.throughput_eps)} → ${number(optimized.throughput_eps)} Events/s (${speed.de}). P95 von Ende zu Ende: ${tail.de}. Welcher Trade-off zählt für dein SLA?`,
    `Dengesiz → dengeli · Yeniden başladıktan sonraki verim: ${number(baseline.throughput_eps)} → ${number(optimized.throughput_eps)} olay/sn (${speed.tr}). Uçtan uca P95: ${tail.tr}. Senin SLA’n için hangisi daha önemli?`));
}

async function loadReport() {
  try {
    const response = await fetch('./streaming.json');
    if (!response.ok) throw new Error('Evidence unavailable');
    const candidate = await response.json();
    if (!validReport(candidate)) throw new Error('Invalid measured evidence');
    report = candidate;
    const timestamp = new Date(report.captured_at).toISOString();
    set('report-status', t(`Measured on an isolated runner · ${timestamp} · Synthetic input · Recorded results`, `Auf einem isolierten Runner gemessen · ${timestamp} · Synthetische Eingabe · Aufgezeichnete Ergebnisse`, `Ayrı bir ortamda ölçüldü · ${timestamp} · Uydurma girdi · Kaydedilmiş sonuçlar`));
    element('results').hidden = false;
    element('recovery').hidden = false;
    element('raw-report').hidden = false;
    scenario.disabled = false;
    showScenario();
  } catch {
    element('report-status').setAttribute('data-error', '');
    set('report-status', t('Measured benchmark evidence is unavailable for this build. The pipeline and implementation are available below.',
      'Für diesen Build gibt es keinen gemessenen Nachweis. Pipeline und Code findest du weiter unten.',
      'Bu derlemede ölçümün kanıtı yok. Veri hattını ve kodunu aşağıda bulabilirsin.'));
  }
}

if (location.pathname.endsWith('/streaming')) element('operations-link').href = './operations';

scenario.addEventListener('change', showScenario);
slider.addEventListener('input', () => showCheckpoint(Number(slider.value)));
loadReport();
