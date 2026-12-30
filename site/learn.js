import {lessons} from './curriculum.js';
import {renderLab} from './labs.js';
import {show} from './scene-kit.js';
import {scenes} from './scenes-learn.js';
import {t as text} from './languages.js';
import {language, say, sayAll, share} from './studio-state.js';
import {arrive} from './studio-shell.js';
import {station, stops} from './stops.js';

const el = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const repo = 'https://github.com/arslanmit/data-engineering-studio/blob/main/';
const byId = new Map(lessons.map(item => [item.id, item]));
const recordKey = 'studio-academy-v1';
let saved = {};
let persistent = true;
try {
  saved = JSON.parse(localStorage.getItem(recordKey) || '{}') || {};
  if (typeof saved !== 'object' || Array.isArray(saved)) saved = {};
} catch {
  persistent = false;
}
const t = (...words) => say(text(...words));
const content = () => sayAll(lesson);
let lesson = byId.get(params.get('lesson')) ?? lessons[0];
let mode = 'learn';
let level = 0;
let selected;
let submitted = false;
let hinted = false;
let deadline = 0;
let pausedAt = null;
let duration = 3;
let presenterStop = 0;
const visitedStops = new Set();
let presentationResult = null;
let presenterOutlineOpen = false;
let labState = {};
let refused = false; // The last imported file held no results.
let picture = null;
let pictured = null;
// The lessons in the order of the map.
const way = stops.filter(stop => stop.kind === 'lesson').map(stop => ({stop, lesson: byId.get(stop.lesson)}));
const stopOf = id => way.find(entry => entry.lesson.id === id).stop;
/** English titles stand in curriculum.js and topics.js. In another language a lesson has its name from the map. */
const nameOf = item => language() === 'en' ? item.title : say(stopOf(item.id));
const routes = {
  3: ['scala', 'terraform', 'ci', 'capstone'],
  10: ['scala', 'terraform', 'stream', 'airflow', 'quality', 'ci', 'capstone'],
  30: lessons.map(item => item.id),
};

function save() {
  try {
    localStorage.setItem(recordKey, JSON.stringify(saved));
  } catch {
    persistent = false;
  }
  document.dispatchEvent(new CustomEvent('studio-progress'));
}

function node(parent, tag, label) {
  const child = document.createElement(tag);
  child.textContent = label;
  parent.append(child);
  return child;
}

function button(parent, label, handler, active) {
  const control = node(parent, 'button', label);
  control.type = 'button';
  control.onclick = handler;
  if (active !== undefined) control.setAttribute('aria-pressed', String(active));
  return control;
}

function resetAttempt() {
  selected = undefined;
  submitted = false;
  hinted = false;
  if (mode === 'challenge') deadline = Date.now() + 90000;
}

function openLesson(id) {
  lesson = byId.get(id);
  if (mode === 'presenter' && deadline && routes[duration].includes(id)) {
    presenterStop = routes[duration].indexOf(id);
    visitedStops.add(id);
  }
  level = 0;
  labState = {};
  refused = false;
  pictured = null;
  resetAttempt();
  history.replaceState(null, '', '?lesson=' + id);
  render();
  el('goal').focus();
}

function changeMode(next) {
  if (mode === next) return;
  mode = next;
  deadline = 0;
  pausedAt = null;
  resetAttempt();
  el('architecture').hidden = true;
  render();
}

