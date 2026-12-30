import purchases from './fixture.js';
import fixtures from './mission-fixtures.js';
import {sayAll} from './studio-state.js';

const selectedControls = new WeakMap();
const copy = {
  en: {
    title: 'Revenue incident simulator',
    description: 'Change one decision at a time and trace its effect. The lab combines precomputed synthetic fixtures with rules that run in this browser.',
    controls: 'Decisions',
    invalid: 'Quarantine invalid packets',
    duplicate: 'Deduplicate purchases by transaction ID',
    lag: 'Balance Kafka keys and use two consumers',
    missing: 'Restore the missing hour from the verified archive',
    cost: 'Measure the query before resizing the warehouse',
    ci: 'Scala and Terraform CI checks pass',
    kpi: 'Enforce the KPI quality gate',
    ai: 'Require an analyst to approve AI output',
    reset: 'Reset decisions',
    verified: 'KPI ready for release',
    held: 'KPI release blocked',
    sales: (count, cents) => `${count} verified sales, ${cents} USD cents in the incident fixture.`,
    quarantine: count => `Validation: ${count} quarantined records accounted for.`,
    discard: 'Validation: discarded packets break record accounting.',
    dedup: (unique, raw) => `Replay fixture: ${unique} verified cents from ${raw} delivered cents.`,
    doubled: (unique, raw) => `Replay fixture: ${raw} delivered cents would overstate verified revenue of ${unique} cents.`,
    queue: (peak, final, cost, passed) => `Stream fixture: peak lag ${peak}, final lag ${final}, cost ${cost} units. ${passed ? 'Deadline and budget met.' : 'Capacity target missed.'}`,
    recovered: 'Bronze: original rows match the hourly manifest. Coverage verified.',
    gap: 'Bronze: the authentic source is unavailable. The missing hour blocks the report.',
    measured: 'Warehouse: compare elapsed time and credits on the same query before resizing.',
    unmeasured: 'Warehouse: cost impact is unknown. Hold the proposed resize pending a measured estimate.',
    shipped: 'CI/CD: the simulated change can deploy after all required checks pass.',
    stalled: 'CI/CD: pause deployment and keep the last verified artifact.',
    enforced: 'Quality gate: only publish after completeness, uniqueness and reconciliation pass.',
    bypass: 'Quality gate: a bypass is blocked. No provisional revenue is published.',
    review: 'AI: let the assistant draft an explanation. An analyst checks the evidence before sharing it.',
    manual: 'AI: keep the explanation as a private draft until a human reviews it.',
  },
  de: {
    title: 'Simulation einer Umsatzstörung',
    description: 'Ändere immer nur eine Entscheidung und verfolge ihre Wirkung. Das Labor verbindet vorab berechnete synthetische Fälle mit Regeln, die in diesem Browser laufen.',
    controls: 'Entscheidungen',
    invalid: 'Ungültige Pakete in die Quarantäne schicken',
    duplicate: 'Käufe über die Transaktions-ID deduplizieren',
    lag: 'Kafka-Schlüssel gleichmäßig verteilen und zwei Consumer nutzen',
    missing: 'Die fehlende Stunde aus dem geprüften Archiv wiederherstellen',
    cost: 'Erst die Abfrage messen, dann das Warehouse vergrößern',
    ci: 'Die CI-Prüfungen für Scala und Terraform sind bestanden',
    kpi: 'Das Quality Gate für den KPI erzwingen',
    ai: 'KI-Ausgaben nur mit menschlicher Freigabe zulassen',
    reset: 'Entscheidungen zurücksetzen',
    verified: 'KPI bereit zur Freigabe',
    held: 'Freigabe des KPI gesperrt',
    sales: (count, cents) => `${count} geprüfte Verkäufe und ${cents} US-Cent in den Daten der Störung.`,
    quarantine: count => `Prüfung der Pakete: ${count} Datensätze liegen in der Quarantäne und sind mitgezählt.`,
    discard: 'Prüfung der Pakete: Verworfene Pakete fehlen in der Zählung, sie geht nicht mehr auf.',
    dedup: (unique, raw) => `Wiederholte Zustellung: ${unique} geprüfte Cent aus ${raw} zugestellten Cent.`,
    doubled: (unique, raw) => `Wiederholte Zustellung: ${raw} zugestellte Cent würden den geprüften Umsatz von ${unique} Cent zu hoch ausweisen.`,
    queue: (peak, final, cost, passed) => `Stream: größter Rückstand ${peak}, Rückstand am Ende ${final}, Kosten ${cost} Einheiten. ${passed ? 'Frist und Budget eingehalten.' : 'Kapazitätsziel verfehlt.'}`,
    recovered: 'Bronze: Die Originalzeilen passen zum stündlichen Manifest. Es fehlt keine Stunde.',
    gap: 'Bronze: Die echte Quelle ist nicht verfügbar. Die fehlende Stunde sperrt den Bericht.',
    measured: 'Warehouse: Vergleiche Laufzeit und Credits für dieselbe Abfrage, bevor du die Größe änderst.',
    unmeasured: 'Warehouse: Die Wirkung auf die Kosten ist unbekannt. Warte mit der Vergrößerung, bis eine gemessene Schätzung vorliegt.',
    shipped: 'CI/CD: Die simulierte Änderung darf ausgerollt werden, sobald alle Pflichtprüfungen bestanden sind.',
    stalled: 'CI/CD: Halte das Deployment an und behalte das letzte geprüfte Artefakt.',
    enforced: 'Quality Gate: Veröffentliche erst, wenn die Daten vollständig, eindeutig und abgeglichen sind.',
    bypass: 'Quality Gate: Umgehen ist gesperrt. Ein vorläufiger Umsatz wird nicht veröffentlicht.',
    review: 'KI: Lass den Assistenten eine Erklärung entwerfen. Ein Mensch aus der Analyse prüft die Nachweise, bevor er die Erklärung teilt.',
    manual: 'KI: Die Erklärung bleibt ein privater Entwurf, bis ein Mensch sie geprüft hat.',
  },
  tr: {
    title: 'Gelir arızası simülasyonu',
    description: 'Her seferinde bir kararı değiştir ve etkisini izle. Laboratuvar, önceden hesaplanan sentetik örnekleri tarayıcıda çalışan kurallarla birleştirir.',
    controls: 'Kararlar',
    invalid: 'Geçersiz paketleri karantinaya al',
    duplicate: 'Satın alımları işlem kimliğine göre tekilleştir',
    lag: 'Kafka anahtarlarını dengele ve iki tüketici kullan',
    missing: 'Eksik saati doğrulanmış arşivden geri yükle',
    cost: 'Veri ambarını büyütmeden önce sorguyu ölç',
    ci: 'Scala ve Terraform CI kontrolleri başarılı',
    kpi: 'KPI kalite kontrolünü zorunlu tut',
    ai: 'Yapay zekâ çıktısına analist onayı iste',
    reset: 'Kararları sıfırla',
    verified: 'KPI yayıma hazır',
    held: 'KPI yayımı engellendi',
    sales: (count, cents) => `Arıza örneğinde ${count} doğrulanmış satış, ${cents} ABD senti gelir.`,
    quarantine: count => `Doğrulama: karantinadaki ${count} kayıt hesaba katıldı.`,
    discard: 'Doğrulama: paketleri atmak kayıt mutabakatını bozdu.',
    dedup: (unique, raw) => `Yeniden işleme örneği: teslim edilen ${raw} sentten ${unique} sent doğrulandı.`,
    doubled: (unique, raw) => `Yeniden işleme örneği: ${raw} sentlik ham toplam, ${unique} sentlik gerçek geliri şişirir.`,
    queue: (peak, final, cost, passed) => `Akış örneği: en yüksek gecikme ${peak}, son gecikme ${final}, maliyet ${cost} birim. ${passed ? 'Süre ve bütçe hedefi karşılandı.' : 'Kapasite hedefi kaçırıldı.'}`,
    recovered: 'Bronze: özgün satırlar saatlik manifest ile eşleşiyor. Kapsam doğrulandı.',
    gap: 'Bronze: özgün kaynak bulunamadı. Eksik saat raporu engelliyor.',
    measured: 'Veri ambarı: boyutu değiştirmeden önce aynı sorguda süreyi ve kredileri karşılaştır.',
    unmeasured: 'Veri ambarı: maliyet etkisi belirsiz. Ölçüme dayalı tahmin çıkana kadar büyütmeyi beklet.',
    shipped: 'CI/CD: gerekli kontroller geçince simüle edilen değişiklik dağıtılabilir.',
    stalled: 'CI/CD: dağıtımı durdur ve son doğrulanmış paketi koru.',
    enforced: 'Kalite kontrolü: kapsam, tekillik ve mutabakat geçtikten sonra yayımla.',
    bypass: 'Kalite kontrolü: kontrol atlanamaz. Geçici gelir yayımlanmadı.',
    review: 'Yapay zekâ: yardımcı bir açıklama taslağı hazırlayabilir. Analist, paylaşmadan önce kanıtı denetler.',
    manual: 'Yapay zekâ: bir kişi inceleyene kadar açıklamayı özel taslak olarak tut.',
  },
};

