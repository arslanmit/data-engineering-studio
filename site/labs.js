import fixtures from './mission-fixtures.js';
import {renderCapstone} from './capstone.js';
import {LANGUAGES, t as text} from './languages.js';
import {JOBS, JOB_NAMES, knownAt, readLevel} from './scenes-learn.js';
import {language, say} from './studio-state.js';

/** The words in the language of the learner. They may also be the choices of a list. */
const t = (...words) => say(text(...words));

function element(parent, tag, text = '') {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}

function select(parent, label, options, value) {
  const input = element(element(parent, 'label', label), 'select');
  for (const [key, title] of Object.entries(options)) input.add(new Option(title, key));
  input.value = value;
  return input;
}

function editLevel(panel, state) {
  const label = element(panel, 'label', t('JSON level token · Browser simulation', 'Level als JSON-Wert · Simulation im Browser', 'JSON bölüm değeri · Tarayıcı simülasyonu'));
  const input = element(label, 'input');
  input.type = 'text';
  input.value = state.token ?? '"6"';
  input.maxLength = 50;
  const result = element(panel, 'output');
  const check = element(panel, 'button', t('Check type', 'Typ prüfen', 'Tipi denetle'));
  input.oninput = () => {
    state.token = input.value;
    result.textContent = '';
  };
  check.onclick = () => {
    result.textContent = readLevel(input.value.trim()).result;
  };
}

function packetLab(panel, state) {
  const records = Object.values(fixtures.packets).flat().sort((a, b) => a.line - b.line);
  const choices = Object.fromEntries(records.map(row => [row.line, t('Line ', 'Zeile ', 'Satır ') + row.line]));
  const picker = select(panel, t('Synthetic event', 'Synthetisches Event', 'Sentetik olay'), choices, state.line ?? '5');
  const raw = element(panel, 'pre');
  const inspect = element(panel, 'button', t('Reveal decision', 'Entscheidung zeigen', 'Kararı göster'));
  const result = element(panel, 'output');
  function show() {
    if (state.line !== picker.value) state.revealed = false;
    state.line = picker.value;
    const record = records[Number(picker.value) - 1];
    raw.textContent = record.raw ?? JSON.stringify(record.event);
    const decide = () => {
      state.revealed = true;
      result.textContent = record.reason
        ? t('Quarantine', 'Quarantäne', 'Karantina') + ' · ' + record.reason
        : t('Accepted', 'Angenommen', 'Kabul edildi');
    };
    result.textContent = '';
    if (state.revealed) decide();
    inspect.onclick = decide;
  }
  picker.onchange = show;
  show();
}

function trafficLab(panel, state, showConfig, showPartitions) {
  const controls = element(panel, 'div');
  controls.className = 'controls';
  const count = select(controls, t('Workers', 'Worker', 'İşleyici'), {1:1, 2:2, 3:3, 4:4}, state.workers ?? '1');
  const route = select(controls, t('Routing', 'Verteilung', 'Dağılım'),
    t({balanced:'Balanced', skewed:'Skewed'}, {balanced:'Gleichmäßig', skewed:'Ungleich'}, {balanced:'Dengeli', skewed:'Dengesiz'}), state.route ?? 'skewed');
  const config = showConfig ? element(panel, 'pre') : null;
  const bars = element(panel, 'div');
  bars.className = 'bars';
  element(panel, 'small', t('Queued events by second', 'Wartende Events je Sekunde', 'Saniyeye göre kuyruktaki olay sayısı'));
  const result = element(panel, 'output');
  const partitions = showPartitions ? element(panel, 'ul') : null;
  function update() {
    state.workers = count.value;
    state.route = route.value;
    const data = fixtures.traffic[count.value + ' workers · ' + route.value];
    if (config) {
      config.textContent = 'traffic = {\n  workers = ' + count.value + '\n  routing = "' + route.value + '"\n}';
    }
    bars.replaceChildren();
    for (const tick of data.timeline) {
      const bar = element(bars, 'span');
      bar.style.height = (tick.lag / 900 * 100) + '%';
      bar.title = tick.second + ' s · ' + tick.lag;
    }
    if (partitions) {
      partitions.replaceChildren();
      const final = data.timeline.at(-1).partition_lag;
      for (const [worker, assignment] of data.assignments.entries()) {
        for (const partition of assignment) {
          const peak = Math.max(...data.timeline.map(tick => tick.partition_lag[partition]));
          const description = t(`Partition ${partition} · Worker ${worker + 1} · Peak ${peak} · Remaining ${final[partition]}`, `Partition ${partition} · Worker ${worker + 1} · Maximum ${peak} · Rest ${final[partition]}`, `Bölüm ${partition} · İşleyici ${worker + 1} · Tepe ${peak} · Kalan ${final[partition]}`);
          element(partitions, 'li', description);
        }
      }
    }
    const values = t(`Peak ${data.peak_lag} · Remaining ${data.final_lag} · Cost ${data.cost_units}/36`, `Maximum ${data.peak_lag} · Rest ${data.final_lag} · Kosten ${data.cost_units}/36`, `Tepe ${data.peak_lag} · Kalan ${data.final_lag} · Maliyet ${data.cost_units}/36`);
    result.textContent = values + ' · ' + (data.passed
      ? t('Target met', 'Ziel erreicht', 'Hedef karşılandı') : t('Target missed', 'Ziel verfehlt', 'Hedef kaçtı'));
  }
  controls.onchange = update;
  update();
}

