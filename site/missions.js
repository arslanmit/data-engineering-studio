import fixtures from './mission-fixtures.js';

const missions = {
  traffic: {
    title: 'Traffic Storm',
    question: 'Which worker count and partition routing keep lag under control within budget?',
    summary: r => `Peak lag: ${r.peak_lag}. Final lag: ${r.final_lag}. Cost units: ${r.cost_units}. ${r.passed ? 'Target met.' : 'Target missed.'}`,
  },
  packets: {
    title: 'Corrupted Packets',
    question: 'Which events pass validation, and why are others quarantined?',
    summary: rows => `${rows.length} packets. Expand the output to inspect each validation decision.`,
  },
  recovery: {
    title: 'Frozen Pipeline',
    question: 'Which checkpoint restores the interrupted ledger completely?',
    summary: r => `Checkpoint: ${r.checkpoint_after}. Replayed events: ${r.replayed_ids.length}. ${r.verified ? 'Ledger verified.' : 'Report blocked.'}`,
  },
  revenue: {
    title: 'Missing Revenue',
    question: 'When is the original archive sufficient to restore the missing hour?',
    summary: r => r.verified ? `Verified sales: ${r.sales}. Revenue: ${r.revenue_cents} USD cents.` : 'Report blocked. At least one hour could not be verified.',
  },
  incident: {
    title: 'Ultimate Incident',
    question: 'Which combination of routing, quarantine and replay lets you release the KPI?',
    summary: r => r.release ? `KPI released. Sales: ${r.sales}. Revenue: ${r.revenue_cents} USD cents.` : 'KPI blocked. Inspect the gate results for details.',
  },
};

const turkish = {
  text: {
    academy: 'Akademi',
    title: 'Görev Laboratuvarı', intro: 'Site oluşturulurken Python veri hattının ürettiği sentetik sonuçlarla kararları karşılaştır.',
    choose: 'Bir senaryo seç', mission: 'Görev', case: 'Senaryo', source: 'Python kaynak kodunu incele',
    result: 'Sonuç', inspect: 'Veri hattı çıktısını incele (JSON)', noscript: 'Senaryoları karşılaştırmak için JavaScript’i etkinleştir.',
  },
  traffic: {
    question: 'Hangi işleyici sayısı ve bölüm dağılımı bütçe içinde kuyruk gecikmesini azaltıyor?',
    summary: r => `En yüksek gecikme: ${r.peak_lag}. Kalan gecikme: ${r.final_lag}. Maliyet birimi: ${r.cost_units}. ${r.passed ? 'Hedef karşılandı.' : 'Hedef karşılanmadı.'}`,
  },
  packets: {
    question: 'Hangi olaylar doğrulamayı geçiyor, diğerleri neden karantinaya alınıyor?',
    summary: rows => `${rows.length} paket. Kararları görmek için çıktıyı aç.`,
  },
  recovery: {
    question: 'Hangi kontrol noktası kesilen işlemi eksiksiz kurtarıyor?',
    summary: r => `Kontrol noktası: ${r.checkpoint_after}. Yeniden işlenen olay: ${r.replayed_ids.length}. ${r.verified ? 'Kayıt defteri doğrulandı.' : 'Rapor engellendi.'}`,
  },
  revenue: {
    question: 'Özgün arşiv hangi durumda eksik saati geri getirebilir?',
    summary: r => r.verified ? `Doğrulanan satış: ${r.sales}. Gelir: ${r.revenue_cents} ABD senti.` : 'Rapor engellendi. En az bir saat doğrulanamadı.',
  },
  incident: {
    question: 'Hangi yönlendirme, karantina ve yeniden işleme seçimi KPI yayımına izin veriyor?',
    summary: r => r.release ? `KPI yayımlandı. Satış: ${r.sales}. Gelir: ${r.revenue_cents} ABD senti.` : 'KPI yayımı engellendi. Kontrol sonuçlarını incele.',
  },
};
const caseWords = {
  balanced: 'dengeli', skewed: 'dengesiz', Balanced: 'Dengeli', quarantine: 'karantina', discard: 'sil',
  committed: 'kalıcı kontrol noktası', beginning: 'başlangıç', optimistic: 'iyimser kontrol noktası',
  available: 'arşiv mevcut', unavailable: 'arşiv yok', mismatch: 'arşiv eşleşmiyor',
  audit: 'denetle', restore: 'geri yükle', 'Accepted packets': 'Kabul edilen paketler',
  'Quarantined packets': 'Karantinaya alınan paketler',
};

function caseLabel(key) {
  if (locale === 'en') return key;
  return key.split(' · ').map(part => caseWords[part] || part.replace(/ workers$/, ' işleyici')).join(' · ');
}

const language = document.querySelector('#language');
const english = Object.fromEntries([...document.querySelectorAll('[data-text]')].map(node => [node.dataset.text, node.textContent]));
let locale = localStorage.getItem('studio-language') === 'tr' ? 'tr' : 'en';
const missionCopy = () => (locale === 'tr' ? turkish : missions)[mission.value];

const mission = document.querySelector('#mission');
const choice = document.querySelector('#case');
const summary = document.querySelector('#result-summary');
const output = document.querySelector('#result-json');
const source = document.querySelector('#source');

function renderCase() {
  const result = fixtures[mission.value][choice.value];
  summary.textContent = missionCopy().summary(result);
  output.textContent = JSON.stringify(result, null, 2);
}

function renderMission() {
  const previous = choice.value;
  document.querySelector('#question').textContent = missionCopy().question;
  source.href = `https://github.com/arslanmit/data-engineering-studio/blob/main/pipeline/${mission.value}.py`;
  choice.replaceChildren(...Object.keys(fixtures[mission.value]).map(key => new Option(caseLabel(key), key)));
  if (Object.hasOwn(fixtures[mission.value], previous)) choice.value = previous;
  renderCase();
}

for (const [key, config] of Object.entries(missions)) {
  mission.add(new Option(config.title, key));
}
const requested = new URLSearchParams(location.search).get('mission');
if (Object.hasOwn(missions, requested)) mission.value = requested;
mission.addEventListener('change', renderMission);
choice.addEventListener('change', renderCase);

function renderLanguage() {
  document.documentElement.lang = locale;
  const strings = locale === 'tr' ? turkish.text : english;
  document.title = strings.title + ' · Data Engineering Studio';
  language.lang = locale === 'tr' ? 'en' : 'tr';
  language.textContent = locale === 'tr' ? 'EN' : 'TR';
  language.setAttribute('aria-label', locale === 'tr' ? 'English' : 'Türkçe');
  document.querySelectorAll('[data-text]').forEach(node => {
    node.textContent = strings[node.dataset.text];
  });
  renderMission();
}
language.addEventListener('click', () => {
  locale = locale === 'en' ? 'tr' : 'en';
  localStorage.setItem('studio-language', locale);
  renderLanguage();
});
renderLanguage();
