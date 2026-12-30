import {mission} from './mission.js';
import {money} from './scene-kit.js';

const copy = {
  en: {
    title: 'Can the revenue report go out?',
    brief: 'A traffic surge coincides with a pause, malformed packets, and a lost acknowledgement. Contain the incident and restore verified revenue.',
    source: 'Simulated workload · Seven traced synthetic payloads', controls: 'Choose a response',
    target: 'Clear the queue by second 10 within 36 simulation units',
    workers: 'Workers', routing: 'Partition routing', skewed: 'Skewed keys', balanced: 'Balanced keys',
    policy: 'Broken packets', quarantine: 'Quarantine with reason', discard: 'Discard silently',
    restore: 'Restart point', committed: 'Durable checkpoint', beginning: 'Full rewind', optimistic: 'Unverified offset 4',
    run: 'Run incident response', report: 'Release decision', payloads: 'Traced payloads delivered',
    sales: 'Verified sales', amount: 'Verified revenue', checks: 'What the four checks saw', trace: 'Trace the seven payloads', details: 'Show quarantined packets',
    initial: 'Choose a response and run the incident.', pending: 'Running the response…',
    success: 'All four checks passed. Revenue can be released.',
    blocked: failed => `Revenue withheld. ${failed} of 4 checks failed, and the list has the details.`,
    error: 'The local incident run failed. Check the server and retry.',
    pass: 'Pass', fail: 'Fail', withheld: 'Withheld', none: 'None',
    capacity: 'Capacity and budget', packet_accounting: 'Packet accounting',
    durable_replay: 'Durable replay', revenue_reconciliation: 'Revenue reconciliation',
    traceLine: tick => `P${tick.partition} · second ${tick.second}`,
    stats: report => ({
      capacity: `Queue: ${report.traffic.drain_second === null ? 'not empty after 12 s' : `empty at second ${report.traffic.drain_second}`} · Cost: ${report.traffic.cost_units}/36 · Peak lag: ${report.traffic.peak_lag}`,
      packet_accounting: `Accepted: ${report.accepted} · Quarantined: ${report.quarantine.length} · Discarded: ${report.discarded}`,
      durable_replay: `Replayed: ${report.replayed_ids.join(', ') || 'none'} · Checkpoint: ${report.checkpoint_after ?? '—'}`,
      revenue_reconciliation: `Missing IDs: ${report.missing_ids.join(', ') || 'none'}`,
    }),
  },
  de: {
    title: 'Darf der Umsatzbericht raus?',
    brief: 'Eine Lastspitze trifft auf eine Pause, kaputte Pakete und eine verlorene Bestätigung. Dämme die Störung ein und stelle den geprüften Umsatz wieder her.',
    source: 'Simulierte Last · Sieben verfolgte synthetische Pakete', controls: 'Wähle eine Reaktion',
    target: 'Leere die Queue bis Sekunde 10 mit höchstens 36 Kosteneinheiten',
    workers: 'Worker', routing: 'Verteilung auf Partitionen', skewed: 'Ungleich verteilt', balanced: 'Gleichmäßig verteilt',
    policy: 'Kaputte Pakete', quarantine: 'Mit Grund in Quarantäne', discard: 'Still verwerfen',
    restore: 'Neustart ab', committed: 'Gesicherter Checkpoint', beginning: 'Ganz von vorn', optimistic: 'Ungeprüfter Offset 4',
    run: 'Reaktion ausführen', report: 'Entscheidung zur Freigabe', payloads: 'Zugestellte Pakete',
    sales: 'Geprüfte Verkäufe', amount: 'Geprüfter Umsatz', checks: 'Was die vier Prüfungen gesehen haben', trace: 'Den Weg der sieben Pakete verfolgen', details: 'Pakete in Quarantäne anzeigen',
    initial: 'Wähle eine Reaktion und starte den Lauf.', pending: 'Die Reaktion läuft …',
    success: 'Alle vier Prüfungen sind bestanden. Der Umsatz kann freigegeben werden.',
    blocked: failed => `Umsatz zurückgehalten. Nicht bestanden: ${failed} von 4 Prüfungen. Die Details stehen in der Liste.`,
    error: 'Der lokale Lauf ist fehlgeschlagen. Prüfe den Server und versuche es noch einmal.',
    pass: 'Bestanden', fail: 'Nicht bestanden', withheld: 'Zurückgehalten', none: 'Keine',
    capacity: 'Kapazität und Budget', packet_accounting: 'Paketbilanz',
    durable_replay: 'Wiederholung ab Checkpoint', revenue_reconciliation: 'Umsatzabgleich',
    traceLine: tick => `P${tick.partition} · Sekunde ${tick.second}`,
    stats: report => ({
      capacity: `Queue: ${report.traffic.drain_second === null ? 'nach 12 s nicht leer' : `leer in Sekunde ${report.traffic.drain_second}`} · Kosten: ${report.traffic.cost_units}/36 · Höchster Rückstand: ${report.traffic.peak_lag}`,
      packet_accounting: `Angenommen: ${report.accepted} · In Quarantäne: ${report.quarantine.length} · Verworfen: ${report.discarded}`,
      durable_replay: `Wiederholt: ${report.replayed_ids.join(', ') || 'nichts'} · Checkpoint: ${report.checkpoint_after ?? '—'}`,
      revenue_reconciliation: `Fehlende IDs: ${report.missing_ids.join(', ') || 'keine'}`,
    }),
  },
  tr: {
    title: 'Gelir raporu yayımlanabilir mi?',
    brief: 'Trafik artışı sırasında akış duruyor, bozuk paketler geliyor ve bir onay kayboluyor. Arızayı yönet ve geliri doğrula.',
    source: 'Simüle trafik · İzlenen yedi sentetik paket', controls: 'Müdahaleyi seç',
    target: 'Kuyruğu 10. saniyeye kadar 36 simülasyon birimini aşmadan boşalt',
    workers: 'İşleyici', routing: 'Bölüm dağılımı', skewed: 'Dengesiz dağılım', balanced: 'Dengeli dağılım',
    policy: 'Bozuk paketler', quarantine: 'Gerekçesiyle karantinaya al', discard: 'Sessizce at',
    restore: 'Yeniden başlatma', committed: 'Kalıcı kontrol noktası', beginning: 'Baştan yeniden işle', optimistic: 'Doğrulanmamış 4. ofset',
    run: 'Müdahaleyi çalıştır', report: 'Yayın kararı', payloads: 'Teslim edilen örnek paket',
    sales: 'Doğrulanan satış', amount: 'Doğrulanan gelir', checks: 'Dört kontrol ne gördü?', trace: 'Yedi paketin izini sür', details: 'Karantina kayıtlarını göster',
    initial: 'Müdahaleyi seçip senaryoyu çalıştır.', pending: 'Müdahale çalışıyor…',
    success: 'Dört kontrol de geçti. Gelir yayımlanabilir.',
    blocked: failed => `Gelir bekletildi. 4 kontrolden ${failed} tanesi kaldı, ayrıntılar listede.`,
    error: 'Senaryo çalıştırılamadı. Yerel sunucuyu kontrol edip yeniden dene.',
    pass: 'Geçti', fail: 'Kaldı', withheld: 'Bekletildi', none: 'Yok',
    capacity: 'Kapasite ve bütçe', packet_accounting: 'Paket mutabakatı',
    durable_replay: 'Kalıcı kayıttan tekrar işleme', revenue_reconciliation: 'Gelir mutabakatı',
    traceLine: tick => `P${tick.partition} · ${tick.second}. sn`,
    stats: report => ({
      capacity: `Kuyruk: ${report.traffic.drain_second === null ? '12 saniyede boşalmadı' : `${report.traffic.drain_second}. saniyede boş`} · Maliyet: ${report.traffic.cost_units}/36 · En yüksek gecikme: ${report.traffic.peak_lag}`,
      packet_accounting: `Kabul: ${report.accepted} · Karantina: ${report.quarantine.length} · Atılan: ${report.discarded}`,
      durable_replay: `Tekrar: ${report.replayed_ids.join(', ') || 'yok'} · Kontrol noktası: ${report.checkpoint_after ?? '—'}`,
      revenue_reconciliation: `Eksik kimlik: ${report.missing_ids.join(', ') || 'yok'}`,
    }),
  },
};

