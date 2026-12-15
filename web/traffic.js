const copy = {
  en: {
    purchaseLink: 'Purchase Replay', trafficLink: 'Traffic Storm', packetsLink: 'Corrupted Packets', recoveryLink: 'Frozen Pipeline', revenueLink: 'Missing Revenue', incidentLink: 'Ultimate Incident',
    context: 'Data Odyssey / Pipeline capacity', heading: 'The event queue is growing.',
    brief: 'A campaign drives traffic to 240 events per second for six seconds. Clear the queue by second 10 with at most 36 simulated cost units.',
    mode: 'Partition and consumer simulation', controls: 'Choose a response',
    settings: 'Four partitions · 90 events per consumer per second',
    workers: 'Consumers', routing: 'Routing', skewed: 'Skewed key (75% to P0)', balanced: 'Balanced keys', run: 'Run simulation',
    results: 'Recovery report', peak: 'Peak lag', remaining: 'Remaining lag', drain: 'Queue cleared',
    cost: 'Cost units', balance: 'Arrived / processed', unaccounted: 'Unaccounted records',
    lagTitle: 'Consumer lag by second',
    lagHelp: 'Select a second to inspect the backlog by partition. The amber bars mark the traffic spike.',
    details: 'How the simulation works',
    assumptions: 'Each consumer owns a distinct set of partitions. Idle consumers cannot process another consumer’s partitions. Traffic drops to 40 events per second after second 6. One consumer running for one simulation second costs one unit.',
    initial: 'Run the simulation to compare lag and cost.', pending: 'Running simulation…', error: 'Could not run the simulation. Check the local server and retry.',
    passed: 'Recovery and cost targets met. All arrivals are accounted for.',
    deadlineMiss: 'Recovery target missed. Inspect the partition holding the backlog.',
    costMiss: 'Cost target missed. Try fewer consumers.',
    unaccountedMiss: 'Record conservation failed.',
    unresolved: 'Beyond 12 s',
    tick: tick => `Second ${tick.second}: ${tick.arrivals} arrived, ${tick.processed} processed, ${tick.lag} waiting.`,
  },
  tr: {
    purchaseLink: 'Yinelenen Satın Alma', trafficLink: 'Trafik Artışı', packetsLink: 'Bozuk Paketler', recoveryLink: 'Durmuş Veri Hattı', revenueLink: 'Eksik Gelir', incidentLink: 'Birleşik Arıza',
    context: 'Data Odyssey / Veri hattı kapasitesi', heading: 'Olay kuyruğu büyüyor.',
    brief: 'Kampanya trafiği altı saniye boyunca saniyede 240 olaya çıkarıyor. Kuyruğu 10. saniyeye kadar en çok 36 simülasyon maliyet birimiyle boşalt.',
    mode: 'Bölüm ve tüketici simülasyonu', controls: 'Müdahaleyi seç',
    settings: 'Dört bölüm · Tüketici başına saniyede 90 olay',
    workers: 'Tüketici', routing: 'Dağılım', skewed: 'Dengesiz (P0’a %75)', balanced: 'Dengeli dağılım', run: 'Simülasyonu çalıştır',
    results: 'Kurtarma raporu', peak: 'En yüksek gecikme', remaining: 'Kalan kayıt', drain: 'Kuyruk boşaldı',
    cost: 'Maliyet birimi', balance: 'Gelen / işlenen', unaccounted: 'Mutabakat farkı',
    lagTitle: 'Saniyeye göre tüketici gecikmesi',
    lagHelp: 'Bölüm başına bekleyen kayıtları incelemek için bir saniye seç. Turuncu sütunlar trafik artışı dönemini gösterir.',
    details: 'Simülasyon nasıl çalışıyor?',
    assumptions: 'Her tüketici ayrı bir bölüm kümesini işler. Boşta kalan tüketici başka bir tüketicinin bölümlerini işleyemez. Trafik altıncı saniyeden sonra saniyede 40 olaya iner. Bir tüketicinin bir simülasyon saniyesi çalışması bir birime mal olur.',
    initial: 'Gecikme ve maliyeti karşılaştırmak için simülasyonu çalıştır.', pending: 'Simülasyon çalışıyor…', error: 'Simülasyon çalıştırılamadı. Yerel sunucuyu kontrol edip yeniden dene.',
    passed: 'Kurtarma ve maliyet hedefi sağlandı. Gelen kayıtların tamamı hesapta.',
    deadlineMiss: 'Kurtarma hedefi kaçırıldı. Kayıt bekleyen bölümü incele.',
    costMiss: 'Maliyet hedefi aşıldı. Daha az tüketici dene.',
    unaccountedMiss: 'Kayıt mutabakatı sağlanamadı.',
    unresolved: '12 sn içinde boşalmadı',
    tick: tick => `${tick.second}. saniye: ${tick.arrivals} geldi, ${tick.processed} işlendi, ${tick.lag} bekliyor.`,
  },
};

