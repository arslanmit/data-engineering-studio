import {mission} from './mission.js';
import {money} from './scene-kit.js';
import {stops} from './stops.js';

const copy = {
  en: {
    title: 'The sale posted. Its receipt never arrived.',
    brief: 'The ledger contains three sales, but the durable checkpoint is 2. Choose how to restart the stream and verify the revenue.',
    source: 'Synthetic sales · Local SQLite ledger', controls: 'Pick a restart point', choose: 'Choose the last completed offset',
    committed: 'Durable checkpoint', beginning: 'Full rewind', optimistic: 'Assume processing reached offset 4',
    run: 'Restart and verify', report: 'Recovery report', checkpoint: 'Checkpoint before / after',
    replayed: 'Duplicate deliveries', coverage: 'Observed / expected IDs', revenue: 'Verified revenue',
    trace: 'Reconcile the source with the ledger', code: 'Show checkpoint code', more: 'The same idea with files and a manifest',
    initial: 'Select a restart point to test recovery.', pending: 'Reopening the ledger and replaying the stream…',
    correct: 'All source IDs matched. Replayed sales did not change revenue.',
    retry: 'Source coverage is incomplete. Revenue stays blocked.',
    error: 'Recovery could not run. Check the local server and retry.',
    blocked: 'Blocked', missing: 'Missing from ledger', duplicate: 'Replayed · counted once',
    persisted: 'Written before restart', recovered: 'Written after restart',
  },
  tr: {
    title: 'Kayıt yazıldı. Onay ulaşmadı.',
    brief: 'Satış defterinde üç kayıt var, ancak kalıcı kontrol noktası 2. Hattı nereden başlatacağını seç ve geliri doğrula.',
    source: 'Sentetik satışlar · Yerel SQLite defteri', controls: 'Yeniden başlatma noktası', choose: 'Tamamlandığı varsayılan son kayıt sırasını seç',
    committed: 'Kalıcı kontrol noktası', beginning: 'Baştan yeniden işle', optimistic: 'Dördüncü kaydın tamamlandığını varsay',
    run: 'Yeniden başlat ve doğrula', report: 'Kurtarma raporu', checkpoint: 'Kontrol noktası önce / sonra',
    replayed: 'Tekrar teslimler', coverage: 'Görülen / beklenen kimlik', revenue: 'Doğrulanmış gelir',
    trace: 'Kaynak ve satış defterini karşılaştır', code: 'Kontrol noktası kodunu göster', more: 'Aynı fikir, dosyalar ve manifest ile',
    initial: 'Kurtarmayı denemek için bir başlangıç noktası seç.', pending: 'Satış defteri açılıyor ve kayıtlar yeniden işleniyor…',
    correct: 'Tüm kaynak kimlikleri eşleşti. Tekrar teslimler geliri değiştirmedi.',
    retry: 'Kaynak kayıtları eksik. Gelir doğrulaması engellendi.',
    error: 'Kurtarma çalıştırılamadı. Yerel sunucuyu kontrol edip yeniden dene.',
    blocked: 'Engellendi', missing: 'Satış defterinde eksik', duplicate: 'Tekrar ulaştı · bir kez sayıldı',
    persisted: 'Yeniden başlatmadan önce yazıldı', recovered: 'Yeniden başlatmadan sonra yazıldı',
  },
};
for (const name of ['en', 'tr']) copy[name].lab = stops.find(stop => stop.id === 'reliability')[name];

const byId = id => document.getElementById(id);

mission({
  id: 'recovery', copy, scene: import('./scenes-learn.js').then(({scenes}) => scenes.tape), api: '/api/recovery', begin: {step: 0},
  toPicture: ({restore}) => ({case: restore}),
  toForm: ({case: restore}) => ({restore}),
  judge: (report, words) => [report.verified, report.verified ? words.correct : words.retry],
  draw(words, report) {
    if (!report) return;
    byId('checkpoint').textContent = `${report.checkpoint_before} → ${report.checkpoint_after}`;
    byId('replayed').textContent = report.replayed_ids.length;
    byId('coverage').textContent = `${report.observed_ids.length} / ${report.expected_ids.length}`;
    byId('revenue').textContent = report.verified ? money(report.verified_cents) : words.blocked;
    byId('checkpoint-code').textContent = report.code;
    byId('trace-list').replaceChildren(...report.source.map((event, index) => {
      const item = document.createElement('li'), id = document.createElement('code'), status = document.createElement('strong');
      const missing = report.missing_ids.includes(event.id);
      id.textContent = `${index + 1} · ${event.id}`;
      item.dataset.missing = String(missing);
      if (missing) status.textContent = words.missing;
      else if (report.replayed_ids.includes(event.id)) status.textContent = words.duplicate;
      else if (report.persisted_before.includes(event.id)) status.textContent = words.persisted;
      else status.textContent = words.recovered;
      item.append(id, status);
      return item;
    }));
  },
});