const keys = ['invalid', 'duplicate', 'lag', 'missing', 'cost', 'ci', 'kpi', 'ai'];
const sum = values => [...values].reduce((total, value) => total + value, 0);
const deliveredCents = sum(purchases.map(row => row.cents));
const deduplicatedCents = sum(new Map(purchases.map(row => [row.transaction_id, row.cents])).values());

function textNode(tag, value) {
  const element = document.createElement(tag);
  element.textContent = value;
  return element;
}

export function renderCapstone(container, state = {}) {
  const words = sayAll(copy);
  const previous = selectedControls.get(container) ?? {};
  const title = textNode('h3', words.title);
  const summary = textNode('p', words.description);
  const controls = document.createElement('div');
  controls.className = 'controls';
  controls.setAttribute('role', 'group');
  controls.setAttribute('aria-label', words.controls);
  const inputs = Object.fromEntries(keys.map(key => {
    const label = textNode('label', words[key]);
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.name = key;
    input.checked = state.off ? !state.off.includes(key) : previous[key] ?? true;
    label.prepend(input);
    controls.append(label);
    return [key, input];
  }));
  const result = document.createElement('output');
  const details = document.createElement('ul');
  const reset = textNode('button', words.reset);
  reset.type = 'button';

  function update() {
    const choices = Object.fromEntries(keys.map(key => [key, inputs[key].checked]));
    selectedControls.set(container, choices);
    state.off = keys.filter(key => !choices[key]);
    const incident = fixtures.incident[choices.invalid
      ? '2 workers · balanced · quarantine · committed' : '2 workers · balanced · discard · committed'];
    const traffic = fixtures.traffic[choices.lag ? '2 workers · balanced' : '1 workers · skewed'];
    const bronze = fixtures.revenue[choices.missing ? 'available · restore' : 'unavailable · restore'];
    const eligible = incident.release && choices.duplicate && traffic.passed && bronze.verified && choices.kpi;
    const release = eligible && choices.ci;
    result.textContent = release
      ? `${words.verified}. ${words.sales(incident.sales, incident.revenue_cents)}`
      : words.held;

    const explanations = [
      incident.gates.packet_accounting ? words.quarantine(incident.quarantine.length) : words.discard,
      (choices.duplicate ? words.dedup : words.doubled)(deduplicatedCents, deliveredCents),
      words.queue(traffic.peak_lag, traffic.final_lag, traffic.cost_units, traffic.passed),
      bronze.verified ? words.recovered : words.gap,
      choices.cost ? words.measured : words.unmeasured,
      choices.ci ? words.shipped : words.stalled,
      choices.kpi ? words.enforced : words.bypass,
      choices.ai ? words.review : words.manual,
    ];
    details.replaceChildren(...explanations.map(value => textNode('li', value)));
  }

  controls.addEventListener('change', update);
  reset.addEventListener('click', () => {
    Object.values(inputs).forEach(input => { input.checked = true; });
    // The picture above listens to the same event as for a single decision.
    controls.dispatchEvent(new Event('change', {bubbles: true}));
  });
  container.append(title, summary, controls, result, details, reset);
  update();
}
