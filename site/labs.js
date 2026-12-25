import fixtures from './mission-fixtures.js';
import {renderCapstone} from './capstone.js';
import {JOBS, JOB_NAMES, knownAt, readLevel} from './scenes-learn.js';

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

function editLevel(panel, tr, state) {
  const label = element(panel, 'label', tr ? 'JSON bölüm değeri · Tarayıcı simülasyonu' : 'JSON level token · Browser simulation');
  const input = element(label, 'input');
  input.type = 'text';
  input.value = state.token ?? '"6"';
  input.maxLength = 50;
  const result = element(panel, 'output');
  const check = element(panel, 'button', tr ? 'Tipi denetle' : 'Check type');
  input.oninput = () => {
    state.token = input.value;
    result.textContent = '';
  };
  check.onclick = () => {
    result.textContent = readLevel(input.value.trim()).result;
  };
}

function packetLab(panel, tr, state) {
  const records = Object.values(fixtures.packets).flat().sort((a, b) => a.line - b.line);
  const choices = Object.fromEntries(records.map(row => [row.line, (tr ? 'Satır ' : 'Line ') + row.line]));
  const picker = select(panel, tr ? 'Sentetik olay' : 'Synthetic event', choices, state.line ?? '5');
  const raw = element(panel, 'pre');
  const inspect = element(panel, 'button', tr ? 'Kararı göster' : 'Reveal decision');
  const result = element(panel, 'output');
  function show() {
    if (state.line !== picker.value) state.revealed = false;
    state.line = picker.value;
    const record = records[Number(picker.value) - 1];
    raw.textContent = record.raw ?? JSON.stringify(record.event);
    const decide = () => {
      state.revealed = true;
      result.textContent = record.reason
        ? (tr ? 'Karantina' : 'Quarantine') + ' · ' + record.reason
        : (tr ? 'Kabul edildi' : 'Accepted');
    };
    result.textContent = '';
    if (state.revealed) decide();
    inspect.onclick = decide;
  }
  picker.onchange = show;
  show();
}

function trafficLab(panel, tr, state, showConfig, showPartitions) {
  const controls = element(panel, 'div');
  controls.className = 'controls';
  const count = select(controls, tr ? 'İşleyici' : 'Workers', {1:1, 2:2, 3:3, 4:4}, state.workers ?? '1');
  const route = select(controls, tr ? 'Dağılım' : 'Routing',
    tr ? {balanced:'Dengeli', skewed:'Dengesiz'} : {balanced:'Balanced', skewed:'Skewed'}, state.route ?? 'skewed');
  const config = showConfig ? element(panel, 'pre') : null;
  const bars = element(panel, 'div');
  bars.className = 'bars';
  element(panel, 'small', tr ? 'Saniyeye göre kuyruktaki olay sayısı' : 'Queued events by second');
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
          const description = tr
            ? `Bölüm ${partition} · İşleyici ${worker + 1} · Tepe ${peak} · Kalan ${final[partition]}`
            : `Partition ${partition} · Worker ${worker + 1} · Peak ${peak} · Remaining ${final[partition]}`;
          element(partitions, 'li', description);
        }
      }
    }
    const values = tr
      ? `Tepe ${data.peak_lag} · Kalan ${data.final_lag} · Maliyet ${data.cost_units}/36`
      : `Peak ${data.peak_lag} · Remaining ${data.final_lag} · Cost ${data.cost_units}/36`;
    result.textContent = values + ' · ' + (data.passed
      ? (tr ? 'Hedef karşılandı' : 'Target met') : (tr ? 'Hedef kaçtı' : 'Target missed'));
  }
  controls.onchange = update;
  update();
}