function dashboard() {
  const done = lessons.filter(item => saved[item.id]?.passed).length;
  const progress = el('progress');
  progress.max = lessons.length;
  progress.value = done;
  const label = t('Challenges', 'Challenges', 'Sınavlar') + ' · ' + done + '/' + lessons.length;
  el('course-title').textContent = label;
  progress.setAttribute('aria-label', label);
  const list = el('lessons');
  list.replaceChildren();
  const review = [];
  let first = 0;
  let attempts = 0;
  let hints = 0;
  for (const {stop, lesson: item} of way) {
    const stat = saved[item.id];
    const link = button(list, nameOf(item), () => openLesson(item.id));
    link.dataset.id = item.id;
    link.dataset.station = stop.station;
    link.title = say(station(stop.station));
    link.setAttribute('aria-current', String(lesson.id === item.id));
    if (stat?.passed) node(link, 'span', '✓');
    if (stat?.retry) review.push(item);
    if (stat?.first !== undefined) {
      attempts++;
      if (stat.first) first++;
    }
    hints += stat?.hints || 0;
  }
  const current = list.querySelector('[aria-current=true]');
  if (list.scrollWidth > list.clientWidth) {
    list.scrollLeft = current.offsetLeft - list.offsetLeft;
  }
  const stats = el('stats'), opened = [...stats.querySelectorAll('details[open]')].map(list => list.className);
  stats.replaceChildren();
  node(stats, 'p', t('First try', 'Erster Versuch', 'İlk deneme') + ' · ' + (attempts ? share(first / attempts * 100) : '—'));
  node(stats, 'p', t('Hints used', 'Hinweise genutzt', 'İpucu sayısı') + ' · ' + hints);
  if (review.length) {
    const queue = node(stats, 'details', '');
    queue.className = 'review';
    queue.open = opened.includes('review');
    node(queue, 'summary', t('Review', 'Wiederholen', 'Tekrar') + ' · ' + review.length);
    for (const item of review) button(queue, nameOf(item), () => openLesson(item.id));
  }
  if (!persistent) node(stats, 'p', t('Progress is in memory only.', 'Dein Fortschritt bleibt nur im Arbeitsspeicher.', 'İlerleme yalnızca bellekte tutuluyor.'));
  const details = node(stats, 'details', '');
  details.className = 'checks';
  details.open = opened.includes('checks');
  node(details, 'summary', t('Local code tests', 'Lokale Code-Tests', 'Yerel kod testleri'));
  node(details, 'p', t('Run in the repository and import your result.', 'Führe sie im Repository aus und importiere dein Ergebnis.', 'Depoda çalıştır ve sonucu içe aktar.'));
  node(details, 'code', 'python3 scripts/academy_check.py');
  const picker = node(details, 'input', '');
  picker.type = 'file';
  picker.accept = '.json';
  picker.setAttribute('aria-label', t('Import local results', 'Lokale Ergebnisse importieren', 'Yerel sonuçları içe aktar'));
  const message = node(details, 'p', '');
  function describeChecks() {
    const keys = ['scala', 'terraform', 'sql'];
    message.textContent = refused ? t('Invalid result file.', 'Ungültige Ergebnisdatei.', 'Geçersiz sonuç dosyası.') : saved.checks
      ? t('Self-reported', 'Eigene Angabe', 'Kişisel kayıt') + ' · ' + keys.map(key => key + (saved.checks[key] ? ' ✓' : ' ×')).join(', ')
      : 'demo-output/academy-checks.json';
  }
  describeChecks();
  picker.onchange = async () => {
    const file = picker.files[0];
    if (!file) return;
    try {
      if (file.size > 4096) throw new Error();
      const data = JSON.parse(await file.text());
      const {scala, terraform, sql} = data.checks;
      if (data.version !== 1 || [scala, terraform, sql].some(val => typeof val !== 'boolean')) throw new Error();
      saved.checks = {scala, terraform, sql};
      refused = false;
      save();
    } catch {
      refused = true;
    }
    describeChecks();
  };
}

function architecture() {
  const panel = el('architecture');
  panel.replaceChildren();
  el('map').textContent = t('Data flow', 'Datenfluss', 'Veri akışı');
  el('map').setAttribute('aria-expanded', String(!panel.hidden));
  const paths = [
    [[t('Game', 'Spiel', 'Oyun'), 'design'], ['Kafka', 'stream'], ['Scala', 'scala'], ['Spark', 'stream'], ['Redis', 'stream']],
    [['Spark', 'stream'], ['Bronze', 'quality'], ['Airflow', 'airflow'], ['DuckDB / Snowflake', 'warehouse'], ['dbt', 'sql'], ['KPI', 'growth'], [t('AI', 'KI', 'Yapay zekâ'), 'ai']],
    [['Terraform', 'terraform'], ['Traffic Storm', 'terraform']],
    [['Git / Docker', 'docker'], ['CI/CD', 'ci'], [nameOf(byId.get('capstone')), 'capstone']],
  ];
  node(panel, 'h3', t('Explore the target architecture', 'Erkunde die Zielarchitektur', 'Hedef mimariyi keşfet'));
  node(panel, 'p', t('Select a stage to open its lesson. Kafka, Spark, Redis, Snowflake, dbt and AI are design exercises here.',
    'Wähle eine Stufe, um ihre Lektion zu öffnen. Kafka, Spark, Redis, Snowflake, dbt und KI sind hier Entwurfsübungen.',
    'Dersi açmak için bir aşama seç. Burada Kafka, Spark, Redis, Snowflake, dbt ve AI mimari alıştırmalardır.'));
  for (const path of paths) {
    const row = node(panel, 'div', '');
    row.className = 'path';
    path.forEach(([label, id], index) => {
      if (index) node(row, 'span', '→');
      button(row, label, () => {
        panel.hidden = true;
        openLesson(id);
      });
    });
  }
}