function sqlLab(panel, state) {
  const controls = element(panel, 'div');
  controls.className = 'controls';
  const dataset = select(controls, t('Dataset', 'Testdaten', 'Veri seti'), {
    replay: t('Purchase replay', 'Wiederholter Kauf', 'Tekrarlanan satın alma'),
    alternate: t('Three distinct transactions', 'Drei verschiedene Transaktionen', 'Üç farklı işlem'),
  }, state.dataset ?? 'replay');
  const strategy = select(controls, t('Query', 'Abfrage', 'Sorgu'), {
    raw: t('Raw deliveries', 'Rohe Zustellungen', 'Ham teslimatlar'),
    amount: t('Group by amount', 'Nach Betrag gruppieren', 'Tutara göre grupla'),
    transaction: t('Group by transaction ID', 'Nach Transaktions-ID gruppieren', 'İşlem kimliğine göre grupla'),
  }, state.strategy ?? 'raw');
  const query = element(panel, 'pre');
  const rows = element(panel, 'pre');
  const result = element(panel, 'output');
  function update() {
    state.dataset = dataset.value;
    state.strategy = strategy.value;
    const entry = fixtures.sql[strategy.value];
    const returned = entry.results[dataset.value];
    query.textContent = entry.query;
    rows.textContent = ['transaction_id | cents', ...returned.map(row => row.join(' | '))].join('\n');
    const cents = returned.reduce((total, row) => total + row[1], 0);
    const verdicts = t({
      raw: 'Repeated deliveries inflate revenue.',
      amount: 'Independent sales at the same price collapse into one.',
      transaction: 'One sale per transaction verified for this fixture.',
    }, {
      raw: 'Doppelte Zustellungen blähen den Umsatz auf.',
      amount: 'Unabhängige Verkäufe zum selben Preis fallen zu einem zusammen.',
      transaction: 'Für diese Testdaten geprüft: ein Verkauf je Transaktion.',
    }, {
      raw: 'Yinelenen teslimatlar geliri şişiriyor.',
      amount: 'Aynı tutardaki bağımsız satışlar birleşiyor.',
      transaction: 'Sentetik veri için işlem başına bir satış doğrulandı.',
    });
    result.textContent = t('Query total', 'Summe der Abfrage', 'Sorgu toplamı') + ' · ' + cents + t(' cents. ', ' Cent. ', ' sent. ') + verdicts[strategy.value];
  }
  controls.onchange = update;
  update();
}