function sqlLab(panel, tr, state) {
  const controls = element(panel, 'div');
  controls.className = 'controls';
  const dataset = select(controls, tr ? 'Veri seti' : 'Dataset', {
    replay: tr ? 'Tekrarlanan satın alma' : 'Purchase replay',
    alternate: tr ? 'Üç farklı işlem' : 'Three distinct transactions',
  }, state.dataset ?? 'replay');
  const strategy = select(controls, tr ? 'Sorgu' : 'Query', {
    raw: tr ? 'Ham teslimatlar' : 'Raw deliveries',
    amount: tr ? 'Tutara göre grupla' : 'Group by amount',
    transaction: tr ? 'İşlem kimliğine göre grupla' : 'Group by transaction ID',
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
    const verdicts = tr ? {
      raw: 'Yinelenen teslimatlar geliri şişiriyor.',
      amount: 'Aynı tutardaki bağımsız satışlar birleşiyor.',
      transaction: 'Sentetik veri için işlem başına bir satış doğrulandı.',
    } : {
      raw: 'Repeated deliveries inflate revenue.',
      amount: 'Independent sales at the same price collapse into one.',
      transaction: 'One sale per transaction verified for this fixture.',
    };
    result.textContent = (tr ? 'Sorgu toplamı' : 'Query total') + ' · ' + cents + (tr ? ' sent. ' : ' cents. ') + verdicts[strategy.value];
  }
  controls.onchange = update;
  update();
}

function backfillLab(panel, tr, state) {
  element(panel, 'p', tr ? 'Sentetik saatlik mutabakat · Yayın öncesi hesaplanan sonuçlar'
    : 'Synthetic hourly reconciliation · Results computed at build time');
  const controls = element(panel, 'div');
  controls.className = 'controls';
  const archive = select(controls, tr ? 'Arşiv' : 'Archive', tr
    ? {available: 'Özgün kaynak', unavailable: 'Kaynak eksik', mismatch: 'Kaynak özeti farklı'}
    : {available: 'Original source', unavailable: 'Source missing', mismatch: 'Source digest differs'}, state.archive ?? 'available');
  const action = select(controls, tr ? 'İşlem' : 'Action', tr
    ? {audit: 'Denetle', restore: 'Geri yükle'} : {audit: 'Audit', restore: 'Restore'}, state.action ?? 'audit');
  const hours = element(panel, 'ul');
  const outcome = element(panel, 'output');
  const labels = tr
    ? {verified: 'Doğrulandı', verified_empty: 'Boş olduğu doğrulandı', recoverable: 'Kurtarılabilir',
       recovered: 'Geri yüklendi', source_missing: 'Kaynak eksik', source_mismatch: 'Kaynak özeti uyuşmuyor'}
    : {verified: 'Verified', verified_empty: 'Verified empty', recoverable: 'Recoverable',
       recovered: 'Restored', source_missing: 'Source missing', source_mismatch: 'Source digest mismatch'};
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
      ? (tr ? `${report.sales} satış · ${report.revenue_cents} sent` : `${report.sales} sales · ${report.revenue_cents} cents`)
      : (tr ? 'Gelir raporu engellendi.' : 'Revenue report blocked.');
  }
  controls.onchange = update;
  update();
}

function growthLab(panel, tr, state) {
  element(panel, 'p', tr
    ? 'Sentetik kampanya · Reklam harcamasını ve gelir kaynağını değiştir.'
    : 'Synthetic campaign · Change ad spend and the revenue source.');
  const controls = element(panel, 'div');
  controls.className = 'controls';
  // The slider of the picture knows more amounts than this list. The chosen one is always in it.
  const amounts = [...new Set([0, 10, 20, Number(state.spend ?? 10)])];
  const spend = select(controls, tr ? 'Harcama (USD)' : 'Spend (USD)', Object.fromEntries(amounts.map(value => [value, String(value)])), state.spend ?? '10');
  const source = select(controls, tr ? 'Gelir kaynağı' : 'Revenue source', tr
    ? {raw: 'Ham teslimatlar', transaction: 'Tekilleştirilmiş işlemler'}
    : {raw: 'Raw deliveries', transaction: 'Deduplicated transactions'}, state.revenueSource ?? 'transaction');
  const result = element(panel, 'output');
  function update() {
    state.spend = spend.value;
    state.revenueSource = source.value;
    const rows = fixtures.sql[source.value].results.replay;
    const cents = rows.reduce((sum, row) => sum + row[1], 0);
    const locale = tr ? 'tr-TR' : 'en-US';
    const revenue = (cents / 100).toLocaleString(locale, {style: 'currency', currency: 'USD', currencyDisplay: 'code'});
    const ratio = Number(spend.value) ? (cents / 100 / Number(spend.value)).toLocaleString(locale, {
      style: 'percent', minimumFractionDigits: 1, maximumFractionDigits: 1,
    }) : (tr ? 'hesaplanamaz (harcama sıfır)' : 'undefined (zero spend)');
    result.textContent = `${tr ? 'Gelir' : 'Revenue'} ${revenue} · ROAS ${ratio}`;
  }
  controls.onchange = update;
  update();
}