function exercise() {
  const question = mode === 'learn' ? content().practice : content().challenge;
  const box = el('exercise');
  const feedback = el('feedback');
  const actions = el('actions');
  box.replaceChildren();
  feedback.replaceChildren();
  feedback.className = '';
  actions.replaceChildren();
  if (mode === 'presenter') {
    const route = routes[duration];
    const index = route.indexOf(lesson.id);
    const next = route[index + 1];
    if (!deadline) {
      if (presentationResult) {
        const {elapsed, visited, total, skipped} = presentationResult;
        const clock = Math.floor(elapsed / 60) + ':' + String(elapsed % 60).padStart(2, '0');
        const result = node(box, 'p', t('Presentation complete', 'Vortrag beendet', 'Sunum tamamlandı') + ' · ' + clock + ' · '
          + t('Visited stops', 'Besuchte Halte', 'Açılan konular') + ` ${visited} / ${total}`);
        result.tabIndex = -1;
        if (skipped.length) {
          const review = node(box, 'details', '');
          node(review, 'summary', t('Topics to revisit', 'Themen zum Nachholen', 'Tekrar bakılacak konular'));
          const list = node(review, 'ul', '');
          for (const id of skipped) {
            const item = node(list, 'li', '');
            node(item, 'a', nameOf(byId.get(id))).href = '?lesson=' + id;
          }
        }
      }
      node(box, 'h3', t('Presentation routes', 'Routen für den Vortrag', 'Sunum rotaları'));
      for (const [minutes, stops] of Object.entries(routes)) {
        const details = node(box, 'details', '');
        node(details, 'summary', minutes + t(' min', ' min', ' dk') + ` · ${stops.length} ` + t('stops', 'Halte', 'durak'));
        const outline = node(details, 'ol', '');
        for (const id of stops) node(outline, 'li', nameOf(byId.get(id)));
      }
      return;
    }
    node(box, 'p', index === -1 ? t('Outside this route', 'Außerhalb dieser Route', 'Bu rotanın dışında')
      : t('Stop', 'Halt', 'Durak') + ` ${index + 1} / ${route.length}`);
    const details = node(box, 'details', '');
    details.open = presenterOutlineOpen;
    details.ontoggle = () => { presenterOutlineOpen = details.open; };
    node(details, 'summary', t('Jump to a route topic', 'Zu einem Thema springen', 'Bir rota konusuna git'));
    const outline = node(details, 'ol', '');
    for (const id of route) {
      const stop = node(outline, 'li', '');
      const jump = button(stop, nameOf(byId.get(id)), () => openLesson(id));
      if (id === lesson.id) jump.setAttribute('aria-current', 'step');
    }
    if (index === -1) {
      button(actions, t('Return to route', 'Zurück zur Route', 'Rotaya dön'), () => openLesson(route[presenterStop]));
      return;
    }
    button(actions, next ? t('Next stop', 'Nächster Halt', 'Sonraki konu') : t('Finish', 'Beenden', 'Bitir'),
      () => {
        if (next) {
          openLesson(next);
          return;
        }
        const elapsed = Math.max(0, Math.floor(((pausedAt ?? Date.now()) - deadline) / 1000) + duration * 60);
        presentationResult = {
          elapsed, visited: visitedStops.size, total: route.length,
          skipped: route.filter(id => !visitedStops.has(id)),
        };
        deadline = 0;
        pausedAt = null;
        render();
        el('exercise').querySelector('p').focus();
      });
    if (index > 0) {
      button(actions, t('Previous stop', 'Voriger Halt', 'Önceki konu'), () => openLesson(route[index - 1]));
    }
    return;
  }
  node(box, 'h3', question[0]);
  question.slice(1, 4).forEach((text, i) => {
    const option = button(box, text, () => {
      selected = i;
      Array.from(box.querySelectorAll('button')).forEach((item, index) => {
        item.setAttribute('aria-pressed', String(index === i));
      });
      actions.firstChild.disabled = false;
    }, selected === i);
    option.disabled = submitted;
  });
  if (!submitted) {
    button(actions, t('Check answer', 'Antwort prüfen', 'Yanıtı kontrol et'), () => submit()).disabled = selected === undefined;
    if (mode === 'learn') {
      button(actions, t('Hint', 'Hinweis', 'İpucu'), () => {
        hinted = true;
        const stat = saved[lesson.id] ??= {};
        stat.hints = (stat.hints || 0) + 1;
        save();
        dashboard();
        exercise();
      }).disabled = hinted;
      if (hinted) feedback.textContent = content().hint;
    }
    return;
  }
  const correct = selected === question[4];
  feedback.className = correct ? 'good' : '';
  const verdict = selected === undefined ? t('Time is up.', 'Die Zeit ist um.', 'Süre doldu.')
    : correct ? t('Correct.', 'Richtig.', 'Doğru.') : t('Try again.', 'Versuch es noch mal.', 'Tekrar dene.');
  feedback.textContent = verdict + ' ' + question[5];
  if (!correct) {
    button(actions, t('Retry', 'Noch einmal', 'Tekrar dene'), () => { resetAttempt(); render(); });
  } else if (mode === 'learn') {
    button(actions, t('Start challenge', 'Challenge starten', 'Sınava başla'), () => changeMode('challenge'));
  } else {
    const next = way.map(entry => entry.lesson).find(item => !saved[item.id]?.passed);
    button(actions, next ? t('Next lesson', 'Nächste Lektion', 'Sonraki ders') : t('Review lessons', 'Lektionen ansehen', 'Dersleri incele'), () => {
      mode = 'learn';
      openLesson(next?.id ?? lesson.id);
    });
  }
}

