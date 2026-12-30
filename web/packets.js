import {mission} from './mission.js';

const copy = {
  en: {
    title: 'Which packets can we trust?',
    brief: 'Seven packets arrive. Valid ones enter the analytics stream. The others go to quarantine with their original payload and a reason.',
    packets: 'Now you are the validator', instructions: 'Check each valid row', check: 'Run validation',
    source: 'Synthetic JSONL · Local Python', report: 'Routing report', total: 'Received',
    accepted: 'Accepted', quarantined: 'Quarantined', contract: 'Event contract',
    rule: 'Use schema version 1, an evt- ID with 1–12 digits, level_started or level_finished, and an integer level from 1 to 999. Extra fields and duplicate keys are invalid.',
    output: 'Routing decisions', code: 'Show executed Python', line: 'Line',
    loading: 'Loading synthetic packets…', initial: 'Select valid packets and run the validator.',
    pending: 'Validating packets…', error: 'Validation failed to run. Check that the local server is available and retry.',
    missing: 'The packet fixture could not load. Check the local server and reload this page.',
    correct: 'Every packet was routed correctly.', retry: 'Some selections differ. Review the decision for each line.',
    mismatch: ' · Your choice differs',
    reasons: {
      not_object: 'Expected a JSON object.', missing_field: 'Required field missing.',
      unexpected_field: 'Unknown field.', unsupported_schema: 'Unsupported schema version.',
      invalid_event_id: 'Invalid event ID.', invalid_event_type: 'Unknown event type.',
      invalid_level: 'Level must be an integer from 1 to 999.', invalid_json: 'Invalid JSON.',
      duplicate_key: 'Duplicate field name.',
    },
  },
  de: {
    title: 'Welchen Paketen können wir vertrauen?',
    brief: 'Sieben Pakete kommen an. Die gültigen gehen in den Stream für die Analyse. Die anderen gehen mit ihrem Originalinhalt und einem Grund in die Quarantäne.',
    packets: 'Jetzt prüfst du', instructions: 'Hake jede gültige Zeile an', check: 'Prüfung starten',
    source: 'Synthetisches JSONL · Lokales Python', report: 'Bericht zur Prüfung', total: 'Empfangen',
    accepted: 'Angenommen', quarantined: 'In Quarantäne', contract: 'Event-Vertrag',
    rule: 'Verlangt sind Schemaversion 1, eine ID aus evt- und 1–12 Ziffern, der Typ level_started oder level_finished und als Level eine ganze Zahl von 1 bis 999. Zusätzliche Felder und doppelte Schlüssel sind ungültig.',
    output: 'Die Entscheidung je Zeile', code: 'Ausgeführtes Python anzeigen', line: 'Zeile',
    loading: 'Synthetische Pakete werden geladen …', initial: 'Wähle die gültigen Pakete und starte die Prüfung.',
    pending: 'Die Pakete werden geprüft …', error: 'Die Prüfung konnte nicht laufen. Sieh nach, ob der lokale Server erreichbar ist, und versuche es noch einmal.',
    missing: 'Die Pakete konnten nicht geladen werden. Prüfe den lokalen Server und lade die Seite neu.',
    correct: 'Du hast jedes Paket richtig zugeordnet.', retry: 'Du hast nicht überall richtig gewählt. Sieh dir die Entscheidung zu jeder Zeile an.',
    mismatch: ' · Du hast anders gewählt',
    reasons: {
      not_object: 'Erwartet wird ein JSON-Objekt.', missing_field: 'Ein Pflichtfeld fehlt.',
      unexpected_field: 'Unbekanntes Feld.', unsupported_schema: 'Diese Schemaversion wird nicht unterstützt.',
      invalid_event_id: 'Ungültige Event-ID.', invalid_event_type: 'Unbekannter Event-Typ.',
      invalid_level: 'Das Level muss eine ganze Zahl von 1 bis 999 sein.', invalid_json: 'Ungültiges JSON.',
      duplicate_key: 'Ein Feldname kommt doppelt vor.',
    },
  },
  tr: {
    title: 'Hangi paketlere güvenebiliriz?',
    brief: 'Yedi paket geliyor. Geçerli olanlar analitik akışa girer. Diğerleri, özgün içeriği ve gerekçesiyle birlikte karantinaya ayrılır.',
    packets: 'Şimdi doğrulayıcı sensin', instructions: 'Geçerli satırları işaretle', check: 'Doğrulamayı çalıştır',
    source: 'Sentetik JSONL · Yerel Python', report: 'Yönlendirme raporu', total: 'Gelen',
    accepted: 'Kabul edilen', quarantined: 'Karantinaya alınan', contract: 'Olay sözleşmesi',
    rule: 'Şema sürümü 1 olmalı. Kimlik evt- ile başlamalı ve 1–12 rakam içermeli. Olay türü level_started veya level_finished, seviye ise 1–999 arası bir tam sayı olmalı. Ek alanlar ve yinelenen anahtarlar geçersizdir.',
    output: 'Satır bazında kararlar', code: 'Çalışan Python kodunu göster', line: 'Satır',
    loading: 'Sentetik paketler yükleniyor…', initial: 'Geçerli paketleri seç ve doğrulamayı çalıştır.',
    pending: 'Paketler doğrulanıyor…', error: 'Doğrulama çalıştırılamadı. Yerel sunucuyu kontrol edip yeniden dene.',
    missing: 'Paket dosyası yüklenemedi. Yerel sunucuyu kontrol edip sayfayı yenile.',
    correct: 'Tüm paketler doğru yönlendirildi.', retry: 'Bazı seçimler farklı. Her satırın kararını incele.',
    mismatch: ' · Seçimin farklı',
    reasons: {
      not_object: 'JSON nesnesi bekleniyordu.', missing_field: 'Zorunlu alan eksik.',
      unexpected_field: 'Bilinmeyen alan.', unsupported_schema: 'Desteklenmeyen şema sürümü.',
      invalid_event_id: 'Geçersiz olay kimliği.', invalid_event_type: 'Bilinmeyen olay türü.',
      invalid_level: 'Seviye 1–999 arası bir tam sayı olmalı.', invalid_json: 'Geçersiz JSON.',
      duplicate_key: 'Alan adı yinelenmiş.',
    },
  },
};