const byId = id => document.getElementById(id);
const form = byId('simulation');
let language = 'en';
let report;
let state = 'initial';
let activeTick = 0;

function selectTick(index) {
  activeTick = index;
  const tick = report.timeline[index];
  const numbers = new Intl.NumberFormat(language);
  byId('tick-summary').textContent = copy[language].tick(tick);
  Array.from(byId('trace').children).forEach((button, position) => {
    button.setAttribute('aria-pressed', String(position === index));
  });
  const partitions = tick.partition_lag.map((lag, partition) => {
    const item = document.createElement('div');
    item.className = 'partition';
    item.textContent = `P${partition} · ${numbers.format(lag)}`;
    return item;
  });
  byId('partition-lag').replaceChildren(...partitions);
}

function render() {
  const strings = copy[language];
  document.documentElement.lang = language;
  byId('language').lang = language === 'en' ? 'tr' : 'en';
  byId('language').textContent = language === 'en' ? 'TR' : 'EN';
  byId('language').setAttribute('aria-label', language === 'en' ? 'Türkçe' : 'English');
  document.querySelectorAll('[data-copy]').forEach(node => {
    node.textContent = strings[node.dataset.copy];
  });
  byId('measures').hidden = !report;
  byId('history').hidden = !report;
  const feedback = byId('feedback');
  if (!report) {
    feedback.textContent = strings[state];
    if (state === 'error') feedback.dataset.outcome = 'error';
    else delete feedback.dataset.outcome;
    return;
  }
  const messages = [
    !report.met_deadline && strings.deadlineMiss,
    !report.within_budget && strings.costMiss,
    report.unaccounted_records !== 0 && strings.unaccountedMiss,
  ].filter(Boolean);
  feedback.textContent = report.passed ? strings.passed : messages.join(' ');
  feedback.dataset.outcome = report.passed ? 'correct' : 'retry';
  const numbers = new Intl.NumberFormat(language);
  byId('peak').textContent = numbers.format(report.peak_lag);
  byId('remaining').textContent = numbers.format(report.final_lag);
  byId('drain').textContent = report.drain_second === null ? strings.unresolved : `${report.drain_second} ${language === 'en' ? 's' : 'sn'}`;
  byId('cost').textContent = `${report.cost_units} / 36`;
  byId('balance').textContent = `${numbers.format(report.records_arrived)} / ${numbers.format(report.records_processed)}`;
  byId('unaccounted').textContent = report.unaccounted_records;
  const ticks = report.timeline.map((tick, index) => {
    const button = document.createElement('button');
    button.type = 'button';
    if (tick.second <= 6) button.className = 'burst';
    const bar = document.createElement('span');
    bar.className = 'trace-tick';
    bar.setAttribute('aria-hidden', 'true');
    const fill = document.createElement('i');
    // A fixed axis keeps results comparable across different runs.
    fill.style.setProperty('--level', `${tick.lag / 9}%`);
    bar.append(fill);
    button.append(bar, String(tick.second));
    button.setAttribute('aria-label', strings.tick(tick));
    button.addEventListener('click', () => selectTick(index));
    return button;
  });
  byId('trace').replaceChildren(...ticks);
  selectTick(activeTick);
}

byId('language').addEventListener('click', () => {
  language = language === 'en' ? 'tr' : 'en';
  render();
});

form.addEventListener('change', () => {
  report = undefined;
  state = 'initial';
  render();
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  const controls = new URLSearchParams(new FormData(form));
  const fieldset = form.querySelector('fieldset');
  const run = form.querySelector('button');
  fieldset.disabled = true;
  run.disabled = true;
  try {
    report = undefined;
    state = 'pending';
    render();
    const response = await fetch('/api/traffic?' + controls);
    if (!response.ok) throw new Error('Request failed');
    report = await response.json();
    activeTick = report.timeline.findIndex(tick => tick.lag === report.peak_lag);
  } catch {
    report = undefined;
    state = 'error';
  } finally {
    fieldset.disabled = false;
    run.disabled = false;
    render();
  }
});

render();