function submit() {
  if (submitted) return;
  if (mode === 'challenge' && Date.now() >= deadline) selected = undefined;
  submitted = true;
  const stat = saved[lesson.id] ??= {};
  const correct = selected === content()[mode === 'learn' ? 'practice' : 'challenge'][4];
  if (!correct) stat.retry = true;
  if (mode === 'challenge') {
    stat.first ??= correct;
    stat.passed ||= correct;
    stat.retry = !correct;
  }
  save();
  dashboard();
  exercise();
  tick();
}

function tick() {
  const display = el('time');
  if (!display) return;
  const remaining = deadline - (pausedAt ?? Date.now());
  const overtime = mode === 'presenter' && remaining <= 0;
  const left = overtime ? Math.floor(-remaining / 1000) : Math.max(0, Math.ceil(remaining / 1000));
  if (mode === 'challenge' && submitted) {
    display.textContent = selected === content().challenge[4] ? '1 / 1' : '0 / 1';
  } else {
    const time = Math.floor(left / 60) + ':' + String(left % 60).padStart(2, '0');
    display.textContent = overtime ? t('Overtime', 'Überzogen', 'Ek süre') + ' +' + time : time;
    if (!left && mode === 'challenge') submit();
  }
}

function render() {
  const challenge = mode === 'challenge';
  document.documentElement.lang = language();
  document.querySelector('h1').textContent = t('Academy', 'Akademie', 'Akademi');
  document.title = nameOf(lesson) + ' · ' + t('Academy', 'Akademie', 'Akademi');
  el('evidence').textContent = t('CI and release history', 'CI- und Release-Verlauf', 'Test ve yayın geçmişi');
  el('proof').textContent = t('Lab evidence', 'Nachweise der Labore', 'Test kanıtları');
  el('modes').replaceChildren();
  for (const [id, title] of [['learn', t('Learn', 'Lernen', 'Öğren')], ['challenge', t('Challenge', 'Challenge', 'Sınav')], ['presenter', t('Present', 'Vortrag', 'Sunum')]]) {
    button(el('modes'), title, () => changeMode(id), mode === id);
  }
  el('goal').textContent = content().goal;
  el('goal').setAttribute('aria-label', nameOf(lesson) + '. ' + content().goal);
  el('map').hidden = challenge;
  el('levels').hidden = challenge;
  el('reading').hidden = challenge;
  el('picture').hidden = challenge;
  if (!challenge) drawPicture();
  const guessed = !challenge && picture.open;
  el('lab').hidden = !guessed;
  el('lab-title').hidden = !guessed;
  el('lab-title').textContent = t('Try it with the numbers', 'Probier es mit den Zahlen aus', 'Sayılarla dene');
  el('references').hidden = challenge;
  el('levels').replaceChildren();
  el('clock').replaceChildren();
  if (mode === 'presenter') {
    for (const minutes of [3, 10, 30]) {
      button(el('clock'), minutes + t(' min', ' min', ' dk'), () => {
        duration = minutes;
        presentationResult = null;
        visitedStops.clear();
        presenterOutlineOpen = false;
        pausedAt = null;
        deadline = Date.now() + minutes * 60000;
        openLesson(routes[minutes][0]);
      }, duration === minutes && deadline > 0);
    }
    if (deadline) {
      const clock = el('clock');
      const toggle = button(clock, '', () => {
        const now = Date.now();
        if (pausedAt === null) {
          pausedAt = now;
        } else {
          deadline += now - pausedAt;
          pausedAt = null;
        }
        labelTimer();
        tick();
      });
      function labelTimer() {
        toggle.textContent = pausedAt === null ? t('Pause timer', 'Timer anhalten', 'Sayacı duraklat')
          : t('Resume timer', 'Timer fortsetzen', 'Sayacı sürdür');
      }
      labelTimer();
    }
    if (!deadline) node(el('clock'), 'span', t('Select a duration to start.', 'Wähle eine Dauer, um zu starten.', 'Başlatmak için süre seç.'));
  }
  if (mode !== 'learn' && deadline) node(el('clock'), 'span', '').id = 'time';
  el('reading').textContent = '';
  el('lab').replaceChildren();
  el('references').replaceChildren();
  if (!challenge) {
    const names = [t('Understand', 'Verstehen', 'Kavra'), t('Implement', 'Umsetzen', 'Uygula'), t('Engineer', 'Abwägen', 'Tasarla')];
    names.forEach((name, i) => button(el('levels'), name, () => { level = i; render(); }, level === i));
    el('reading').textContent = content()[['concept', 'implement', 'engineer'][level]];
    renderLab(el('lab'), lesson, level, labState);
    const mission = lesson.mission;
    const deeper = stops.find(stop => stop.page === stopOf(lesson.id).deeper);
    if (deeper) node(el('references'), 'a', t('Go deeper', 'Mehr dazu', 'Daha derine') + ' · ' + say(deeper)).href = deeper.href;
    node(el('references'), 'a', t('Open related mission', 'Passende Mission öffnen', 'İlgili görevi aç')).href =
      mission === 'purchase' ? './#play' : './missions.html?mission=' + mission;
    if (['sql', 'scala', 'terraform'].includes(lesson.id)) {
      node(el('references'), 'a', t('Code playground', 'Code-Übungen', 'Kod alıştırmaları')).href = repo + 'docs/evidence/ACADEMY.md#code-playground';
    }
    node(el('references'), 'a', t('Source & setup', 'Quellcode und Einrichtung', 'Kaynak ve kurulum')).href = repo + (lesson.source ?? 'README.md');
  }
  architecture();
  dashboard();
  exercise();
  tick();
  arrive(stopOf(lesson.id));
}

