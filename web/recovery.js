const copy = {
  en: {
    purchaseLink: 'Purchase Replay', trafficLink: 'Traffic Storm', packetsLink: 'Corrupted Packets', recoveryLink: 'Frozen Pipeline', revenueLink: 'Missing Revenue', incidentLink: 'Ultimate Incident',
    context: 'Data Odyssey / Recovery', title: 'The sale posted. Its receipt never arrived.',
    brief: 'The ledger contains three sales, but the durable checkpoint is 2. Choose how to restart the stream and verify the revenue.',
    source: 'Synthetic sales · Local SQLite ledger', controls: 'Pick a restart point', choose: 'Choose the last completed offset',
    committed: 'Durable checkpoint', beginning: 'Full rewind', optimistic: 'Assume processing reached offset 4',
    run: 'Restart and verify', report: 'Recovery report', checkpoint: 'Checkpoint before / after',
    replayed: 'Duplicate deliveries', coverage: 'Observed / expected IDs', revenue: 'Verified revenue',
    trace: 'Reconcile the source with the ledger', code: 'Show checkpoint code',
    initial: 'Select a restart point to test recovery.', pending: 'Reopening the ledger and replaying the stream…',
    correct: 'All source IDs matched. Replayed sales did not change revenue.',
    retry: 'Source coverage is incomplete. Revenue stays blocked.',
    error: 'Recovery could not run. Check the local server and retry.',
    blocked: 'Blocked', missing: 'Missing from ledger', duplicate: 'Replayed · counted once',
    persisted: 'Written before restart', recovered: 'Written after restart',
  },
  tr: {
    purchaseLink: 'Yinelenen Satın Alma', trafficLink: 'Trafik Artışı', packetsLink: 'Bozuk Paketler', recoveryLink: 'Durmuş Veri Hattı', revenueLink: 'Eksik Gelir', incidentLink: 'Birleşik Arıza',
    context: 'Data Odyssey / Kurtarma', title: 'Kayıt yazıldı. Onay ulaşmadı.',
    brief: 'Satış defterinde üç kayıt var, ancak kalıcı kontrol noktası 2. Hattı nereden başlatacağını seç ve geliri doğrula.',
    source: 'Sentetik satışlar · Yerel SQLite defteri', controls: 'Yeniden başlatma noktası', choose: 'Tamamlandığı varsayılan son kayıt sırasını seç',
    committed: 'Kalıcı kontrol noktası', beginning: 'Baştan yeniden işle', optimistic: 'Dördüncü kaydın tamamlandığını varsay',
    run: 'Yeniden başlat ve doğrula', report: 'Kurtarma raporu', checkpoint: 'Kontrol noktası önce / sonra',
    replayed: 'Tekrar teslimler', coverage: 'Görülen / beklenen kimlik', revenue: 'Doğrulanmış gelir',
    trace: 'Kaynak ve satış defterini karşılaştır', code: 'Kontrol noktası kodunu göster',
    initial: 'Kurtarmayı denemek için bir başlangıç noktası seç.', pending: 'Satış defteri açılıyor ve kayıtlar yeniden işleniyor…',
    correct: 'Tüm kaynak kimlikleri eşleşti. Tekrar teslimler geliri değiştirmedi.',
    retry: 'Kaynak kayıtları eksik. Gelir doğrulaması engellendi.',
    error: 'Kurtarma çalıştırılamadı. Yerel sunucuyu kontrol edip yeniden dene.',
    blocked: 'Engellendi', missing: 'Satış defterinde eksik', duplicate: 'Tekrar ulaştı · bir kez sayıldı',
    persisted: 'Yeniden başlatmadan önce yazıldı', recovered: 'Yeniden başlatmadan sonra yazıldı',
  },
};

const byId = id => document.getElementById(id);
const form = byId('recovery');
let language = 'en';
let state = 'initial';
let report;

function render() {
  const strings = copy[language];
  document.documentElement.lang = language;
  byId('language').lang = language === 'en' ? 'tr' : 'en';
  byId('language').textContent = language === 'en' ? 'TR' : 'EN';
  byId('language').setAttribute('aria-label', language === 'en' ? 'Türkçe' : 'English');
  document.querySelectorAll('[data-copy]').forEach(node => {
    node.textContent = strings[node.dataset.copy];
  });
  const feedback = byId('feedback');
  feedback.textContent = strings[state];
  if (['correct', 'retry', 'error'].includes(state)) feedback.dataset.outcome = state;
  else delete feedback.dataset.outcome;
  byId('totals').hidden = !report;
  byId('reconciliation').hidden = !report;
  if (!report) return;

  const money = new Intl.NumberFormat(language === 'en' ? 'en-US' : 'tr-TR', {
    style: 'currency', currency: 'USD', currencyDisplay: language === 'en' ? 'symbol' : 'code',
  });
  byId('checkpoint').textContent = `${report.checkpoint_before} → ${report.checkpoint_after}`;
  byId('replayed').textContent = report.replayed_ids.length;
  byId('coverage').textContent = `${report.observed_ids.length} / ${report.expected_ids.length}`;
  byId('revenue').textContent = report.verified ? money.format(report.verified_cents / 100) : strings.blocked;
  byId('checkpoint-code').textContent = report.code;
  const rows = report.source.map((event, index) => {
    const item = document.createElement('li');
    const id = document.createElement('code');
    id.textContent = `${index + 1} · ${event.id}`;
    const status = document.createElement('strong');
    const missing = report.missing_ids.includes(event.id);
    item.dataset.missing = String(missing);
    if (missing) status.textContent = strings.missing;
    else if (report.replayed_ids.includes(event.id)) status.textContent = strings.duplicate;
    else if (report.persisted_before.includes(event.id)) status.textContent = strings.persisted;
    else status.textContent = strings.recovered;
    item.append(id, status);
    return item;
  });
  byId('trace-list').replaceChildren(...rows);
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
  const fieldset = form.querySelector('fieldset');
  const button = form.querySelector('button');
  fieldset.disabled = true;
  button.disabled = true;
  state = 'pending';
  report = undefined;
  render();
  try {
    const response = await fetch('/api/recovery?' + query);
    if (!response.ok) throw new Error('Recovery unavailable');
    report = await response.json();
    state = report.verified ? 'correct' : 'retry';
  } catch {
    state = 'error';
  } finally {
    button.disabled = false;
    fieldset.disabled = false;
    render();
  }
});

render();
