const descriptions = {
  en: {
    purchaseLink: 'Purchase Replay', trafficLink: 'Traffic Storm', packetsLink: 'Corrupted Packets', recoveryLink: 'Frozen Pipeline', revenueLink: 'Missing Revenue', incidentLink: 'Ultimate Incident',
    context: 'Data Odyssey / Data quality', title: 'Which packets can we trust?',
    brief: 'Select every record that can enter the analytics stream. The others go to quarantine with their original payload and a reason.',
    packets: 'Incoming packets', instructions: 'Check each valid row', check: 'Run validation',
    source: 'Synthetic JSONL · Local Python', report: 'Routing report', total: 'Received',
    accepted: 'Accepted', quarantined: 'Quarantined', contract: 'Event contract',
    rule: 'Use schema version 1, an evt- ID with 1–12 digits, level_started or level_finished, and an integer level from 1 to 999. Extra fields and duplicate keys are invalid.',
    output: 'Routing decisions', code: 'Show executed Python', line: 'Line',
    loading: 'Loading synthetic packets…', initial: 'Select valid packets and run the validator.',
    checking: 'Validating packets…', error: 'Validation failed to run. Check that the local server is available and retry.',
    fixtureError: 'The packet fixture could not load. Check the local server and reload this page.',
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
  tr: {
    purchaseLink: 'Yinelenen Satın Alma', trafficLink: 'Trafik Artışı', packetsLink: 'Bozuk Paketler', recoveryLink: 'Durmuş Veri Hattı', revenueLink: 'Eksik Gelir', incidentLink: 'Birleşik Arıza',
    context: 'Data Odyssey / Veri kalitesi', title: 'Hangi paketlere güvenebiliriz?',
    brief: 'Analitik akışa girebilecek tüm kayıtları seç. Diğer kayıtlar, özgün içeriği ve gerekçesiyle birlikte karantinaya ayrılır.',
    packets: 'Gelen paketler', instructions: 'Geçerli satırları işaretle', check: 'Doğrulamayı çalıştır',
    source: 'Sentetik JSONL · Yerel Python', report: 'Yönlendirme raporu', total: 'Gelen',
    accepted: 'Kabul edilen', quarantined: 'Karantinaya alınan', contract: 'Olay sözleşmesi',
    rule: 'Şema sürümü 1 olmalı. Kimlik evt- ile başlamalı ve 1–12 rakam içermeli. Olay türü level_started veya level_finished, seviye ise 1–999 arası bir tam sayı olmalı. Ek alanlar ve yinelenen anahtarlar geçersizdir.',
    output: 'Satır bazında kararlar', code: 'Çalışan Python kodunu göster', line: 'Satır',
    loading: 'Sentetik paketler yükleniyor…', initial: 'Geçerli paketleri seç ve doğrulamayı çalıştır.',
    checking: 'Paketler doğrulanıyor…', error: 'Doğrulama çalıştırılamadı. Yerel sunucuyu kontrol edip yeniden dene.',
    fixtureError: 'Paket dosyası yüklenemedi. Yerel sunucuyu kontrol edip sayfayı yenile.',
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
const form = byId('packets-form');
const run = form.querySelector('button');
let language = 'en';
let state = 'loading';
let result;
let checked = [];

function render() {
  const strings = descriptions[language];
  document.documentElement.lang = language;
  byId('language').lang = language === 'en' ? 'tr' : 'en';
  byId('language').textContent = language === 'en' ? 'TR' : 'EN';
  byId('language').setAttribute('aria-label', language === 'en' ? 'Türkçe' : 'English');
  document.querySelectorAll('[data-copy]').forEach(node => {
    node.textContent = strings[node.dataset.copy];
  });
  document.querySelectorAll('[data-line]').forEach(node => {
    node.textContent = `${strings.line} ${node.dataset.line}`;
  });
  const feedback = byId('feedback');
  feedback.textContent = strings[state];
  if (['correct', 'retry', 'error'].includes(state)) feedback.dataset.outcome = state;
  else delete feedback.dataset.outcome;
  byId('totals').hidden = !result;
  byId('validation-output').hidden = !result;
  if (!result) return;

  byId('received').textContent = result.decisions.length;
  byId('accepted').textContent = result.accepted;
  byId('quarantined').textContent = result.quarantined;
  byId('validator').textContent = result.code;
  const rows = result.decisions.map(decision => {
    const accepted = decision.status === 'accepted';
    const matches = accepted === checked.includes(String(decision.line));
    const item = document.createElement('li');
    const status = document.createElement('strong');
    status.textContent = strings[decision.status];
    item.append(status);
    if (!accepted) item.append(` · ${strings.reasons[decision.reason]}`);
    if (!matches) item.append(strings.mismatch);
    return item;
  });
  byId('decisions').replaceChildren(...rows);
}

async function loadFixture() {
  try {
    const response = await fetch('/fixtures/packets');
    if (!response.ok) throw new Error('Fixture unavailable');
    const text = await response.text();
    const rows = text.replace(/\r?\n$/, '').split(/\r?\n/).map((raw, index) => {
      const label = document.createElement('label');
      label.className = 'packet';
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.name = 'accepted';
      checkbox.value = String(index + 1);
      const content = document.createElement('span');
      const title = document.createElement('strong');
      title.id = `packet-line-${index + 1}`;
      title.dataset.line = checkbox.value;
      checkbox.setAttribute('aria-labelledby', title.id);
      const code = document.createElement('code');
      code.textContent = raw;
      content.append(title, code);
      label.append(checkbox, content);
      return label;
    });
    byId('packet-list').replaceChildren(...rows);
    state = 'initial';
    run.disabled = false;
  } catch {
    state = 'fixtureError';
  }
  render();
}

byId('language').addEventListener('click', () => {
  language = language === 'en' ? 'tr' : 'en';
  render();
});

form.addEventListener('change', () => {
  state = 'initial';
  result = undefined;
  render();
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  checked = new FormData(form).getAll('accepted');
  const fieldset = form.querySelector('fieldset');
  fieldset.disabled = true;
  run.disabled = true;
  result = undefined;
  state = 'checking';
  render();
  try {
    const query = new URLSearchParams({accepted: checked.join(',')});
    const response = await fetch('/api/packets?' + query);
    if (!response.ok) throw new Error('Validator unavailable');
    result = await response.json();
    state = result.correct ? 'correct' : 'retry';
  } catch {
    state = 'error';
  } finally {
    fieldset.disabled = false;
    run.disabled = false;
    render();
  }
});

render();
loadFixture();