function backfillLab(panel, state) {
  element(panel, 'p', t('Synthetic hourly reconciliation · Results computed at build time', 'Synthetischer Abgleich je Stunde · Ergebnisse beim Build berechnet', 'Sentetik saatlik mutabakat · Yayın öncesi hesaplanan sonuçlar'));
  const controls = element(panel, 'div');
  controls.className = 'controls';
  const archive = select(controls, t('Archive', 'Archiv', 'Arşiv'), t({available: 'Original source', unavailable: 'Source missing', mismatch: 'Source digest differs'}, {available: 'Originalquelle', unavailable: 'Quelle fehlt', mismatch: 'Digest der Quelle weicht ab'}, {available: 'Özgün kaynak', unavailable: 'Kaynak eksik', mismatch: 'Kaynak özeti farklı'}), state.archive ?? 'available');
  const action = select(controls, t('Action', 'Aktion', 'İşlem'), t({audit: 'Audit', restore: 'Restore'}, {audit: 'Prüfen', restore: 'Wiederherstellen'}, {audit: 'Denetle', restore: 'Geri yükle'}), state.action ?? 'audit');
  const hours = element(panel, 'ul');
  const outcome = element(panel, 'output');
  const labels = t({verified: 'Verified', verified_empty: 'Verified empty', recoverable: 'Recoverable',
       recovered: 'Restored', source_missing: 'Source missing', source_mismatch: 'Source digest mismatch'}, {verified: 'Geprüft', verified_empty: 'Geprüft und leer', recoverable: 'Wiederherstellbar',
       recovered: 'Wiederhergestellt', source_missing: 'Quelle fehlt', source_mismatch: 'Digest der Quelle weicht ab'}, {verified: 'Doğrulandı', verified_empty: 'Boş olduğu doğrulandı', recoverable: 'Kurtarılabilir',
       recovered: 'Geri yüklendi', source_missing: 'Kaynak eksik', source_mismatch: 'Kaynak özeti uyuşmuyor'});
  function update() {
    state.archive = archive.value;
    state.action = action.value;
    const report = fixtures.revenue[archive.value + ' · ' + action.value];
    hours.replaceChildren();
    for (const hour of report.hours) {
      const status = labels[hour.status] ?? hour.status;
      element(hours, 'li', `${hour.hour} · ${status} · ${hour.target_after}/${hour.expected}`);
    }
    outcome.textContent = report.verified
      ? t(`${report.sales} sales · ${report.revenue_cents} cents`, `${report.sales} Verkäufe · ${report.revenue_cents} Cent`, `${report.sales} satış · ${report.revenue_cents} sent`)
      : t('Revenue report blocked.', 'Umsatzbericht gesperrt.', 'Gelir raporu engellendi.');
  }
  controls.onchange = update;
  update();
}

function growthLab(panel, state) {
  element(panel, 'p', t('Synthetic campaign · Change ad spend and the revenue source.', 'Synthetische Kampagne · Ändere die Werbeausgaben und die Quelle für den Umsatz.', 'Sentetik kampanya · Reklam harcamasını ve gelir kaynağını değiştir.'));
  const controls = element(panel, 'div');
  controls.className = 'controls';
  // The slider of the picture knows more amounts than this list. The chosen one is always in it.
  const amounts = [...new Set([0, 10, 20, Number(state.spend ?? 10)])];
  const spend = select(controls, t('Spend (USD)', 'Ausgaben (USD)', 'Harcama (USD)'), Object.fromEntries(amounts.map(value => [value, String(value)])), state.spend ?? '10');
  const source = select(controls, t('Revenue source', 'Umsatzquelle', 'Gelir kaynağı'), t({raw: 'Raw deliveries', transaction: 'Deduplicated transactions'}, {raw: 'Rohe Zustellungen', transaction: 'Deduplizierte Transaktionen'}, {raw: 'Ham teslimatlar', transaction: 'Tekilleştirilmiş işlemler'}), state.revenueSource ?? 'transaction');
  const result = element(panel, 'output');
  function update() {
    state.spend = spend.value;
    state.revenueSource = source.value;
    const rows = fixtures.sql[source.value].results.replay;
    const cents = rows.reduce((sum, row) => sum + row[1], 0);
    const {locale} = LANGUAGES[language()];
    const revenue = (cents / 100).toLocaleString(locale, {style: 'currency', currency: 'USD', currencyDisplay: 'code'});
    const ratio = Number(spend.value) ? (cents / 100 / Number(spend.value)).toLocaleString(locale, {
      style: 'percent', minimumFractionDigits: 1, maximumFractionDigits: 1,
    }) : t('undefined (zero spend)', 'nicht definiert (keine Ausgaben)', 'hesaplanamaz (harcama sıfır)');
    result.textContent = `${t('Revenue', 'Umsatz', 'Gelir')} ${revenue} · ROAS ${ratio}`;
  }
  controls.onchange = update;
  update();
}

