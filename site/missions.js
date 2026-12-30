import fixtures from './mission-fixtures.js';
import {show} from './scene-kit.js';
import {scenes} from './scenes-learn.js';
import {sign} from './stop-art.js';
import {arrive} from './studio-shell.js';
import {language, say, state} from './studio-state.js';
import {stops} from './stops.js';

const brokenHour = report => report.hours.find(hour => !['verified', 'verified_empty', 'recovered'].includes(hour.status));
const failedGates = report => Object.entries(report.gates).filter(([, passed]) => !passed).map(([name]) => name);
const REASONS = {
  en: {
    recoverable: 'The hour 11:00 is empty, and its original rows are in the archive.',
    source_missing: 'The hour 11:00 is empty, and the archive has no rows for it.',
    source_mismatch: 'The hour 11:00 is empty, and the archive holds changed rows.',
  },
  de: {
    recoverable: 'Die Stunde 11:00 ist leer, ihre Originalzeilen liegen im Archiv.',
    source_missing: 'Die Stunde 11:00 ist leer, und das Archiv hat keine Zeilen für sie.',
    source_mismatch: 'Die Stunde 11:00 ist leer, und im Archiv liegen veränderte Zeilen.',
  },
  tr: {
    recoverable: '11:00 saati boş, özgün satırları arşivde duruyor.',
    source_missing: '11:00 saati boş, arşivde bu saate ait satır yok.',
    source_mismatch: '11:00 saati boş, arşivdeki satırlar değişmiş.',
  },
};

const missions = {
  traffic: {
    title: 'Traffic Storm',
    question: 'Which worker count and partition routing keep lag under control within budget?',
    summary: r => `Peak lag: ${r.peak_lag}. Final lag: ${r.final_lag}, by partition ${r.timeline.at(-1).partition_lag.join(', ')}. Cost units: ${r.cost_units}. ${r.passed ? 'Target met.' : 'Target missed.'}`,
  },
  packets: {
    title: 'Corrupted Packets',
    question: 'Which events pass validation, and why are others quarantined?',
    summary: rows => `${rows.length} packets. Expand the output to inspect each validation decision.`,
  },
  recovery: {
    title: 'Frozen Pipeline',
    question: 'Which checkpoint restores the interrupted ledger completely?',
    summary: r => `Restart after event ${r.resume_offset}. Replayed events: ${r.replayed_ids.length}. ${r.verified ? 'Ledger verified.' : `Report blocked, ${r.missing_ids.join(', ')} is missing.`}`,
  },
  revenue: {
    title: 'Missing Revenue',
    question: 'When is the original archive sufficient to restore the missing hour?',
    summary: r => r.verified ? `Verified sales: ${r.sales}. Revenue: ${r.revenue_cents} USD cents.` : `Report blocked. ${REASONS.en[brokenHour(r).status]}`,
  },
  incident: {
    title: 'Ultimate Incident',
    question: 'Which choices for broken packets and for the restart let you release the KPI?',
    summary: r => r.release ? `KPI released. Sales: ${r.sales}. Revenue: ${r.revenue_cents} USD cents.` : `KPI blocked by ${failedGates(r).join(' and ')}.`,
  },
};