function featureLab(panel, tr, state) {
  element(panel, 'p', tr
    ? 'Sentetik oyuncu · Özelliğin olay ve erişim zamanlarını karşılaştır. Tazelik sınırı 30 dakika.'
    : 'Synthetic player · Compare feature event time and availability. Freshness limit is 30 minutes.');
  element(panel, 'pre', tr
    ? 'Olay (UTC) | Erişilebilir (UTC) | Seviye\n10:00      | 10:05             | 4\n10:20      | 10:45             | 8'
    : 'Event (UTC) | Available (UTC) | Level\n10:00       | 10:05           | 4\n10:20       | 10:45           | 8');
  // The slider of the picture knows every minute. The chosen one is always in this list.
  const times = [...new Set(['10:02', '10:25', '10:40', '10:50', state.decision ?? '10:25'])].sort();
  const time = select(panel, tr ? 'Karar saati (UTC)' : 'Decision time (UTC)', Object.fromEntries(times.map(value => [value, value])), state.decision ?? '10:25');
  const result = element(panel, 'output');
  function update() {
    state.decision = time.value;
    const {why, level, age} = knownAt(Number(time.value.slice(3)));
    if (why === 'early') {
      result.textContent = tr ? 'Varsayılan teklif · Özellik henüz erişilebilir değil.'
        : 'Default offer · Feature unavailable at decision time.';
    } else if (why === 'stale') {
      result.textContent = tr ? 'Varsayılan teklif · Özellik eski.'
        : 'Default offer · Feature is stale.';
    } else {
      result.textContent = tr ? `Seviye ${level} · Özellik yaşı ${age} dakika`
        : `Level ${level} · Feature age ${age} minutes`;
    }
  }
  time.onchange = update;
  update();
}

function governanceLab(panel, tr, state) {
  element(panel, 'p', tr
    ? 'Yönetişim simülasyonu · Bir araç isteği seç ve karar kaydını incele.'
    : 'Governance simulation · Select a tool request and inspect the decision record.');
  const request = select(panel, tr ? 'Araç isteği' : 'Tool request', tr
    ? {read: 'Doğrulanmış KPI’ı oku', raw: 'Kısıtlı ham tabloyu oku', publish: 'KPI açıklamasını yayımla'}
    : {read: 'Read verified KPI', raw: 'Read restricted raw table', publish: 'Publish a KPI explanation'},
    state.toolRequest ?? 'read');
  const review = select(panel, tr ? 'İnsan incelemesi' : 'Human review', tr
    ? {pending: 'Bekliyor', approved: 'Onaylandı'} : {pending: 'Pending', approved: 'Approved'},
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
    const messages = tr ? {
      denied: 'Reddedildi · Ham tablo erişim kapsamı dışında.',
      awaiting_review: 'Bekletildi · Yayımdan önce insan onayı gerekli.',
      allowed: 'İzin verildi · İstek geçerli politika koşullarını karşılıyor.',
    } : {
      denied: 'Denied · Raw table is outside the access scope.',
      awaiting_review: 'Held · Publication requires human approval.',
      allowed: 'Allowed · The request meets the policy conditions.',
    };
    decision.textContent = messages[status];
    audit.textContent = JSON.stringify({request: request.value, status, reason}, null, 2);
  }
  request.onchange = update;
  review.onchange = update;
  update();
}

function warehouseLab(panel, tr, state) {
  element(panel, 'p', tr
    ? 'Sentetik mutabakat · Sağdaki ambar sonucu örnek veriyle temsil edilir.'
    : 'Synthetic reconciliation · Sample rows represent the warehouse result.');
  const scenario = select(panel, tr ? 'Ambar senaryosu' : 'Warehouse scenario', tr
    ? {matched: 'Aynı işlemler', cutoff: 'Eksik işlem', identity: 'Aynı toplam, farklı işlem'}
    : {matched: 'Same transactions', cutoff: 'Missing transaction', identity: 'Same total, different transaction'},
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
      tr ? 'İşlem | Yerel (sent) | Ambar (sent)' : 'Transaction | Local (cents) | Warehouse (cents)',
      ...ids.map(id => `${id} | ${local.get(id) ?? missing} | ${target.get(id) ?? missing}`),
    ].join('\n');
    const total = values => [...values.values()].reduce((sum, cents) => sum + cents, 0);
    const differences = ids.filter(id => local.get(id) !== target.get(id)).length;
    const status = tr
      ? (differences ? `${differences} işlem uyuşmuyor` : 'İşlemler eşleşiyor')
      : (differences ? `${differences} transaction IDs differ` : 'Transactions match');
    outcome.textContent = tr
      ? `Yerel ${total(local)} sent · Ambar ${total(target)} sent · ${status}`
      : `Local ${total(local)} cents · Warehouse ${total(target)} cents · ${status}`;
  }
  scenario.onchange = update;
  update();
}

