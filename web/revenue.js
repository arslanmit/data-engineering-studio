const copy = {
  en: {
    purchaseLink: 'Purchase Replay', trafficLink: 'Traffic Storm', packetsLink: 'Corrupted Packets',
    recoveryLink: 'Frozen Pipeline', revenueLink: 'Missing Revenue', incidentLink: 'Ultimate Incident',
    context: 'Data Odyssey / Revenue reconciliation', title: 'An hour of revenue is missing.',
    brief: 'Two sales from 11:00 UTC are absent from the report. Check the archive against the manifest before approving a backfill.',
    source: 'Synthetic archive · Local DuckDB', controls: 'Inspect the archive', choose: 'Simulated archive state',
    archive: 'Archive', available: 'Original file available', unavailable: 'File unavailable',
    mismatch: 'Matching total, altered rows', audit: 'Compare hours', restore: 'Backfill verified rows',
    report: 'Publication decision', restoredCount: 'Restored rows', sales: 'Verified sales',
    amount: 'Verified revenue', hours: 'Hourly comparison · 6 January 2026 UTC',
    details: 'Show source checksums',
    checksumHelp: 'The manifest records the expected SHA-256 digest of event IDs and amounts. A matching total alone cannot approve a backfill.',
    query: 'Show executed revenue SQL',
    initial: 'Compare the hours to find any missing sales.', pending: 'Checking source and target…',
    verified: 'All hours reconcile. Revenue can be published.', verified_empty: 'Verified zero sales',
    recovered: 'Restored from source', recoverable: 'Source matches. Backfill is available.',
    source_missing: 'The original archive is missing. Publication is blocked.',
    source_mismatch: 'Archive records differ from the manifest. Publication is blocked.',
    target_conflict: 'Existing target records differ. Publication is blocked.',
    id_conflict: 'A source ID already exists. Publication is blocked.',
    error: 'The reconciliation service is unavailable. Check the local server and retry.',
    blocked: 'Blocked', expected: 'Expected', target: 'Target', archiveRows: 'Archive rows',
    digestExpected: 'Manifest', digestActual: 'Archive',
  },
  tr: {
    purchaseLink: 'Yinelenen Satın Alma', trafficLink: 'Trafik Artışı', packetsLink: 'Bozuk Paketler',
    recoveryLink: 'Durmuş Veri Hattı', revenueLink: 'Eksik Gelir', incidentLink: 'Birleşik Arıza',
    context: 'Data Odyssey / Gelir mutabakatı', title: 'Bir saatlik gelir eksik.',
    brief: '11:00 UTC saatindeki iki satış rapora girmedi. Geri yüklemeden önce arşivi beklenen kayıt listesiyle karşılaştır.',
    source: 'Sentetik arşiv · Yerel DuckDB', controls: 'Arşivi incele', choose: 'Simülasyondaki arşiv durumu',
    archive: 'Arşiv', available: 'Orijinal dosya mevcut', unavailable: 'Dosya bulunamadı',
    mismatch: 'Toplam aynı, satırlar değişmiş', audit: 'Saatleri karşılaştır', restore: 'Doğrulanan satırları yükle',
    report: 'Yayın kararı', restoredCount: 'Geri yüklenen satır', sales: 'Doğrulanan satış',
    amount: 'Doğrulanan gelir', hours: 'Saatlik karşılaştırma · 6 Ocak 2026 UTC',
    details: 'Kaynak özetlerini göster',
    checksumHelp: 'Manifest, olay kimlikleri ve tutarlar için beklenen SHA-256 özetini içerir. Yalnızca toplamın eşleşmesi geri yükleme için yeterli değildir.',
    query: 'Çalıştırılan gelir SQL sorgusunu göster',
    initial: 'Eksik satışları bulmak için saatleri karşılaştır.', pending: 'Kaynak ve hedef karşılaştırılıyor…',
    verified: 'Tüm saatler eşleşti. Gelir yayımlanabilir.', verified_empty: 'Satış olmadığı doğrulandı',
    recovered: 'Kaynaktan geri yüklendi', recoverable: 'Kaynak eşleşti. Geri yükleme yapılabilir.',
    source_missing: 'Orijinal arşiv bulunamadı. Yayın engellendi.',
    source_mismatch: 'Arşivdeki kayıtlar manifestle eşleşmedi. Yayın engellendi.',
    target_conflict: 'Hedefteki mevcut kayıtlar farklı. Yayın engellendi.',
    id_conflict: 'Kaynak olay kimliği hedefte zaten var. Yayın engellendi.',
    error: 'Mutabakat çalıştırılamadı. Yerel sunucuyu kontrol edip yeniden dene.',
    blocked: 'Engellendi', expected: 'Beklenen', target: 'Hedef', archiveRows: 'Arşiv satırı',
    digestExpected: 'Manifest', digestActual: 'Arşiv',
  },
};

