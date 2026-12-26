import deliveries from './fixture.js';
import {offered} from './home.js';
import {show} from './scene-kit.js';
import {scenes} from './scenes-home.js';
import {art, evt, sign} from './stop-art.js';
import {kind} from './studio-shell.js';
import {askedAgain, daily, following, guessed, language, learned, onChange, progress, say, state, streak, today, visit} from './studio-state.js';
import {stations, stops, stopsOf} from './stops.js';

const form = document.querySelector('#purchase');
const results = document.querySelector('#metrics');
const status = document.querySelector('#status');
const el = id => document.getElementById(id);
const unique = new Map();
const duplicateRows = [];
let conflict = false;
let selectedRows;

for (const [index, row] of deliveries.entries()) {
  if (unique.has(row.transaction_id)) {
    duplicateRows.push(index);
    if (unique.get(row.transaction_id) !== row.cents) conflict = true;
  } else {
    unique.set(row.transaction_id, row.cents);
  }
}

const turkish = {
  localTools: 'Yerel mühendislik araçlarını çalıştır', skip: 'İçeriğe geç',
  title: 'Oyun olaylarından güvenilir kararlara.',
  intro: 'Bir olayla birlikte yedi istasyondan geç. Önce tahmin et, sonra gerçekte ne olduğunu gör ve her durakta bir fikir topla.',
  wayTitle: 'Stüdyodaki yolun', ideasTitle: 'Topladığın fikirler',
  ideasEmpty: 'Yanıtladığın her resim buraya bir fikir bırakır. İlki bir tık uzakta.',
  mission: 'Üç teslimat. Kaç satış?', own: 'Şimdi kendin seç',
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
};
const english = Object.fromEntries(Array.from(document.querySelectorAll('[data-text]'),
  node => [node.dataset.text, node.textContent]));
const messages = {
  en: {
    delivery: 'delivery', replay: 'repeats the first one',
    correct: 'Correct. Each transaction is counted once.',
    retry: 'Try again. Pick one delivery for A and one for B.',
    conflict: 'Conflicting amounts for an ID. Revenue is withheld.',
  },
  tr: {
    delivery: 'teslimat', replay: 'ilkinin tekrarı',
    correct: 'Doğru. Her işlem bir kez sayıldı.',
    retry: 'Yeniden dene. A için bir, B için bir teslimat seç.',
    conflict: 'Aynı kimliğin tutarları çakışıyor. Gelir bekletildi.',
  },
};
const t = (en, tr) => say({en, tr});
const mine = stops.filter(offered); // The local Studio has some of the stops. The others lead to the public site.

/* ---------- The way: seven stations with their stops ---------- */

function make(tag, look, words) {
  const element = document.createElement(tag);
  if (look) element.className = look;
  if (words !== undefined) element.textContent = words;
  return element;
}

function drawWay() {
  const saved = progress(), next = following(mine);
  el('way-key').replaceChildren(...[['new', t('new', 'yeni')], ['open', t('opened', 'açıldı')], ['done', t('done', 'tamam')]].map(([look, words]) => {
    const part = make('span', '', words), disc = make('i', 'disc');
    disc.dataset.state = look;
    part.prepend(disc);
    return part;
  }), ...['lesson', 'mission', 'lab'].map(name => {
    const part = make('span', '', kind({kind: name}));
    part.insertAdjacentHTML('afterbegin', sign(name));
    return part;
  }), ...mine.length < stops.length ? [make('span', '', t('↗ on the public site, with a progress of its own', '↗ genel sitede, ilerlemesi ayrı'))] : []);
  el('units').replaceChildren(...stations.map(place => {
    const unit = make('section', 'unit'), head = make('div', 'unit-head'), picture = make('div', 'unit-art'), words = make('div'), title = make('h3', '', say(place)), list = make('ol', 'path');
    const own = stopsOf(place.id), count = own.filter(offered), done = count.filter(stop => state(stop) === 'done').length;
    unit.id = place.id;
    unit.dataset.station = place.id;
    title.id = 'unit-' + place.id;
    unit.setAttribute('aria-labelledby', title.id);
    picture.innerHTML = art(place.id);
    words.append(title, make('p', '', say(place.idea)), make('small', '', count.length ? `${done} / ${count.length}` : t('↗ on the public site', '↗ genel sitede')));
    head.append(picture, words);
    list.setAttribute('role', 'list');
    list.append(...own.map(stop => {
      const item = make('li'), way = make('a', 'stop'), disc = make('span', 'disc'), look = state(stop, saved);
      way.href = stop.href;
      way.dataset.state = look;
      way.dataset.stop = stop.id;
      disc.dataset.state = look;
      disc.innerHTML = look === 'done' ? '<b aria-hidden="true">✓</b>' : sign(stop.kind);
      way.append(disc, make('strong', '', say(stop)), make('small', '', kind(stop) + (look === 'done' ? ', ' + t('done', 'tamam') : offered(stop) ? '' : ' ↗')));
      if (!offered(stop)) way.append(make('span', 'unseen', t('on the public site', 'genel sitede')));
      if (look === 'open') way.append(make('span', 'unseen', t('opened', 'açıldı')));
      if (stop === next) {
        way.classList.add('next');
        way.insertAdjacentHTML('afterbegin', `<span class="here">${evt('curious', 40)}</span>`);
        way.append(make('em', '', t('You are here', 'Buradasın')));
      }
      item.append(way);
      return item;
    }));
    unit.append(head, list);
    return unit;
  }));
}

