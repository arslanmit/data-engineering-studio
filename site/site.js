import deliveries from './fixture.js';

const language = document.querySelector('#language');
const labMenu = document.querySelector('.lab-menu');
const form = document.querySelector('#purchase');
const results = document.querySelector('#metrics');
const status = document.querySelector('#status');
const unique = new Map();
const duplicateRows = [];
let conflict = false;
let locale = localStorage.getItem('studio-language') === 'tr' ? 'tr' : 'en';
let selectedRows;

for (const [index, row] of deliveries.entries()) {
  if (unique.has(row.transaction_id)) {
    duplicateRows.push(index);
    if (unique.get(row.transaction_id) !== row.cents) conflict = true;
  } else {
    unique.set(row.transaction_id, row.cents);
  }
}

const copy = {
  tr: {
    academy: 'Akademi',
    architecture: 'Mimari Stüdyosu',
    analytics: 'SQL ve dbt',
    resilience: 'Dayanıklılık Laboratuvarı',
    streaming: 'Akış Laboratuvarı',
    operations: 'Operasyon Laboratuvarı',
    reliability: 'Güvenilirlik Laboratuvarı',
    missionLab: 'Görev Laboratuvarı', localTools: 'Yerel mühendislik araçlarını çalıştır', openMission: 'Görevi aç', skip: 'İçeriğe geç', play: 'Gelir görevini oyna', evidence: 'Kanıtlar',
    labs: 'Laboratuvarlar ve kanıtlar',
    title: 'Oyun olaylarından güvenilir kararlara.',
    intro: 'Oyun içi bir satın almanın veri hattından geçip doğrulanmış gelir raporuna nasıl yansıdığını takip et.',
    board: 'Mimari tasarım tahtası',
    simulator: 'Akış simülatörü',
    technical: 'Teknik diyagramlar',
    atlas: 'Görsel portföyü aç',
    journeyTitle: 'Satın alma olayı → gelir raporu',
    journeySource: 'Yakala', journeySourceNote: 'İşlem kimliğini ve tutarı kaydet',
    journeyStream: 'İşle', journeyStreamNote: 'Kafka’da oyuncuya göre bölümlendir ve Spark ilerlemesini kaydet',
    journeyVerify: 'Doğrula', journeyVerifyNote: 'Saatlik Bronze dosyalarında eksik olayları denetle',
    journeyReport: 'Raporla', journeyReportNote: 'Doğrulanmış satışları dbt ve DuckDB ile topla',
    journeyCaption: 'Oklar ayrı laboratuvarların anlatım sırasını gösterir. Örnekleri ve test sonuçlarını görmek için bir adım seç.',
    mode: 'Tarayıcı demosu · Sentetik veri', mission: 'Üç teslimat. Kaç satış?',
    brief: 'İki oyuncu eşit tutarda ödeme yaptı. Bir onay iki kez ulaştı. Her satış için tek teslimat seç.',
    choices: 'Gelir raporuna dahil et', run: 'Kararımı kontrol et', resultTitle: 'Gelir raporu',
    ready: 'Teslimatları seç ve sonucunu kontrol et.', selected: 'Seçili teslimat toplamı',
    raw: 'Ham teslimat toplamı', verified: 'Doğrulanan gelir', sales: 'Benzersiz satış',
    boundary: 'Örnek tarayıcında çalışır. Site seçimlerini bir arka uç hizmetine göndermez.',
    evidenceTitle: 'Arkasındaki mühendisliği incele', repo: 'Kaynak kod ve yerel kurulum',
    evidenceIntro: 'Altı yerel görev doğrulandı. Komutlar, beklenen sonuçlar ve test kapsamı için kanıtları incele.',
    purchaseSummary: 'Satın alımları kimliğe göre tekilleştir ve DuckDB’de geliri karşılaştır.',
    trafficSummary: 'Simülasyonda bölüm dağılımını, kuyruk gecikmesini ve tüketici maliyetini karşılaştır.',
    packetsSummary: 'Şemayı doğrula ve reddedilen paketleri gerekçeleriyle koru.',
    recoverySummary: 'Kalıcı defteri yeniden aç ve yarıda kalan teslimatı yeniden işle.',
    revenueSummary: 'Yalnızca beklenen özetle eşleşen özgün satırları geri yükle.',
    incidentSummary: 'Mutabakatı yapılan KPI’ı yayımlamadan önce dört kontrolü geç.',
    purchaseEvidence: 'Purchase Replay kanıtı', trafficEvidence: 'Traffic Storm kanıtı',
    packetsEvidence: 'Corrupted Packets kanıtı', recoveryEvidence: 'Frozen Pipeline kanıtı',
    revenueEvidence: 'Missing Revenue kanıtı', incidentEvidence: 'Ultimate Incident kanıtı',
    ci: 'GitHub Actions test geçmişi',
  },
};
const english = Object.fromEntries(Array.from(document.querySelectorAll('[data-text]'),
  node => [node.dataset.text, node.textContent]));
