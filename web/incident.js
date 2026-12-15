const copy = {
  en: {
    purchaseLink: 'Purchase Replay', trafficLink: 'Traffic Storm', packetsLink: 'Corrupted Packets',
    recoveryLink: 'Frozen Pipeline', revenueLink: 'Missing Revenue', incidentLink: 'Ultimate Incident',
    context: 'Data Odyssey / Incident response', title: 'Can the revenue report go out?',
    brief: 'A traffic surge coincides with a pause, malformed packets, and a lost acknowledgement. Contain the incident and restore verified revenue.',
    source: 'Simulated workload · Seven traced synthetic payloads', controls: 'Choose a response',
    target: 'Clear the queue by second 10 within 36 simulation units',
    workers: 'Consumers', routing: 'Partition routing', skewed: 'Skewed keys', balanced: 'Balanced keys',
    policy: 'Invalid packets', quarantine: 'Quarantine with reason', discard: 'Discard silently',
    restore: 'Restart point', committed: 'Durable checkpoint', beginning: 'Full rewind', optimistic: 'Unverified offset 4',
    run: 'Run incident response', report: 'Release decision', payloads: 'Traced payloads delivered',
    sales: 'Verified sales', amount: 'Verified revenue', trace: 'Trace the seven payloads', details: 'Show quarantined packets',
    initial: 'Choose a response and run the incident.', pending: 'Running the response…',
    success: 'All four checks passed. Revenue can be released.',
    blocked: 'Revenue withheld. Review the failed checks below.',
    error: 'The local incident run failed. Check the server and retry.',
    pass: 'Pass', fail: 'Fail', withheld: 'Withheld', none: 'None',
    capacity: 'Capacity and budget', packet_accounting: 'Packet accounting',
    durable_replay: 'Durable replay', revenue_reconciliation: 'Revenue reconciliation',
    traceLine: tick => `P${tick.partition} · second ${tick.second}`,
    stats: report => ({
      capacity: `Drain: ${report.traffic.drain_second ?? 'beyond window'} · Cost: ${report.traffic.cost_units}/36 · Peak lag: ${report.traffic.peak_lag}`,
      packet_accounting: `Accepted: ${report.accepted} · Quarantined: ${report.quarantine.length} · Discarded: ${report.discarded}`,
      durable_replay: `Replayed: ${report.replayed_ids.join(', ') || 'none'} · Checkpoint: ${report.checkpoint_after ?? '—'}`,
      revenue_reconciliation: `Missing IDs: ${report.missing_ids.join(', ') || 'none'}`,
    }),
  },
  tr: {
    purchaseLink: 'Yinelenen Satın Alma', trafficLink: 'Trafik Artışı', packetsLink: 'Bozuk Paketler',
    recoveryLink: 'Durmuş Veri Hattı', revenueLink: 'Eksik Gelir', incidentLink: 'Birleşik Arıza',
    context: 'Data Odyssey / Olay müdahalesi', title: 'Gelir raporu yayımlanabilir mi?',
    brief: 'Trafik artışı sırasında akış duruyor, bozuk paketler geliyor ve bir onay kayboluyor. Arızayı yönet ve geliri doğrula.',
    source: 'Simüle trafik · İzlenen yedi sentetik paket', controls: 'Müdahaleyi seç',
    target: 'Kuyruğu 10. saniyeye kadar 36 simülasyon birimini aşmadan boşalt',
    workers: 'Tüketici', routing: 'Bölüm dağılımı', skewed: 'Dengesiz dağılım', balanced: 'Dengeli dağılım',
    policy: 'Bozuk paketler', quarantine: 'Gerekçesiyle karantinaya al', discard: 'Sessizce at',
    restore: 'Yeniden başlatma', committed: 'Kalıcı kontrol noktası', beginning: 'Baştan yeniden işle', optimistic: 'Doğrulanmamış 4. ofset',
    run: 'Müdahaleyi çalıştır', report: 'Yayın kararı', payloads: 'Teslim edilen örnek paket',
    sales: 'Doğrulanan satış', amount: 'Doğrulanan gelir', trace: 'Yedi paketin izini sür', details: 'Karantina kayıtlarını göster',
    initial: 'Müdahaleyi seçip senaryoyu çalıştır.', pending: 'Müdahale çalışıyor…',
    success: 'Dört kontrol de geçti. Gelir yayımlanabilir.',
    blocked: 'Gelir bekletildi. Başarısız kontrolleri aşağıdan incele.',
    error: 'Senaryo çalıştırılamadı. Yerel sunucuyu kontrol edip yeniden dene.',
    pass: 'Geçti', fail: 'Başarısız', withheld: 'Bekletildi', none: 'Yok',
    capacity: 'Kapasite ve bütçe', packet_accounting: 'Paket mutabakatı',
    durable_replay: 'Kalıcı kayıttan tekrar işleme', revenue_reconciliation: 'Gelir mutabakatı',
    traceLine: tick => `P${tick.partition} · ${tick.second}. saniye`,
    stats: report => ({
      capacity: `Kuyruk boşaldı: ${report.traffic.drain_second ?? 'süre doldu'} · Maliyet: ${report.traffic.cost_units}/36 · En yüksek gecikme: ${report.traffic.peak_lag}`,
      packet_accounting: `Kabul: ${report.accepted} · Karantina: ${report.quarantine.length} · Atılan: ${report.discarded}`,
      durable_replay: `Tekrar: ${report.replayed_ids.join(', ') || 'yok'} · Kontrol noktası: ${report.checkpoint_after ?? '—'}`,
      revenue_reconciliation: `Eksik kimlik: ${report.missing_ids.join(', ') || 'yok'}`,
    }),
  },
};