/* The picture asks first. The lab below holds the same choices as numbers and opens with the first guess. */
function drawPicture() {
  if (pictured === lesson.id) return;
  pictured = lesson.id;
  const scene = scenes[stopOf(lesson.id).scene], panel = el('lab');
  const inLab = () => JSON.stringify(scene.fromLab?.(labState, panel) ?? {});
  let told = '', heard = inLab();
  picture = null;
  picture = show(el('picture'), scene, {
    level: 3,
    onOpen: () => { if (picture) render(); },
    onState(state) {
      // "Ask me again" covers the lab as well.
      if (picture && !picture.open) el('lab').hidden = el('lab-title').hidden = true;
      const choices = JSON.stringify(scene.toLab?.(state) ?? null);
      if (choices === told) return;
      told = choices;
      Object.assign(labState, scene.toLab?.(state));
      heard = inLab();
      if (picture && mode !== 'challenge') renderLab(panel, lesson, level, labState);
    },
  });
  const follow = event => {
    const now = inLab();
    if (now === heard) return; // Another part of the lab has changed.
    heard = now;
    const chosen = JSON.parse(now);
    // The lab shows this choice already. To draw it anew would take the focus away.
    told = JSON.stringify(scene.toLab?.({...picture.state, ...chosen}) ?? null);
    picture.set(chosen, {replay: event.type === 'change'});
  };
  panel.onchange = follow;
  panel.oninput = follow;
}

// Another language changes the words and nothing else, so a list that somebody has opened stays open.
document.addEventListener('studio-language', () => {
  const lists = () => [...document.querySelectorAll('main details')], open = lists().map(list => list.open);
  render();
  lists().forEach((list, index) => { list.open = open[index]; });
});
el('map').onclick = () => { el('architecture').hidden = !el('architecture').hidden; architecture(); };
render();
setInterval(tick, 500);