const messages = {
  en: {
    first: 'First delivery', replay: 'Repeated delivery',
    correct: 'Correct. Each transaction is counted once.',
    retry: 'Try again. Pick one delivery for A and one for B.',
    conflict: 'Conflicting amounts for an ID. Revenue is withheld.',
  },
  tr: {
    first: 'İlk teslimat', replay: 'Tekrar teslimat',
    correct: 'Doğru. Her işlem bir kez sayıldı.',
    retry: 'Yeniden dene. A için bir, B için bir teslimat seç.',
    conflict: 'Aynı kimliğin tutarları çakışıyor. Gelir bekletildi.',
  },
};

const container = document.querySelector('#deliveries');
for (const [index, row] of deliveries.entries()) {
  const label = document.createElement('label');
  label.className = 'delivery';
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.name = 'delivery';
  input.value = String(index);
  const name = document.createElement('span');
  const price = document.createElement('span');
  price.className = 'price';
  label.append(input, name, price);
  container.append(label);
}

function money(cents) {
  return new Intl.NumberFormat(locale === 'tr' ? 'tr-TR' : 'en-US', {
    currency: 'USD', style: 'currency', currencyDisplay: locale === 'tr' ? 'code' : 'symbol',
  }).format(cents / 100);
}

function sum(values) {
  return Array.from(values).reduce((total, cents) => total + cents, 0);
}

function render() {
  document.documentElement.lang = locale;
  const strings = locale === 'tr' ? copy.tr : english;
  const labels = messages[locale];
  language.lang = locale === 'tr' ? 'en' : 'tr';
  language.textContent = locale === 'tr' ? 'EN' : 'TR';
  language.setAttribute('aria-label', locale === 'tr' ? 'English' : 'Türkçe');
  document.querySelectorAll('[data-text]').forEach(node => {
    node.textContent = strings[node.dataset.text];
  });
  Array.from(container.children).forEach((row, index) => {
    const delivery = deliveries[index];
    row.children[1].textContent = `${delivery.transaction_id} · ${duplicateRows.includes(index) ? labels.replay : labels.first}`;
    row.children[2].textContent = money(delivery.cents);
  });
  delete status.dataset.outcome;
  results.hidden = !selectedRows || conflict;
  if (conflict) {
    status.textContent = labels.conflict;
    status.dataset.outcome = 'retry';
  } else if (selectedRows) {
    const distinct = new Set(selectedRows.map(row => row.transaction_id));
    const correct = distinct.size === unique.size && selectedRows.length === unique.size;
    status.textContent = labels[correct ? 'correct' : 'retry'];
    status.dataset.outcome = correct ? 'correct' : 'retry';
    document.querySelector('#selected').textContent = money(sum(selectedRows.map(row => row.cents)));
    document.querySelector('#raw').textContent = money(sum(deliveries.map(row => row.cents)));
    document.querySelector('#verified').textContent = money(sum(unique.values()));
    document.querySelector('#sales').textContent = unique.size;
  }
}

language.addEventListener('click', () => {
  locale = locale === 'en' ? 'tr' : 'en';
  localStorage.setItem('studio-language', locale);
  render();
});
labMenu.addEventListener('keydown', event => {
  if (event.key === 'Escape' && labMenu.open) {
    labMenu.open = false;
    labMenu.querySelector('summary').focus();
  }
});
labMenu.querySelector('a[href="#evidence"]').addEventListener('click', () => {
  labMenu.open = false;
});
form.addEventListener('change', () => {
  selectedRows = undefined;
  render();
});
form.addEventListener('submit', event => {
  event.preventDefault();
  selectedRows = new FormData(form).getAll('delivery').map(index => deliveries[Number(index)]);
  render();
});

form.querySelector('button').disabled = conflict;
render();