const byId = id => document.getElementById(id);

mission({
  id: 'incident', copy, scene: import('./scenes-learn.js').then(({scenes}) => scenes.lamps), api: '/api/incident',
  toPicture: ({workers, routing, policy, restore}) => ({case: `${workers} workers · ${routing} · ${policy} · ${restore}`}),
  toForm({case: name}) {
    const [workers, routing, policy, restore] = name.split(' · ');
    return {workers: workers[0], routing, policy, restore};
  },
  judge: (report, words) => [report.release, report.release ? words.success : words.blocked(Object.values(report.gates).filter(pass => !pass).length)],
  draw(words, report) {
    if (!report) return;
    byId('payloads').textContent = `${report.delivered_payloads} / ${report.expected_payloads}`;
    byId('sales').textContent = report.sales ?? '—';
    byId('amount').textContent = report.release ? money(report.revenue_cents) : words.withheld;
    const stats = words.stats(report);
    byId('gates').replaceChildren(...Object.entries(report.gates).map(([key, pass]) => {
      const row = document.createElement('li'), label = document.createElement('strong');
      row.dataset.gate = key;
      row.dataset.pass = String(pass);
      label.textContent = `${words[key]} · ${words[pass ? 'pass' : 'fail']}`;
      row.append(label, stats[key]);
      return row;
    }));
    byId('trace-list').replaceChildren(...report.traffic.traced_deliveries.map(tick => {
      const row = document.createElement('div');
      row.textContent = `#${tick.offset} · ${words.traceLine(tick)}`;
      return row;
    }));
    byId('quarantine-log').textContent = report.quarantine.length
      ? report.quarantine.map(row => `#${row.offset} · ${row.reason}\n${row.raw}`).join('\n\n')
      : words.none;
  },
});
