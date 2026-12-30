import {mission, put} from './mission.js';
import {money} from './scene-kit.js';
import {say} from './studio-state.js';
import {stops} from './stops.js';

const copy = {
  en: {
    headline: 'Three deliveries. How many sales?',
    intro: 'Two fictional customers each paid $4.99. The first confirmation arrived again. What does the report have to count?',
    deliveries: 'Now choose yourself', select: 'Include in the report',
    first: 'First delivery', replay: 'Replay', run: 'Check with SQL',
    source: 'Synthetic data · Local DuckDB', report: 'Revenue report',
    initial: 'Choose the deliveries and check your result.', pending: 'DuckDB counts the deliveries…',
    correct: 'Correct. You selected one delivery for each transaction.',
    retry: 'Try again. Select one delivery for A and one for B.',
    error: 'The local calculation could not run. Check that the Studio server is running.',
    selected: 'Your selection', raw: 'Raw revenue', verified: 'Verified revenue', sales: 'Unique sales',
    lineage: 'Follow the data', more: 'More to run in this Studio',
    input: 'The synthetic JSONL fixture contains two purchases and one repeated delivery.',
    bronze: 'Every valid delivery is written to Parquet. Bronze retains the repeated record for inspection.',
    sql: 'DuckDB checks for conflicting amounts, then ranks deliveries within each transaction and counts the first.',
    kpi: 'Compare your decision with the verified result. The report reads the Parquet file during each check.',
  },
  de: {
    headline: 'Drei Zustellungen. Wie viele Verkäufe?',
    intro: 'Zwei erfundene Kunden haben je 4,99\u00a0$ bezahlt. Die erste Bestätigung kam noch einmal an. Was muss der Bericht zählen?',
    deliveries: 'Jetzt wähle selbst', select: 'In den Bericht aufnehmen',
    first: 'Erste Zustellung', replay: 'Wiederholung', run: 'Mit SQL prüfen',
    source: 'Synthetische Daten · Lokales DuckDB', report: 'Umsatzbericht',
    initial: 'Wähle die Zustellungen und prüfe dein Ergebnis.', pending: 'DuckDB zählt die Zustellungen …',
    correct: 'Richtig. Du hast für jede Transaktion eine Zustellung gewählt.',
    retry: 'Noch einmal. Wähle eine Zustellung für A und eine für B.',
    error: 'Die lokale Berechnung konnte nicht laufen. Sieh nach, ob der Studio-Server läuft.',
    selected: 'Deine Auswahl', raw: 'Umsatz aller Zustellungen', verified: 'Geprüfter Umsatz', sales: 'Eindeutige Verkäufe',
    lineage: 'Folge den Daten', more: 'Was du in diesem Studio noch ausführen kannst',
    input: 'Die synthetische JSONL-Datei enthält zwei Käufe und eine wiederholte Zustellung.',
    bronze: 'Jede gültige Zustellung wird nach Parquet geschrieben. Bronze behält auch die Wiederholung, damit du sie dir ansehen kannst.',
    sql: 'DuckDB sucht zuerst nach widersprüchlichen Beträgen, nummeriert dann die Zustellungen jeder Transaktion und zählt die erste.',
    kpi: 'Vergleiche deine Entscheidung mit dem geprüften Ergebnis. Der Bericht liest bei jeder Prüfung die Parquet-Datei.',
  },
  tr: {
    headline: 'Üç teslimat. Kaç satış?',
    intro: 'İki kurgusal oyuncu 4,99\u00a0$ ödedi. İlk ödeme bildirimi yeniden geldi. Rapor neyi saymalı?',
    deliveries: 'Şimdi kendin seç', select: 'Rapora dahil et',
    first: 'İlk teslimat', replay: 'Yeniden teslim', run: 'SQL ile kontrol et',
    source: 'Sentetik veri · Yerel DuckDB', report: 'Gelir raporu',
    initial: 'Teslimatları seç ve sonucunu kontrol et.', pending: 'DuckDB teslimatları sayıyor…',
    correct: 'Doğru. Her işlem için bir teslimat seçtin.',
    retry: 'Yeniden dene. A için bir, B için bir teslimat seç.',
    error: 'Yerel hesaplama çalıştırılamadı. Studio sunucusunun çalıştığını kontrol et.',
    selected: 'Seçimin', raw: 'Ham gelir', verified: 'Doğrulanmış gelir', sales: 'Benzersiz satış',
    lineage: 'Veriyi izle', more: 'Bu Studio’da çalıştırabileceğin diğer sayfalar',
    input: 'Sentetik JSONL dosyasında iki satın alma ve bir yeniden teslim kaydı var.',
    bronze: 'Her geçerli teslimat Parquet dosyasına yazılır. Bronze, tekrar kaydını inceleme için saklar.',
    sql: 'DuckDB önce tutar çakışmalarını denetler, sonra her işlemin teslimatlarını sıralayıp ilkini sayar.',
    kpi: 'Kararını doğrulanmış sonuçla karşılaştır. Rapor her kontrolde Parquet dosyasını okur.',
  },
};

const byId = id => document.getElementById(id);
const deliveries = [...document.querySelectorAll('#mission input')];
const chosen = () => deliveries.filter(input => input.checked).map(input => Number(input.value));
const steps = [...document.querySelectorAll('[data-step]')];
let activeStage = 'input', last = [];

function drawStage(words, report) {
  last = [words, report];
  steps.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.step === activeStage)));
  put(byId('stage-detail'), words[activeStage]);
  byId('stage-code').hidden = !(activeStage === 'sql' && report);
  byId('stage-code').firstElementChild.textContent = report ? report.quality_sql + ';\n\n' + report.sql + ';' : '';
}

/** Here the boxes of the form decide what counts. A rule in the picture would show another report without a run. */
const byTheBoxes = receipts => ({...receipts, controls: receipts.controls.filter(({key}) => key !== 'rule')});

mission({
  id: 'purchase', copy, scene: import('./scenes-home.js').then(({scenes}) => byTheBoxes(scenes.receipts)), api: '/api/report',
  ask: () => ({selected: chosen().join(',')}),
  toPicture: () => ({rule: 'own', own: chosen()}), begin: {step: 0},
  judge: (report, words) => [report.correct, report.correct ? words.correct : words.retry],
  draw(words, report) {
    document.querySelectorAll('.amount').forEach(node => { node.textContent = money(499); });
    for (const link of document.querySelectorAll('[data-stop]')) put(link, say(stops.find(stop => stop.id === link.dataset.stop)));
    drawStage(words, report);
    if (!report) return;
    byId('selected-value').textContent = money(report.selected_cents);
    byId('raw-value').textContent = money(report.raw_cents);
    byId('verified-value').textContent = money(report.revenue_cents);
    byId('sales-value').textContent = report.sales;
  },
});

steps.forEach(button => button.addEventListener('click', () => {
  activeStage = button.dataset.step;
  drawStage(...last);
}));