function rollbackLab(panel, tr, state) {
  element(panel, 'p', tr
    ? 'Sentetik yayın · Eski imajın hangi şemayı okuyabildiğini denetle.'
    : 'Synthetic release · Check which schema the previous image can read.');
  const controls = element(panel, 'div');
  controls.className = 'controls';
  const artifact = select(controls, tr ? 'İmaj referansı' : 'Image reference', tr
    ? {tag: 'Değişebilen latest etiketi', digest: 'Doğrulanmış imaj özeti'}
    : {tag: 'Mutable latest tag', digest: 'Verified image digest'}, state.image ?? 'tag');
  const schema = select(controls, tr ? 'Mevcut veri şeması' : 'Current data schema', {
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
      result.textContent = tr ? 'Bekletildi · İmajın kaynağını doğrula.'
        : 'Held · Verify image provenance.';
    } else if (!compatible) {
      result.textContent = tr ? 'Engellendi · Eski imaj v2 şemasını okuyamaz.'
        : 'Blocked · The previous image cannot read schema v2.';
    } else {
      result.textContent = tr ? 'Prova yapılabilir · İmaj doğrulandı, şema uyumlu.'
        : 'Eligible for rehearsal · Image verified, schema compatible.';
    }
  }
  controls.onchange = update;
  update();
}

function gateLab(panel, tr, state) {
  const controls = element(panel, 'div');
  controls.className = 'controls';
  const nameOf = job => typeof JOB_NAMES[job] === 'string' ? JOB_NAMES[job] : JOB_NAMES[job][tr ? 'tr' : 'en'];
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
      ? (tr ? 'Yayın engellendi' : 'Release blocked') + ' · ' + failed.join(', ')
      : (tr ? 'main üzerinde dağıtıma hazır' : 'Ready for deployment on main');
  }
  controls.onchange = update;
  update();
  const evidence = element(panel, 'div');
  evidence.className = 'controls';
  const runs = 'https://github.com/arslanmit/data-engineering-studio/actions/runs/';
  element(evidence, 'a', tr ? 'Başarılı yayın' : 'Passing release').href = runs + '49815339486';
  element(evidence, 'a', tr ? 'Kontrollü hata provası' : 'Deliberate failed check').href = runs + '49815370967';
}

export function renderLab(panel, lesson, tr, level, state) {
  panel.replaceChildren();
  if (lesson.id === 'sql' && level === 1) {
    element(panel, 'p', tr ? 'SQLite çıktıları · Sentetik sorgular yayın öncesinde çalıştırıldı.' : 'SQLite output · Synthetic queries executed at build time.');
    sqlLab(panel, tr, state);
    return;
  }
  if (level === 1) {
    element(panel, 'small', tr ? 'Örnek kod · Yerel çalıştırma' : 'Code example · Local execution');
    element(panel, 'pre', lesson.code);
  }
  if (lesson.id === 'capstone') {
    renderCapstone(panel, tr, state);
    return;
  }
  if (lesson.id === 'scala' && level === 1) {
    editLevel(panel, tr, state);
  } else if (['airflow', 'quality'].includes(lesson.id)) {
    backfillLab(panel, tr, state);
  } else if (lesson.id === 'docker') {
    rollbackLab(panel, tr, state);
  } else if (lesson.id === 'ai') {
    governanceLab(panel, tr, state);
  } else if (lesson.id === 'design') {
    featureLab(panel, tr, state);
  } else if (lesson.id === 'growth') {
    growthLab(panel, tr, state);
  } else if (lesson.id === 'warehouse') {
    warehouseLab(panel, tr, state);
  } else if (lesson.id === 'ci') {
    element(panel, 'p', tr ? 'Simülasyon · Geçen işleri işaretle.' : 'Simulation · Check the jobs that passed.');
    gateLab(panel, tr, state);
  } else if (['scala', 'terraform', 'stream'].includes(lesson.id)) {
    element(panel, 'p', tr ? 'Derleme sırasında hesaplanan sentetik sonuçlar' : 'Synthetic results computed at build time');
    if (lesson.id === 'scala') packetLab(panel, tr, state);
    else trafficLab(panel, tr, state, lesson.id === 'terraform' && level === 1, lesson.id === 'stream');
  }
}