function featureLab(panel, state) {
  element(panel, 'p', t('Synthetic player · Compare feature event time and availability. Freshness limit is 30 minutes.', 'Synthetischer Spieler · Vergleiche, wann ein Feature entstand und ab wann es verfügbar war. Es gilt 30 Minuten lang als aktuell.', 'Sentetik oyuncu · Özelliğin olay ve erişim zamanlarını karşılaştır. Tazelik sınırı 30 dakika.'));
  element(panel, 'pre', t('Event (UTC) | Available (UTC) | Level\n10:00       | 10:05           | 4\n10:20       | 10:45           | 8', 'Event (UTC) | Verfügbar (UTC) | Level\n10:00       | 10:05           | 4\n10:20       | 10:45           | 8', 'Olay (UTC) | Erişilebilir (UTC) | Seviye\n10:00      | 10:05             | 4\n10:20      | 10:45             | 8'));
  // The slider of the picture knows every minute. The chosen one is always in this list.
  const times = [...new Set(['10:02', '10:25', '10:40', '10:50', state.decision ?? '10:25'])].sort();
  const time = select(panel, t('Decision time (UTC)', 'Zeit der Entscheidung (UTC)', 'Karar saati (UTC)'), Object.fromEntries(times.map(value => [value, value])), state.decision ?? '10:25');
  const result = element(panel, 'output');
  function update() {
    state.decision = time.value;
    const {why, level, age} = knownAt(Number(time.value.slice(3)));
    if (why === 'early') {
      result.textContent = t('Default offer · Feature unavailable at decision time.', 'Standardangebot · Feature war noch nicht verfügbar.', 'Varsayılan teklif · Özellik henüz erişilebilir değil.');
    } else if (why === 'stale') {
      result.textContent = t('Default offer · Feature is stale.', 'Standardangebot · Feature ist veraltet.', 'Varsayılan teklif · Özellik eski.');
    } else {
      result.textContent = t(`Level ${level} · Feature age ${age} minutes`, `Level ${level} · Alter des Features: ${age} Minuten`, `Seviye ${level} · Özellik yaşı ${age} dakika`);
    }
  }
  time.onchange = update;
  update();
}

function governanceLab(panel, state) {
  element(panel, 'p', t('Governance simulation · Select a tool request and inspect the decision record.', 'Governance-Simulation · Wähle eine Anfrage an ein Werkzeug und sieh dir das Protokoll der Entscheidung an.', 'Yönetişim simülasyonu · Bir araç isteği seç ve karar kaydını incele.'));
  const request = select(panel, t('Tool request', 'Anfrage', 'Araç isteği'), t({read: 'Read verified KPI', raw: 'Read restricted raw table', publish: 'Publish a KPI explanation'}, {read: 'Geprüften KPI lesen', raw: 'Gesperrte Rohtabelle lesen', publish: 'Erklärung zum KPI veröffentlichen'}, {read: 'Doğrulanmış KPI’ı oku', raw: 'Kısıtlı ham tabloyu oku', publish: 'KPI açıklamasını yayımla'}),
    state.toolRequest ?? 'read');
  const review = select(panel, t('Human review', 'Prüfung durch Menschen', 'İnsan incelemesi'), t({pending: 'Pending', approved: 'Approved'}, {pending: 'Steht aus', approved: 'Freigegeben'}, {pending: 'Bekliyor', approved: 'Onaylandı'}),
    state.toolReview ?? 'pending');
  const decision = element(panel, 'output');
  const audit = element(panel, 'pre');
  function update() {
    state.toolRequest = request.value;
    state.toolReview = review.value;
    review.disabled = request.value !== 'publish';
    const status = request.value === 'raw' ? 'denied'
      : request.value === 'publish' && review.value === 'pending' ? 'awaiting_review' : 'allowed';
    const reason = request.value === 'raw' ? 'restricted_table'
      : request.value === 'read' ? 'verified_aggregate_scope'
      : status === 'awaiting_review' ? 'human_review_required' : 'review_approved';
    const messages = t({
      denied: 'Denied · Raw table is outside the access scope.',
      awaiting_review: 'Held · Publication requires human approval.',
      allowed: 'Allowed · The request meets the policy conditions.',
    }, {
      denied: 'Abgelehnt · Die Rohtabelle liegt außerhalb der Zugriffsrechte.',
      awaiting_review: 'Zurückgehalten · Vor dem Veröffentlichen muss ein Mensch zustimmen.',
      allowed: 'Erlaubt · Die Anfrage erfüllt die Regeln.',
    }, {
      denied: 'Reddedildi · Ham tablo erişim kapsamı dışında.',
      awaiting_review: 'Bekletildi · Yayımdan önce insan onayı gerekli.',
      allowed: 'İzin verildi · İstek geçerli politika koşullarını karşılıyor.',
    });
    decision.textContent = messages[status];
    audit.textContent = JSON.stringify({request: request.value, status, reason}, null, 2);
  }
  request.onchange = update;
  review.onchange = update;
  update();
}