const byId = id => document.getElementById(id);
const form = byId('incident');
let language = 'en';
let state = 'initial';
let report;

function render() {
  const strings = copy[language];
  document.documentElement.lang = language;
  const toggle = byId('language');
  toggle.lang = language === 'en' ? 'tr' : 'en';
  toggle.textContent = language === 'en' ? 'TR' : 'EN';
  toggle.setAttribute('aria-label', language === 'en' ? 'Türkçe' : 'English');
  document.querySelectorAll('[data-copy]').forEach(node => {
    node.textContent = strings[node.dataset.copy];
  });
  const feedback = byId('feedback');
  feedback.textContent = strings[state];
  if (state === 'success') feedback.dataset.outcome = 'correct';
  else if (state === 'blocked' || state === 'error') feedback.dataset.outcome = 'retry';
  else delete feedback.dataset.outcome;
  for (const panel of ['totals', 'gates', 'trace']) byId(panel).hidden = !report;
  if (!report) return;

  const money = new Intl.NumberFormat(language === 'en' ? 'en-US' : 'tr-TR', {
    style: 'currency', currency: 'USD', currencyDisplay: language === 'en' ? 'symbol' : 'code',
  });
  byId('payloads').textContent = `${report.delivered_payloads} / ${report.expected_payloads}`;
  byId('sales').textContent = report.sales ?? '—';
  byId('amount').textContent = report.release ? money.format(report.revenue_cents / 100) : strings.withheld;
  const stats = strings.stats(report);
  const gates = Object.entries(report.gates).map(([key, pass]) => {
    const row = document.createElement('li');
    row.dataset.gate = key;
    row.dataset.pass = String(pass);
    const label = document.createElement('strong');
    label.textContent = `${strings[key]} · ${strings[pass ? 'pass' : 'fail']}`;
    row.append(label, stats[key]);
    return row;
  });
  byId('gates').replaceChildren(...gates);
  const trace = report.traffic.traced_deliveries.map(tick => {
    const row = document.createElement('div');
    row.textContent = `#${tick.offset} · ${strings.traceLine(tick)}`;
    return row;
  });
  byId('trace-list').replaceChildren(...trace);
  byId('quarantine-log').textContent = report.quarantine.length
    ? report.quarantine.map(row => `#${row.offset} · ${row.reason}\n${row.raw}`).join('\n\n')
    : strings.none;
}

byId('language').addEventListener('click', () => {
  language = language === 'en' ? 'tr' : 'en';
  render();
});
form.addEventListener('change', () => {
  state = 'initial';
  report = undefined;
  render();
});
form.addEventListener('submit', async event => {
  event.preventDefault();
  const query = new URLSearchParams(new FormData(form));
  const controls = [form.querySelector('fieldset'), form.querySelector('button')];
  controls.forEach(control => { control.disabled = true; });
  report = undefined;
  state = 'pending';
  render();
  try {
    const response = await fetch('/api/incident?' + query);
    if (!response.ok) throw new Error('Incident run failed');
    report = await response.json();
    state = report.release ? 'success' : 'blocked';
  } catch {
    state = 'error';
  } finally {
    controls.forEach(control => { control.disabled = false; });
    render();
  }
});
render();