function drawGuide() {
  const next = following(mine) ?? mine[0], stop = daily(mine), saved = progress(), answers = Object.values(saved.guesses);
  const finished = mine.filter(entry => state(entry) === 'done').length, returning = saved.days.length > 0;
  const answeredToday = guessed(stop.scene)?.day === today();
  el('guide').innerHTML = evt(finished ? 'happy' : 'curious', 112);
  el('bubble').textContent = finished === mine.length
    ? t('You have been everywhere. The question of the day keeps the ideas awake.', 'Her durağa uğradın. Günün sorusu fikirleri canlı tutar.')
    : returning ? t(`Good to see you again. Your next stop is ${say(next)}.`, `Yeniden hoş geldin. Sıradaki durağın: ${say(next)}.`)
      : t('Hello, I am evt-042, a purchase in a game. Come with me and see what happens to me on the way.', 'Merhaba, ben evt-042, oyundaki bir satın alma olayıyım. Benimle gel, yolda başıma neler geldiğini gör.');
  el('start').href = next.href;
  el('start').textContent = `${returning ? t('Go on', 'Devam et') : t('Start', 'Başla')}: ${say(next)} →`;
  el('today').href = stop.href;
  el('today').textContent = answeredToday ? t('Question of the day: answered ✓', 'Günün sorusu: yanıtlandı ✓') : `${t('Question of the day', 'Günün sorusu')}: ${say(stop)}`;
  const first = answers.filter(entry => entry.first).length;
  el('counts').replaceChildren(...[
    [t('Stops done', 'Tamamlanan durak'), `${finished} / ${mine.length}`],
    [t('Days in a row', 'Gün üst üste'), String(streak(saved))],
    [t('Right at first guess', 'İlk tahminde doğru'), answers.length ? `${first} / ${answers.length}` : '–'],
  ].map(([name, value]) => {
    const part = make('div');
    part.append(make('dt', '', name), make('dd', '', value));
    return part;
  }));
}

function drawIdeas() {
  const mine = stops.filter(stop => learned(stop));
  el('ideas-empty').hidden = mine.length > 0;
  el('ideas-list').replaceChildren(...mine.map(stop => {
    const item = make('li'), way = make('a', '', say(stop));
    way.href = stop.href;
    item.dataset.station = stop.station;
    item.append(make('p', '', say(stop.idea)), way);
    return item;
  }));
}

/* ---------- Purchase Replay ---------- */

const container = document.querySelector('#deliveries');
for (const [index] of deliveries.entries()) {
  const label = make('label', 'delivery'), input = make('input'), name = make('span'), price = make('span', 'price');
  input.type = 'checkbox';
  input.name = 'delivery';
  input.value = String(index);
  label.append(input, name, price);
  container.append(label);
}

function money(cents) {
  return new Intl.NumberFormat(language() === 'tr' ? 'tr-TR' : 'en-US', {
    currency: 'USD', style: 'currency', currencyDisplay: language() === 'tr' ? 'code' : 'symbol',
  }).format(cents / 100);
}

const sum = values => Array.from(values).reduce((total, cents) => total + cents, 0);

function render() {
  document.documentElement.lang = language();
  const strings = language() === 'tr' ? turkish : english;
  const labels = messages[language()];
  document.querySelectorAll('[data-text]').forEach(node => {
    node.textContent = strings[node.dataset.text];
  });
  Array.from(container.children).forEach((row, index) => {
    const delivery = deliveries[index], number = `${index + 1}. ${labels.delivery}`;
    // The repeat is the question. Its name appears only with the answer.
    row.children[1].textContent = `${delivery.transaction_id} · ${number}${selectedRows && duplicateRows.includes(index) ? `, ${labels.replay}` : ''}`;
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
    el('selected').textContent = money(sum(selectedRows.map(row => row.cents)));
    el('raw').textContent = money(sum(deliveries.map(row => row.cents)));
    el('verified').textContent = money(sum(unique.values()));
    el('sales').textContent = unique.size;
  }
  drawWay();
  drawGuide();
  drawIdeas();
}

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
daily(mine); // The picture on this page may be the question of today.
let picture;
/* The own try below the picture shows the answer as well, so it opens and closes with it. */
function cover() {
  el('own').hidden = true;
  form.reset();
  selectedRows = undefined;
}
function ask() {
  picture = null;
  picture = show(el('picture'), scenes.receipts, {
    level: 3,
    onOpen: () => {
      el('own').hidden = false;
      visit('mission-purchase');
    },
    onState: () => {
      if (!picture || picture.open) return;
      cover();
      render();
    },
  });
  if (!picture.open) cover();
}
ask();
onChange(render);
render();
let drawnOn = today();
document.addEventListener('visibilitychange', () => {
  if (document.hidden || drawnOn === today()) return;
  drawnOn = today();
  render();
  if (picture.open && askedAgain('receipts')) ask();
});
// The map comes from a script, so the browser could not find the place of the address yet.
if (location.hash.length > 1) document.getElementById(location.hash.slice(1))?.scrollIntoView();