function warehouseLab(panel, state) {
  element(panel, 'p', t('Synthetic reconciliation · Sample rows represent the warehouse result.', 'Synthetischer Abgleich · Beispielzeilen stehen für das Ergebnis des Warehouse.', 'Sentetik mutabakat · Sağdaki ambar sonucu örnek veriyle temsil edilir.'));
  const scenario = select(panel, t('Warehouse scenario', 'Fall im Warehouse', 'Ambar senaryosu'), t({matched: 'Same transactions', cutoff: 'Missing transaction', identity: 'Same total, different transaction'}, {matched: 'Gleiche Transaktionen', cutoff: 'Eine Transaktion fehlt', identity: 'Gleiche Summe, andere Transaktion'}, {matched: 'Aynı işlemler', cutoff: 'Eksik işlem', identity: 'Aynı toplam, farklı işlem'}),
    state.warehouse ?? 'identity');
  const source = fixtures.sql.transaction.results.replay;
  const rows = element(panel, 'pre');
  const outcome = element(panel, 'output');
  function update() {
    state.warehouse = scenario.value;
    const target = new Map(scenario.value === 'cutoff' ? source.slice(0, -1) : source);
    if (scenario.value === 'identity') {
      const [id, cents] = source.at(-1);
      target.delete(id);
      target.set('C', cents); // The same made-up sale as in the picture.
    }
    const local = new Map(source);
    const ids = [...new Set([...local.keys(), ...target.keys()])].sort();
    const missing = '—';
    rows.textContent = [
      t('Transaction | Local (cents) | Warehouse (cents)', 'Transaktion | Lokal (Cent) | Warehouse (Cent)', 'İşlem | Yerel (sent) | Ambar (sent)'),
      ...ids.map(id => `${id} | ${local.get(id) ?? missing} | ${target.get(id) ?? missing}`),
    ].join('\n');
    const total = values => [...values.values()].reduce((sum, cents) => sum + cents, 0);
    const differences = ids.filter(id => local.get(id) !== target.get(id)).length;
    const status = t(differences ? `${differences} transaction IDs differ` : 'Transactions match', differences ? `${differences} Transaktions-${differences === 1 ? 'ID weicht' : 'IDs weichen'} ab` : 'Transaktionen stimmen überein', differences ? `${differences} işlem uyuşmuyor` : 'İşlemler eşleşiyor');
    outcome.textContent = t(`Local ${total(local)} cents · Warehouse ${total(target)} cents · ${status}`, `Lokal ${total(local)} Cent · Warehouse ${total(target)} Cent · ${status}`, `Yerel ${total(local)} sent · Ambar ${total(target)} sent · ${status}`);
  }
  scenario.onchange = update;
  update();
}

function rollbackLab(panel, state) {
  element(panel, 'p', t('Synthetic release · Check which schema the previous image can read.', 'Synthetisches Release · Prüfe, welches Schema das vorige Image lesen kann.', 'Sentetik yayın · Eski imajın hangi şemayı okuyabildiğini denetle.'));
  const controls = element(panel, 'div');
  controls.className = 'controls';
  const artifact = select(controls, t('Image reference', 'Verweis auf das Image', 'İmaj referansı'), t({tag: 'Mutable latest tag', digest: 'Verified image digest'}, {tag: 'Veränderliches Tag latest', digest: 'Geprüfter Image-Digest'}, {tag: 'Değişebilen latest etiketi', digest: 'Doğrulanmış imaj özeti'}), state.image ?? 'tag');
  const schema = select(controls, t('Current data schema', 'Aktuelles Datenschema', 'Mevcut veri şeması'), {
    v1: 'v1', v2: 'v2',
  }, state.schema ?? 'v2');
  const result = element(panel, 'output');
  const evidence = element(panel, 'pre');
  function update() {
    state.image = artifact.value;
    state.schema = schema.value;
    const verified = artifact.value === 'digest';
    const compatible = schema.value === 'v1';
    evidence.textContent = JSON.stringify({
      artifact: artifact.value,
      source_commit_verified: verified,
      supported_schema: 'v1',
      current_schema: schema.value,
      schema_compatible: compatible,
    }, null, 2);
    if (!verified) {
      result.textContent = t('Held · Verify image provenance.', 'Zurückgehalten · Prüfe die Herkunft des Images.', 'Bekletildi · İmajın kaynağını doğrula.');
    } else if (!compatible) {
      result.textContent = t('Blocked · The previous image cannot read schema v2.', 'Gesperrt · Das vorige Image kann Schema v2 nicht lesen.', 'Engellendi · Eski imaj v2 şemasını okuyamaz.');
    } else {
      result.textContent = t('Eligible for rehearsal · Image verified, schema compatible.', 'Bereit für die Probe · Image geprüft, Schema kompatibel.', 'Prova yapılabilir · İmaj doğrulandı, şema uyumlu.');
    }
  }
  controls.onchange = update;
  update();
}