/* The questions and answers above in the other languages, and in text the words of the page. The English ones stand in missions.html. */
const TWINS = {de: {
  text: {
    title: 'Missionslabor', intro: 'Sechs Störungen in einem Spielestudio. Tippe zuerst, dann sieh, was die Python-Pipeline wirklich getan hat.',
    choose: 'Alle Fälle vergleichen', mission: 'Mission', case: 'Fall', source: 'Python-Quellcode lesen',
    covered: 'Tippe zuerst. Die Fälle und das Ergebnis öffnen sich zusammen mit dem Bild.', result: 'Ergebnis', inspect: 'Ausgabe der Pipeline ansehen (JSON)', noscript: 'Aktiviere JavaScript, um die Fälle zu vergleichen.',
  },
  traffic: {
    question: 'Wie viele Worker und welche Verteilung auf die Partitionen halten den Rückstand klein und bleiben im Budget?',
    summary: r => `Höchster Rückstand: ${r.peak_lag}. Rückstand am Ende: ${r.final_lag}, je Partition ${r.timeline.at(-1).partition_lag.join(', ')}. Kosteneinheiten: ${r.cost_units}. ${r.passed ? 'Ziel erreicht.' : 'Ziel verfehlt.'}`,
  },
  packets: {
    question: 'Welche Events bestehen die Prüfung, und warum landen die anderen in der Quarantäne?',
    summary: rows => `${rows.length} Pakete. Öffne die Ausgabe, um jede Entscheidung anzusehen.`,
  },
  recovery: {
    question: 'Welcher Checkpoint stellt das unterbrochene Journal vollständig wieder her?',
    summary: r => `Neustart nach Event ${r.resume_offset}. Wiederholte Events: ${r.replayed_ids.length}. ${r.verified ? 'Journal geprüft.' : `Bericht gesperrt, ${r.missing_ids.join(', ')} fehlt.`}`,
  },
  revenue: {
    question: 'Wann reicht das Originalarchiv, um die fehlende Stunde wiederherzustellen?',
    summary: r => r.verified ? `Geprüfte Verkäufe: ${r.sales}. Umsatz: ${r.revenue_cents} US-Cent.` : `Bericht gesperrt. ${REASONS.de[brokenHour(r).status]}`,
  },
  incident: {
    question: 'Welche Wahl für kaputte Pakete und für den Neustart gibt den KPI frei?',
    summary: r => r.release ? `KPI freigegeben. Verkäufe: ${r.sales}. Umsatz: ${r.revenue_cents} US-Cent.` : `KPI gesperrt. Nicht bestanden: ${failedGates(r).join(', ')}.`,
  },
}, tr: {
  text: {
    title: 'Görev Laboratuvarı', intro: 'Bir oyun stüdyosunda altı olay. Önce tahmin et, sonra Python veri hattının gerçekte ne yaptığını gör.',
    choose: 'Bütün durumları karşılaştır', mission: 'Görev', case: 'Senaryo', source: 'Python kaynak kodunu incele',
    covered: 'Önce tahmin et. Senaryolar ve sonuç resimle birlikte açılır.', result: 'Sonuç', inspect: 'Veri hattı çıktısını incele (JSON)', noscript: 'Senaryoları karşılaştırmak için JavaScript’i etkinleştir.',
  },
  traffic: {
    question: 'Hangi işleyici sayısı ve bölüm dağılımı bütçe içinde kuyruk gecikmesini azaltıyor?',
    summary: r => `En yüksek gecikme: ${r.peak_lag}. Kalan gecikme: ${r.final_lag}, bölümlere göre ${r.timeline.at(-1).partition_lag.join(', ')}. Maliyet birimi: ${r.cost_units}. ${r.passed ? 'Hedef karşılandı.' : 'Hedef karşılanmadı.'}`,
  },
  packets: {
    question: 'Hangi olaylar doğrulamayı geçiyor, diğerleri neden karantinaya alınıyor?',
    summary: rows => `${rows.length} paket. Kararları görmek için çıktıyı aç.`,
  },
  recovery: {
    question: 'Hangi kontrol noktası kesilen işlemi eksiksiz kurtarıyor?',
    summary: r => `Yeniden başlama ${r.resume_offset}. olayın ardından. Yeniden işlenen olay: ${r.replayed_ids.length}. ${r.verified ? 'Kayıt defteri doğrulandı.' : `Rapor engellendi, ${r.missing_ids.join(', ')} eksik.`}`,
  },
  revenue: {
    question: 'Özgün arşiv hangi durumda eksik saati geri getirebilir?',
    summary: r => r.verified ? `Doğrulanan satış: ${r.sales}. Gelir: ${r.revenue_cents} ABD senti.` : `Rapor engellendi. ${REASONS.tr[brokenHour(r).status]}`,
  },
  incident: {
    question: 'Bozuk paketler ve yeniden başlama için hangi seçimler KPI yayımına izin veriyor?',
    summary: r => r.release ? `KPI yayımlandı. Satış: ${r.sales}. Gelir: ${r.revenue_cents} ABD senti.` : `KPI yayımı engellendi. Kalan kontroller: ${failedGates(r).join(', ')}.`,
  },
}};
const caseWords = {de: {
  worker: 'Worker', workers: 'Worker',
  balanced: 'gleichmäßig', skewed: 'ungleich', quarantine: 'Quarantäne', discard: 'verwerfen',
  committed: 'gesicherter Checkpoint', beginning: 'Anfang', optimistic: 'optimistischer Checkpoint',
  available: 'Archiv vorhanden', unavailable: 'Archiv fehlt', mismatch: 'Archiv weicht ab',
  audit: 'prüfen', restore: 'wiederherstellen', 'Accepted packets': 'Angenommene Pakete',
  'Quarantined packets': 'Pakete in Quarantäne',
}, tr: {
  worker: 'işleyici', workers: 'işleyici',
  balanced: 'dengeli', skewed: 'dengesiz', quarantine: 'karantina', discard: 'sil',
  committed: 'kalıcı kontrol noktası', beginning: 'başlangıç', optimistic: 'iyimser kontrol noktası',
  available: 'arşiv mevcut', unavailable: 'arşiv yok', mismatch: 'arşiv eşleşmiyor',
  audit: 'denetle', restore: 'geri yükle', 'Accepted packets': 'Kabul edilen paketler',
  'Quarantined packets': 'Karantinaya alınan paketler',
}};

