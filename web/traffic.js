import {mission, put} from './mission.js';
import {language} from './studio-state.js';

const copy = {
  en: {
    heading: 'The event queue is growing.',
    brief: 'A campaign drives traffic to 240 events per second for six seconds. Empty the queue by second 10, for at most 36 cost units.',
    mode: 'Partition and worker simulation', controls: 'Choose a response',
    settings: 'Four partitions · 90 events per worker per second',
    workers: 'Workers', routing: 'Routing', skewed: 'Skewed, 75% to partition 0', balanced: 'Balanced keys', run: 'Run simulation',
    results: 'Recovery report', peak: 'Peak lag', remaining: 'Remaining lag', drain: 'Queue cleared',
    cost: 'Cost units', balance: 'Arrived / processed', unaccounted: 'Unaccounted records',
    lagTitle: 'Waiting events by second',
    lagHelp: 'Select a second, and the picture shows the queues at that moment. A full bar stands for 900 events.',
    rush: arrivals => `The rush: ${arrivals} events per second`, calm: arrivals => `After it: ${arrivals} events per second`,
    details: 'How the simulation works',
    assumptions: 'Each worker owns a distinct set of partitions. An idle worker cannot process the partitions of another one. Traffic drops to 40 events per second after second 6. One worker running for one simulated second costs one unit, idle or not.',
    initial: 'Run the simulation to compare lag and cost.', pending: 'Running simulation…', error: 'Could not run the simulation. Check the local server and retry.',
    passed: 'Recovery and cost targets met. All arrivals are accounted for.',
    deadlineMiss: lag => `Recovery target missed. ${lag} events still wait after 12 seconds.`,
    costMiss: 'Cost target missed. Try fewer workers.',
    unaccountedMiss: 'Record conservation failed.',
    unresolved: 'Beyond 12 s', none: 'No queue', seconds: second => `${second} s`,
    tick: tick => `Second ${tick.second}: ${tick.arrivals} arrived, ${tick.processed} processed, ${tick.lag} waiting.`,
  },
  de: {
    heading: 'Die Event-Queue wächst.',
    brief: 'Eine Kampagne treibt den Traffic sechs Sekunden lang auf 240 Events pro Sekunde. Leere die Queue bis Sekunde 10, mit höchstens 36 Kosteneinheiten.',
    mode: 'Simulation mit Partitionen und Workern', controls: 'Wähle eine Reaktion',
    settings: 'Vier Partitionen · 90 Events pro Worker und Sekunde',
    workers: 'Worker', routing: 'Verteilung', skewed: 'Ungleich, 75 % auf Partition 0', balanced: 'Gleichmäßig verteilt', run: 'Simulation starten',
    results: 'Bericht zur Erholung', peak: 'Höchster Rückstand', remaining: 'Rückstand am Ende', drain: 'Queue leer',
    cost: 'Kosteneinheiten', balance: 'Angekommen / verarbeitet', unaccounted: 'Ungeklärte Events',
    lagTitle: 'Wartende Events je Sekunde',
    lagHelp: 'Wähle eine Sekunde, und das Bild zeigt die Queues in diesem Moment. Ein voller Balken steht für 900 Events.',
    rush: arrivals => `Der Ansturm: ${arrivals} Events pro Sekunde`, calm: arrivals => `Danach: ${arrivals} Events pro Sekunde`,
    details: 'So funktioniert die Simulation',
    assumptions: 'Jeder Worker hat seine eigenen Partitionen. Ein Worker ohne Arbeit kann die Partitionen eines anderen nicht übernehmen. Nach Sekunde 6 sinkt der Traffic auf 40 Events pro Sekunde. Ein Worker kostet pro simulierter Sekunde eine Einheit, ob er arbeitet oder nicht.',
    initial: 'Starte die Simulation und vergleiche Rückstand und Kosten.', pending: 'Die Simulation läuft …', error: 'Die Simulation konnte nicht laufen. Prüfe den lokalen Server und versuche es noch einmal.',
    passed: 'Frist und Budget sind eingehalten. Alle angekommenen Events sind erfasst.',
    deadlineMiss: lag => `Frist verpasst. Nach 12 Sekunden warten noch ${lag} Events.`,
    costMiss: 'Budget überschritten. Versuche es mit weniger Workern.',
    unaccountedMiss: 'Die Bilanz der Events geht nicht auf.',
    unresolved: 'Nicht in 12 s', none: 'Kein Rückstau', seconds: second => `nach ${second} s`,
    tick: tick => `Sekunde ${tick.second}: ${tick.arrivals} angekommen, ${tick.processed} verarbeitet, ${tick.lag} in der Queue.`,
  },
  tr: {
    heading: 'Olay kuyruğu büyüyor.',
    brief: 'Kampanya trafiği altı saniye boyunca saniyede 240 olaya çıkarıyor. Kuyruğu 10. saniyeye kadar, en çok 36 maliyet birimiyle boşalt.',
    mode: 'Bölüm ve işleyici simülasyonu', controls: 'Müdahaleyi seç',
    settings: 'Dört bölüm · İşleyici başına saniyede 90 olay',
    workers: 'İşleyici', routing: 'Dağılım', skewed: 'Dengesiz, %75’i bölüm 0’a', balanced: 'Dengeli dağılım', run: 'Simülasyonu çalıştır',
    results: 'Kurtarma raporu', peak: 'En yüksek gecikme', remaining: 'Kalan kayıt', drain: 'Kuyruk boşaldı',
    cost: 'Maliyet birimi', balance: 'Gelen / işlenen', unaccounted: 'Mutabakat farkı',
    lagTitle: 'Saniyeye göre bekleyen olaylar',
    lagHelp: 'Bir saniye seç, resim o andaki kuyrukları göstersin. Dolu bir sütun 900 olay demektir.',
    rush: arrivals => `Yoğun an: saniyede ${arrivals} olay`, calm: arrivals => `Sonrası: saniyede ${arrivals} olay`,
    details: 'Simülasyon nasıl çalışıyor?',
    assumptions: 'Her işleyici ayrı bir bölüm kümesini işler. Boşta kalan işleyici, başka bir işleyicinin bölümlerini işleyemez. Trafik altıncı saniyeden sonra saniyede 40 olaya iner. Bir işleyicinin bir simülasyon saniyesi çalışması, boş dursa da bir birime mal olur.',
    initial: 'Gecikme ve maliyeti karşılaştırmak için simülasyonu çalıştır.', pending: 'Simülasyon çalışıyor…', error: 'Simülasyon çalıştırılamadı. Yerel sunucuyu kontrol edip yeniden dene.',
    passed: 'Kurtarma ve maliyet hedefi sağlandı. Gelen kayıtların tamamı hesapta.',
    deadlineMiss: lag => `Kurtarma hedefi kaçırıldı. 12 saniye sonra ${lag} olay hâlâ bekliyor.`,
    costMiss: 'Maliyet hedefi aşıldı. Daha az işleyici dene.',
    unaccountedMiss: 'Kayıt mutabakatı sağlanamadı.',
    unresolved: '12 sn içinde boşalmadı', none: 'Kuyruk oluşmadı', seconds: second => `${second} sn`,
    tick: tick => `${tick.second}. saniye: ${tick.arrivals} geldi, ${tick.processed} işlendi, ${tick.lag} bekliyor.`,
  },
};