function gateLab(panel, state) {
  const controls = element(panel, 'div');
  controls.className = 'controls';
  const nameOf = job => say(JOB_NAMES[job]);
  const switches = JOBS.map(job => {
    const label = element(controls, 'label');
    const input = element(label, 'input');
    input.type = 'checkbox';
    input.checked = state[job] ?? job !== 'scala';
    label.append(nameOf(job));
    return input;
  });
  const result = element(panel, 'output');
  function update() {
    const failed = JOBS.filter((job, index) => {
      state[job] = switches[index].checked;
      return !state[job];
    }).map(nameOf);
    result.textContent = failed.length
      ? t('Release blocked', 'Release gesperrt', 'Yayın engellendi') + ' · ' + failed.join(', ')
      : t('Ready for deployment on main', 'Bereit für das Deployment auf main', 'main üzerinde dağıtıma hazır');
  }
  controls.onchange = update;
  update();
  const evidence = element(panel, 'div');
  evidence.className = 'controls';
  const runs = 'https://github.com/arslanmit/data-engineering-studio/actions/runs/';
  element(evidence, 'a', t('Passing release', 'Erfolgreiches Release', 'Başarılı yayın')).href = runs + '49815339486';
  element(evidence, 'a', t('Deliberate failed check', 'Absichtlicher Fehlschlag', 'Kontrollü hata provası')).href = runs + '49815370967';
}

export function renderLab(panel, lesson, level, state) {
  panel.replaceChildren();
  if (lesson.id === 'sql' && level === 1) {
    element(panel, 'p', t('SQLite output · Synthetic queries executed at build time.', 'SQLite-Ausgabe · Synthetische Abfragen, beim Build ausgeführt.', 'SQLite çıktıları · Sentetik sorgular yayın öncesinde çalıştırıldı.'));
    sqlLab(panel, state);
    return;
  }
  if (level === 1) {
    element(panel, 'small', t('Code example · Local execution', 'Codebeispiel · Lokal ausführen', 'Örnek kod · Yerel çalıştırma'));
    element(panel, 'pre', lesson.code);
  }
  if (lesson.id === 'capstone') {
    renderCapstone(panel, state);
    return;
  }
  if (lesson.id === 'scala' && level === 1) {
    editLevel(panel, state);
  } else if (['airflow', 'quality'].includes(lesson.id)) {
    backfillLab(panel, state);
  } else if (lesson.id === 'docker') {
    rollbackLab(panel, state);
  } else if (lesson.id === 'ai') {
    governanceLab(panel, state);
  } else if (lesson.id === 'design') {
    featureLab(panel, state);
  } else if (lesson.id === 'growth') {
    growthLab(panel, state);
  } else if (lesson.id === 'warehouse') {
    warehouseLab(panel, state);
  } else if (lesson.id === 'ci') {
    element(panel, 'p', t('Simulation · Check the jobs that passed.', 'Simulation · Hake die Jobs ab, die bestanden haben.', 'Simülasyon · Geçen işleri işaretle.'));
    gateLab(panel, state);
  } else if (['scala', 'terraform', 'stream'].includes(lesson.id)) {
    element(panel, 'p', t('Synthetic results computed at build time', 'Synthetische Ergebnisse, beim Build berechnet', 'Derleme sırasında hesaplanan sentetik sonuçlar'));
    if (lesson.id === 'scala') packetLab(panel, state);
    else trafficLab(panel, state, lesson.id === 'terraform' && level === 1, lesson.id === 'stream');
  }
}