function caseLabel(key) {
  const plain = key.replace(/^1 workers/, '1 worker'), words = caseWords[language()];
  return words ? plain.split(' · ').map(part => words[part] ?? part.replace(/workers?$/, name => words[name])).join(' · ') : plain;
}

const english = Object.fromEntries([...document.querySelectorAll('[data-text]')].map(node => [node.dataset.text, node.textContent]));
const missionCopy = () => (TWINS[language()] ?? missions)[mission.value];

const mission = document.querySelector('#mission');
const choice = document.querySelector('#case');
const summary = document.querySelector('#result-summary');
const output = document.querySelector('#result-json');
const source = document.querySelector('#source');
const tabs = document.querySelector('#tabs');
const way = stops.filter(stop => stop.kind === 'mission');
const stopOf = () => way.find(stop => stop.mission === mission.value);
let picture;

function renderCase() {
  const result = fixtures[mission.value][choice.value];
  summary.textContent = missionCopy().summary(result);
  output.textContent = JSON.stringify(result, null, 2);
}

function drawTabs() {
  tabs.setAttribute('aria-label', say({en: 'Missions', de: 'Missionen', tr: 'Görevler'}));
  tabs.replaceChildren(...way.map(stop => {
    const here = stop.mission === mission.value, tab = document.createElement(stop.mission === 'purchase' ? 'a' : 'button');
    tab.innerHTML = sign('mission');
    tab.append(stop.en);
    if (state(stop) === 'done') tab.append(' ✓');
    tab.dataset.station = stop.station;
    if (stop.mission === 'purchase') {
      tab.href = stop.href;
      return tab;
    }
    tab.type = 'button';
    tab.setAttribute('aria-pressed', String(here));
    tab.onclick = () => {
      mission.value = stop.mission;
      openMission();
      tabs.querySelector('[aria-pressed=true]').focus();
    };
    return tab;
  }));
}

/* The picture and the list of cases always show the same case. */
function drawPicture() {
  const scene = scenes[stopOf().scene];
  const uncover = open => {
    document.querySelector('#covered').hidden = open;
    document.querySelector('#uncovered').hidden = !open;
    choice.disabled = !open; // Another case would show the answer in the picture.
  };
  picture = null;
  picture = show(document.querySelector('#picture'), scene, {
    onOpen: () => uncover(true),
    onState(now) {
      if (picture && !picture.open) uncover(false);
      showCase(now.case);
    },
  });
  uncover(picture.open);
  showCase(picture.state.case);
}

function showCase(name) {
  if (name === undefined || name === choice.value) return;
  choice.value = name;
  renderCase();
}

function openMission() {
  history.replaceState(null, '', '?mission=' + mission.value);
  renderMission();
  drawPicture();
  arrive(stopOf());
  drawTabs();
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
mission.addEventListener('change', openMission);
choice.addEventListener('change', () => {
  renderCase();
  if (picture.state.case !== undefined) picture.set({case: choice.value}, {replay: true});
});
document.addEventListener('studio-progress', drawTabs);

function renderLanguage() {
  document.documentElement.lang = language();
  const strings = TWINS[language()]?.text ?? english;
  document.title = strings.title + ' · Data Engineering Studio';
  document.querySelectorAll('[data-text]').forEach(node => {
    node.textContent = strings[node.dataset.text];
  });
  renderMission();
  drawTabs();
}
document.addEventListener('studio-language', renderLanguage);
renderLanguage();
openMission();
