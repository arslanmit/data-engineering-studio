const copy = {
  en: {
    mission: 'Game Economy', purchaseLink: 'Purchase Replay', trafficLink: 'Traffic Storm', packetsLink: 'Corrupted Packets', recoveryLink: 'Frozen Pipeline', revenueLink: 'Missing Revenue', incidentLink: 'Ultimate Incident',
    headline: 'Three deliveries.\nHow many sales?',
    intro: 'Two fictional customers each paid $4.99. The first confirmation arrived again. Select the deliveries that count as sales.',
    deliveries: 'Purchase deliveries', select: 'Include in the report',
    first: 'First delivery', replay: 'Replay', run: 'Check with SQL',
    source: 'Synthetic data · Local DuckDB', report: 'Revenue report',
    initial: 'Choose deliveries and check your result.',
    correct: 'Correct. You selected one delivery for each transaction.',
    retry: 'Try again. Select one delivery for A and one for B.',
    error: 'The local calculation could not run. Check that the Studio server is running.',
    selected: 'Your selection', raw: 'Raw revenue', verified: 'Verified revenue', sales: 'Unique sales',
    lineage: 'Follow the data',
    input: 'The synthetic JSONL fixture contains two purchases and one repeated delivery.',
    bronze: 'Every valid delivery is written to Parquet. Bronze retains the repeated record for inspection.',
    sql: 'DuckDB checks for conflicting amounts, then ranks deliveries within each transaction and counts the first.',
    kpi: 'Compare your decision with the verified result. The report reads the Parquet file during each check.',
  },
  tr: {
    mission: 'Oyun Ekonomisi', purchaseLink: 'Yinelenen Satın Alma', trafficLink: 'Trafik Artışı', packetsLink: 'Bozuk Paketler', recoveryLink: 'Durmuş Veri Hattı', revenueLink: 'Eksik Gelir', incidentLink: 'Birleşik Arıza',
    headline: 'Üç teslimat.\nKaç satış?',
    intro: 'İki kurgusal oyuncu 4,99 USD ödedi. İlk ödeme bildirimi yeniden geldi. Satış olarak sayılacak teslimatları seç.',
    deliveries: 'Satın alma teslimatları', select: 'Rapora dahil et',
    first: 'İlk teslimat', replay: 'Yeniden teslim', run: 'SQL ile kontrol et',
    source: 'Sentetik veri · Yerel DuckDB', report: 'Gelir raporu',
    initial: 'Teslimatları seç ve sonucunu kontrol et.',
    correct: 'Doğru. Her işlem için bir teslimat seçtin.',
    retry: 'Yeniden dene. A için bir, B için bir teslimat seç.',
    error: 'Yerel hesaplama çalıştırılamadı. Studio sunucusunun çalıştığını kontrol et.',
    selected: 'Seçimin', raw: 'Ham gelir', verified: 'Doğrulanmış gelir', sales: 'Benzersiz satış',
    lineage: 'Veriyi izle',
    input: 'Sentetik JSONL dosyasında iki satın alma ve bir yeniden teslim kaydı var.',
    bronze: 'Her geçerli teslimat Parquet dosyasına yazılır. Bronze, tekrar kaydını inceleme için saklar.',
    sql: 'DuckDB önce tutar çakışmalarını denetler, sonra her işlemin teslimatlarını sıralayıp ilkini sayar.',
    kpi: 'Kararını doğrulanmış sonuçla karşılaştır. Rapor her kontrolde Parquet dosyasını okur.',
  },
};

const byId = id => document.getElementById(id);
const form = byId('mission');
const run = form.querySelector('button');
const languageButton = byId('language');
const steps = [...document.querySelectorAll('[data-step]')];
let language = 'en';
let activeStage = 'input';
let outcome = 'initial';
let report;

function money(cents) {
  return new Intl.NumberFormat(language === 'en' ? 'en-US' : 'tr-TR', {
    style: 'currency', currency: 'USD', currencyDisplay: language === 'en' ? 'symbol' : 'code',
  }).format(cents / 100);
}

function render() {
  const strings = copy[language];
  document.documentElement.lang = language;
  document.querySelectorAll('[data-copy]').forEach(node => {
    if (node.id !== 'feedback') node.textContent = strings[node.dataset.copy];
  });
  languageButton.lang = language === 'en' ? 'tr' : 'en';
  languageButton.textContent = language === 'en' ? 'TR' : 'EN';
  languageButton.setAttribute('aria-label', language === 'en' ? 'Türkçe' : 'English');
  document.querySelectorAll('.amount').forEach(node => { node.textContent = money(499); });
  const feedback = byId('feedback');
  feedback.textContent = strings[outcome];
  if (outcome === 'initial') delete feedback.dataset.outcome;
  else feedback.dataset.outcome = outcome;
  byId('totals').hidden = !report;
  if (report) {
    byId('selected-value').textContent = money(report.selected_cents);
    byId('raw-value').textContent = money(report.raw_cents);
    byId('verified-value').textContent = money(report.revenue_cents);
    byId('sales-value').textContent = report.sales;
  }
  steps.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.step === activeStage)));
  byId('stage-detail').textContent = strings[activeStage];
  byId('stage-code').hidden = !(activeStage === 'sql' && report);
  byId('stage-code').firstElementChild.textContent = report ? report.quality_sql + ';\n\n' + report.sql + ';' : '';
}

languageButton.addEventListener('click', () => {
  language = language === 'en' ? 'tr' : 'en';
  render();
});

steps.forEach(button => button.addEventListener('click', () => {
  activeStage = button.dataset.step;
  render();
}));

form.addEventListener('change', () => {
  if (report || outcome !== 'initial') {
    report = undefined;
    outcome = 'initial';
    render();
  }
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  const checked = [...form.querySelectorAll('input:checked')].map(input => input.value);
  const fieldset = form.querySelector('fieldset');
  run.disabled = true;
  fieldset.disabled = true;
  try {
    const response = await fetch('/api/report?' + new URLSearchParams({selected: checked.join(',')}));
    if (!response.ok) throw new Error('Request failed');
    report = await response.json();
    outcome = report.correct ? 'correct' : 'retry';
  } catch {
    report = undefined;
    outcome = 'error';
  } finally {
    run.disabled = false;
    fieldset.disabled = false;
    render();
  }
});

[run, languageButton, ...steps].forEach(button => { button.disabled = false; });
render();