const byId = id => document.getElementById(id);
const form = byId('revenue');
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
  if (state === 'verified') feedback.dataset.outcome = 'correct';
  else if (report || state === 'error') feedback.dataset.outcome = 'retry';
  else delete feedback.dataset.outcome;
  byId('totals').hidden = !report;
  byId('hours-panel').hidden = !report;
  if (!report) return;

  const money = new Intl.NumberFormat(language === 'en' ? 'en-US' : 'tr-TR', {
    style: 'currency', currency: 'USD', currencyDisplay: language === 'en' ? 'symbol' : 'code',
  });
  byId('restored-count').textContent = report.restored_rows.length;
  byId('sales').textContent = report.sales ?? '—';
  byId('amount').textContent = report.verified ? money.format(report.revenue_cents / 100) : strings.blocked;
  byId('query-panel').hidden = !report.verified;
  byId('revenue-sql').textContent = report.verified ? report.sql : '';
  const safe = new Set(['verified', 'verified_empty', 'recovered']);
  const hours = report.hours.map(row => {
    const item = document.createElement('li');
    item.dataset.warning = String(!safe.has(row.status));
    const title = document.createElement('strong');
    title.textContent = row.hour.slice(11, 16) + ' UTC';
    const counts = document.createElement('span');
    counts.textContent = `${strings.expected}: ${row.expected} · ${strings.target}: ${row.target_before} → ${row.target_after} · ${strings.archiveRows}: ${row.archive}`;
    const status = document.createElement('span');
    status.textContent = row.status === 'verified' ? (language === 'en' ? 'Verified' : 'Doğrulandı') : strings[row.status];
    item.append(title, counts, status);
    if (row.restored_ids.length) {
      const ids = document.createElement('code');
      ids.textContent = row.restored_ids.join(', ');
      item.append(ids);
    }
    return item;
  });
  byId('hour-list').replaceChildren(...hours);
  byId('digests').textContent = report.hours.filter(row => row.expected !== row.target_before).map(row =>
    `${row.hour}\n${strings.digestExpected}: ${row.expected_digest}\n${strings.digestActual}: ${row.source_digest ?? '—'}`
  ).join('\n\n');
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
  const action = event.submitter?.value ?? 'audit';
  const query = new URLSearchParams({archive: byId('archive').value, action});
  const fieldset = form.querySelector('fieldset');
  const buttons = Array.from(form.querySelectorAll('button'));
  fieldset.disabled = true;
  buttons.forEach(button => { button.disabled = true; });
  report = undefined;
  state = 'pending';
  render();
  try {
    const response = await fetch('/api/revenue?' + query);
    if (!response.ok) throw new Error('Reconciliation unavailable');
    report = await response.json();
    const ready = new Set(['verified', 'verified_empty', 'recovered']);
    state = report.verified ? 'verified' : report.hours.find(row => !ready.has(row.status)).status;
  } catch {
    report = undefined;
    state = 'error';
  } finally {
    fieldset.disabled = false;
    buttons.forEach(button => { button.disabled = false; });
    render();
  }
});

render();
