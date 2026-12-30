import {mission} from './mission.js';
import {money} from './scene-kit.js';

const copy = {
  en: {
    title: 'Two hours without a single row.',
    brief: 'The revenue report has no rows for 11:00 and 13:00 UTC. Find out what is missing, and publish only what you can prove.',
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
    whole: 'Verified', blocked: 'Blocked', expected: 'Expected', target: 'Target', archiveRows: 'Archive rows',
    digestExpected: 'Manifest', digestActual: 'Archive',
  },
  de: {
    title: 'Zwei Stunden ohne eine einzige Zeile.',
    brief: 'Der Umsatzbericht hat für 11:00 und 13:00 UTC keine Zeilen. Finde heraus, ob etwas fehlt, und veröffentliche nur, was du belegen kannst.',
    source: 'Synthetisches Archiv · Lokales DuckDB', controls: 'Sieh dir das Archiv an', choose: 'Simulierter Zustand des Archivs',
    archive: 'Archiv', available: 'Originaldatei vorhanden', unavailable: 'Datei fehlt',
    mismatch: 'Summe stimmt, Zeilen verändert', audit: 'Stunden vergleichen', restore: 'Geprüfte Zeilen einspielen',
    report: 'Entscheidung zur Freigabe', restoredCount: 'Eingespielte Zeilen', sales: 'Geprüfte Verkäufe',
    amount: 'Geprüfter Umsatz', hours: 'Vergleich je Stunde · 6. Januar 2026 UTC',
    details: 'Prüfsummen der Quelle anzeigen',
    checksumHelp: 'Das Manifest enthält den erwarteten SHA-256-Digest der Event-IDs und Beträge. Eine passende Summe allein reicht nicht, um einen Backfill freizugeben.',
    query: 'Ausgeführtes SQL für den Umsatz anzeigen',
    initial: 'Vergleiche die Stunden und finde fehlende Verkäufe.', pending: 'Quelle und Ziel werden geprüft …',
    verified: 'Alle Stunden stimmen überein. Der Umsatz darf raus.', verified_empty: 'Geprüft: keine Verkäufe',
    recovered: 'Aus der Quelle wiederhergestellt', recoverable: 'Die Quelle passt. Du kannst die Zeilen einspielen (Backfill).',
    source_missing: 'Das Originalarchiv fehlt. Die Freigabe ist gesperrt.',
    source_mismatch: 'Die Zeilen im Archiv weichen vom Manifest ab. Die Freigabe ist gesperrt.',
    target_conflict: 'Im Ziel stehen schon andere Zeilen. Die Freigabe ist gesperrt.',
    id_conflict: 'Eine ID aus der Quelle gibt es schon. Die Freigabe ist gesperrt.',
    error: 'Der Abgleich ist nicht erreichbar. Prüfe den lokalen Server und versuche es noch einmal.',
    whole: 'Geprüft', blocked: 'Gesperrt', expected: 'Erwartet', target: 'Ziel', archiveRows: 'Zeilen im Archiv',
    digestExpected: 'Manifest', digestActual: 'Archiv',
  },
  tr: {
    title: 'İki saatte tek bir satır yok.',
    brief: 'Gelir raporunda 11:00 ve 13:00 UTC için satır yok. Neyin eksik olduğunu bul ve yalnızca kanıtlayabildiğini yayımla.',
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
    whole: 'Doğrulandı', blocked: 'Engellendi', expected: 'Beklenen', target: 'Hedef', archiveRows: 'Arşiv satırı',
    digestExpected: 'Manifest', digestActual: 'Arşiv',
  },
};

const byId = id => document.getElementById(id);
const safe = new Set(['verified', 'verified_empty', 'recovered']);

mission({
  id: 'revenue', copy, scene: import('./scenes-learn.js').then(({scenes}) => scenes.drawers), api: '/api/revenue',
  ask: ({archive}, action = 'audit') => ({archive, action}),
  toPicture: ({archive}) => ({case: `${archive} · audit`}),
  toForm: ({case: name}) => ({archive: name.split(' · ')[0]}),
  after: (report, {archive}, action = 'audit') => ({case: `${archive} · ${action}`}),
  judge: (report, words) => [report.verified, words[report.verified ? 'verified' : report.hours.find(row => !safe.has(row.status)).status]],
  draw(words, report) {
    if (!report) return;
    byId('restored-count').textContent = report.restored_rows.length;
    byId('sales').textContent = report.sales ?? '—';
    byId('amount').textContent = report.verified ? money(report.revenue_cents) : words.blocked;
    byId('query-panel').hidden = !report.verified;
    byId('revenue-sql').textContent = report.verified ? report.sql : '';
    byId('hour-list').replaceChildren(...report.hours.map(row => {
      const item = document.createElement('li'), title = document.createElement('strong'), counts = document.createElement('span'), status = document.createElement('span');
      item.dataset.warning = String(!safe.has(row.status));
      title.textContent = row.hour.slice(11, 16) + ' UTC';
      counts.textContent = `${words.expected}: ${row.expected} · ${words.target}: ${row.target_before} → ${row.target_after} · ${words.archiveRows}: ${row.archive}`;
      status.textContent = row.status === 'verified' ? words.whole : words[row.status];
      item.append(title, counts, status);
      if (row.restored_ids.length) {
        const ids = document.createElement('code');
        ids.textContent = row.restored_ids.join(', ');
        item.append(ids);
      }
      return item;
    }));
    byId('digests').textContent = report.hours.filter(row => row.expected !== row.target_before).map(row =>
      `${row.hour}\n${words.digestExpected}: ${row.expected_digest}\n${words.digestActual}: ${row.source_digest ?? '—'}`
    ).join('\n\n');
  },
});