const byId = id => document.getElementById(id);
const checked = () => [...document.querySelectorAll('#packet-list input:checked')].map(input => input.value);
const TWINS = 2; // The gate that answers the question. The gates behind it are the task of the learner, and only the run opens them.
const upToTheTwins = packets => ({
  ...packets, after: {gate: TWINS, all: false}, play: {...packets.play, to: ({all}) => all ? packets.play.to : TWINS},
  controls: ({all}) => packets.controls.map(control => ({...control, max: all ? control.max : TWINS})),
  tell(state, view) {
    const told = packets.tell(state, view);
    return state.all || state.gate !== TWINS ? told
      : {en: told.en + ' Which of them get through all gates? Now you choose.', de: told.de + ' Welche kommen durch alle Tore? Jetzt wählst du.', tr: told.tr + ' Hangileri bütün kapılardan geçer? Şimdi sen seç.'};
  },
});

const {needs} = mission({
  id: 'packets', copy, api: '/api/packets', scene: import('./scenes-learn.js').then(({scenes}) => upToTheTwins(scenes.packets)),
  ask: () => ({accepted: checked().join(',')}),
  toPicture: () => ({}), begin: {gate: TWINS, all: false}, after: () => ({all: true}),
  judge: (report, words) => [report.correct, report.correct ? words.correct : words.retry],
  draw(words, report) {
    document.querySelectorAll('[data-line]').forEach(node => { node.textContent = `${words.line} ${node.dataset.line}`; });
    if (!report) return;
    byId('received').textContent = report.decisions.length;
    byId('accepted').textContent = report.accepted;
    byId('quarantined').textContent = report.quarantined;
    byId('validator').textContent = report.code;
    const mine = checked();
    byId('decisions').replaceChildren(...report.decisions.map(decision => {
      const accepted = decision.status === 'accepted', item = document.createElement('li'), status = document.createElement('strong');
      status.textContent = words[decision.status];
      item.append(status);
      if (!accepted) item.append(` · ${words.reasons[decision.reason]}`);
      if (accepted !== mine.includes(String(decision.line))) item.append(words.mismatch);
      return item;
    }));
  },
});

needs('loading');
try {
  const response = await fetch('/fixtures/packets');
  if (!response.ok) throw new Error(`Fixture unavailable: ${response.status}`);
  const text = await response.text();
  byId('packet-list').replaceChildren(...text.replace(/\r?\n$/, '').split(/\r?\n/).map((raw, index) => {
    const label = document.createElement('label'), checkbox = document.createElement('input'), title = document.createElement('strong'), code = document.createElement('code');
    label.className = 'packet';
    checkbox.type = 'checkbox';
    checkbox.value = String(index + 1);
    title.id = `packet-line-${index + 1}`;
    title.dataset.line = checkbox.value;
    checkbox.setAttribute('aria-labelledby', title.id);
    code.append(...raw.split(/(?<=,)/).flatMap(part => [part, document.createElement('wbr')])); // A long line breaks between two fields.
    label.append(checkbox, title, code);
    return label;
  }));
  needs();
} catch (error) {
  console.warn(error);
  needs('missing');
}