const byId = id => document.getElementById(id);
let timeline = [];

const {at} = mission({
  id: 'traffic', copy, scene: import('./scenes-learn.js').then(({scenes}) => scenes.traffic), api: '/api/traffic', begin: {second: 0},
  toPicture: ({workers, routing}) => ({case: `${workers} workers · ${routing}`}),
  toForm: ({case: name}) => ({workers: name[0], routing: name.split(' · ')[1]}),
  after: () => ({second: 1}),
  judge(report, words) {
    const messages = [
      !report.met_deadline && words.deadlineMiss(report.final_lag),
      !report.within_budget && words.costMiss,
      report.unaccounted_records !== 0 && words.unaccountedMiss,
    ].filter(Boolean);
    return [report.passed, report.passed ? words.passed : messages.join(' ')];
  },
  draw(words, report) {
    if (!report) return;
    const numbers = new Intl.NumberFormat(language());
    timeline = report.timeline;
    byId('peak').textContent = numbers.format(report.peak_lag);
    byId('remaining').textContent = numbers.format(report.final_lag);
    byId('drain').textContent = !report.peak_lag ? words.none : report.drain_second === null ? words.unresolved : words.seconds(report.drain_second);
    byId('cost').textContent = `${report.cost_units} / 36`;
    byId('balance').textContent = `${numbers.format(report.records_arrived)} / ${numbers.format(report.records_processed)}`;
    byId('unaccounted').textContent = report.unaccounted_records;
    const [{arrivals: most}] = timeline;
    byId('trace').replaceChildren(...[true, false].map(rush => {
      const part = document.createElement('div'), title = document.createElement('p'), ticks = timeline.filter(tick => (tick.arrivals === most) === rush);
      title.textContent = words[rush ? 'rush' : 'calm'](ticks[0].arrivals);
      part.append(title, ...ticks.map(tick => {
        const button = document.createElement('button'), bar = document.createElement('span'), fill = document.createElement('i');
        button.type = 'button';
        button.dataset.second = tick.second;
        bar.className = 'trace-tick';
        bar.setAttribute('aria-hidden', 'true');
        // A fixed axis keeps results comparable across different runs.
        fill.style.setProperty('--level', `${tick.lag / 9}%`);
        bar.append(fill);
        button.append(bar, String(tick.second));
        button.setAttribute('aria-label', words.tick(tick));
        button.addEventListener('click', () => at({second: tick.second}));
        return button;
      }));
      return part;
    }));
  },
  /** The chart and the picture stand at the same second, also while the picture plays. */
  moved({second}, playing) {
    const summary = byId('tick-summary');
    for (const button of document.querySelectorAll('#trace button')) button.setAttribute('aria-pressed', String(Number(button.dataset.second) === second));
    summary.setAttribute('aria-live', playing ? 'off' : 'polite');
    put(summary, copy[language()].tick(timeline[second - 1]));
  },
});
