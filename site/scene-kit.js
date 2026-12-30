// The frame of every picture: a question, a guess, the drawing, one sentence and the controls.
// A scene holds only its texts and its drawing. See docs/DESIGN.md for the rules behind it.
import {askedAgain, cover, guess, guessed, language, onChange, say} from './studio-state.js';
import {evt, node} from './stop-art.js';

const HTML = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'};
const escape = value => String(value).replace(/[&<>"]/g, sign => HTML[sign]);
const round = value => Math.round(value * 10) / 10;
const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------- Drawing ---------- */

/** look: any of "b" bold, "s" small, "w" white, "m" monospace, "stop", "wait", "ok". */
export const text = (x, y, words, look = '', anchor = 'start') =>
  node('text', {x: round(x), y: round(y), class: ['t', ...look.split(' ').filter(Boolean).map(part => 't-' + part)].join(' '), 'text-anchor': anchor}, escape(say(words)));

export const line = (d, look = 'soft') => node('path', {d, class: look.split(' ').map(part => 'l-' + part).join(' ')});

export const box = (x, y, width, height, tone = 'card', rx = 6) =>
  node('rect', {x: round(x), y: round(y), width: round(Math.max(0, width)), height: round(Math.max(0, height)), rx, class: 'b-' + tone});

export function arrow(x1, y1, x2, y2, look = 'soft') {
  const angle = Math.atan2(y2 - y1, x2 - x1), wing = side => `${round(x2 - 8 * Math.cos(angle + side))} ${round(y2 - 8 * Math.sin(angle + side))}`;
  return line(`M${round(x1)} ${round(y1)}L${round(x2)} ${round(y2)}M${wing(.55)}L${round(x2)} ${round(y2)}L${wing(-.55)}`, look);
}

/** Anything with a key glides to its new place in the next drawing. */
export const place = (key, x, y, inside, look = '') =>
  node('g', {'data-key': escape(key), 'data-x': round(x), 'data-y': round(y), transform: `translate(${round(x)} ${round(y)})`, class: look}, inside);

const MARKS = {ok: 'M-5 0l4 4 7-8', stop: 'M-4-4l8 8m0-8l-8 8', wait: 'M0-5V0l3 3'};

/** One event. The letter says which one it is, the tone and the mark say how it is doing. */
export function bead(key, x, y, label = '', tone = 'ok', {r = 13, mark} = {}) {
  const out = Math.max(r * .8, 11); // Beside the letter, also on a small bead.
  const sign = mark ? node('g', {transform: `translate(${round(out)} ${round(-out)})`}, node('circle', {r: 8, class: 'b-card'}) + line(MARKS[mark], mark)) : '';
  const letter = label === '' ? '' : node('text', {y: 4.6, class: 't t-b' + (['ghost', 'sun', 'rest'].includes(tone) ? '' : ' t-w'), 'text-anchor': 'middle'}, escape(label));
  return place(key, x, y, node('circle', {r, class: 'b-' + tone}) + letter + sign);
}

/** A name on a pole. It stands between two things and never on one of them. */
export function flag(key, x, y, words, tone = 'ink', {height = 34, left = false} = {}) {
  const width = say(words).length * 6.9 + 14;
  return place(key, x, y, line(`M0 0V${-height}`, tone) + node('rect', {x: left ? -width : 0, y: -height - 20, width: round(width), height: 21, rx: 5, class: 'b-' + tone}) +
    text((left ? -width : 0) + width / 2, -height - 5, words, 's w', 'middle'));
}

export function lamp(x, y, on, r = 13) {
  return node('g', {transform: `translate(${round(x)} ${round(y)})`}, node('circle', {r, class: on ? 'b-ok' : 'b-stop'}) +
    node('path', {d: on ? MARKS.ok : MARKS.stop, class: 'l-white'}));
}

export {money} from './studio-state.js';

/** Keeps the middle of a word inside the drawing: half is half of its width. */
export const within = (x, half, width) => Math.min(Math.max(x, half), width - half);

/** "1 row", but "2 rows". In German both forms are needed: amount(2, 'Zeile', 'Zeilen'). */
export const amount = (value, word, words = word + 's') => `${value} ${String(value) === '1' ? word : words}`;

/** Splits a sentence into lines that fit, also with a wide system font. SVG does not wrap text by itself. */
export function lines(x, y, words, width, look = 's', anchor = 'start', step = 16) {
  const limit = Math.max(6, Math.floor(width / (look.split(' ').includes('s') ? 7.2 : 8.2))), rows = [''];
  for (const part of say(words).split(' ')) {
    if ((rows.at(-1) + ' ' + part).trim().length > limit && rows.at(-1)) rows.push('');
    rows[rows.length - 1] = (rows.at(-1) + ' ' + part).trim();
  }
  return rows.map((row, index) => text(x, y + index * step, row, look, anchor)).join('');
}

/* ---------- Frame ---------- */

const TEXTS = {
  guess: {en: 'What do you think?', de: 'Was tippst du?', tr: 'Tahminin ne?'},
  skip: {en: 'Show without a guess', de: 'Ohne Tipp zeigen', tr: 'Tahmin etmeden göster'},
  right: {en: 'Good guess.', de: 'Gut getippt.', tr: 'Doğru tahmin.'},
  wrong: {en: 'Not quite.', de: 'Nicht ganz.', tr: 'Tam değil.'},
  again: {en: 'Ask me again', de: 'Frag mich noch mal', tr: 'Yeniden sor'},
  play: {en: 'Play', de: 'Abspielen', tr: 'Oynat'}, pause: {en: 'Pause', de: 'Pause', tr: 'Durdur'}, watch: {en: 'Watch what happens …', de: 'Schau, was passiert …', tr: 'Ne olduğunu izle …'},
  sources: {
    simulation: {en: 'Computed by the project’s own simulation', de: 'Berechnet mit der Simulation des Projekts', tr: 'Projenin kendi simülasyonu hesapladı'},
    recorded: {en: 'Recorded in a real run', de: 'In einem echten Lauf aufgezeichnet', tr: 'Gerçek bir koşuda kaydedildi'},
    example: {en: 'Teaching example with made-up values', de: 'Lehrbeispiel mit erfundenen Werten', tr: 'Uydurma değerlerle öğretici örnek'},
    rule: {en: 'Follows the rule of the code, not a measurement', de: 'Folgt der Regel im Code, keine Messung', tr: 'Ölçüm değil, koddaki kuralın sonucu'},
    yours: {en: 'Read from this browser', de: 'Aus diesem Browser gelesen', tr: 'Bu tarayıcıdan okundu'},
  },
};

function make(tag, look, parent) {
  const element = document.createElement(tag);
  if (look) element.className = look;
  parent?.append(element);
  return element;
}

let frames = 0;
const lives = new WeakMap(); // One picture in each place. A new one ends the old one, also while that still plays.

/**
 * Shows a scene in an element.
 * scene: {id, source, ask, choices, right, start, play?, controls?, covered?, draw(state, view), tell(state, view)}
 * covered: the label of the drawing before the guess, if the label of the scene would give the answer away
 * lab, keep, form, fromLab, toLab: the same choice in the lab below, see lab-scene.js and learn.js
 * options: {data, state, level, onOpen, onState}. The level is that of the heading, one below the heading above the picture.
 * onState(state, byHand): byHand is true after a choice, and not while the picture opens or plays.
 */
export function show(mount, scene, {data, state: given = {}, level = 2, onOpen, onState} = {}) {
  const number = ++frames, life = new AbortController(), {signal} = life;
  lives.get(mount)?.abort();
  lives.set(mount, life);
  let state = {...scene.start, ...given};
  let answer = null, opened = Boolean(guessed(scene.id)) && !askedAgain(scene.id), timer = null, width = 640;
  let fresh = false; // The verdict belongs to the answer, not to every later try of the controls.
  let takenOver = false; // Somebody moves the slider of a picture that was still playing.

  mount.replaceChildren();
  mount.dataset.scene = scene.id;
  const frame = make('section', 'sc', mount);
  const top = make('div', 'sc-top', frame), face = make('span', 'sc-face', top), head = make('div', 'sc-head', top);
  const hint = make('p', 'sc-hint', head), ask = make('h' + level, 'sc-ask', head);
  ask.id = `scene-${number}-ask`;
  frame.setAttribute('aria-labelledby', ask.id);
  const choices = make('div', 'sc-choices', frame);
  choices.setAttribute('role', 'group');
  choices.setAttribute('aria-labelledby', ask.id);
  const picture = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  picture.setAttribute('class', 'sc-pic');
  picture.setAttribute('role', 'img');
  frame.append(picture);
  const told = make('p', 'sc-say', frame);
  told.setAttribute('aria-live', 'polite');
  told.setAttribute('aria-atomic', 'true');
  const tools = make('div', 'sc-tools', frame);
  const source = make('p', 'sc-source', frame);

  const view = () => ({
    open: opened, answer, right: answer === null ? undefined : answer === rightOne(), data,
    width, small: width < 480, playing: timer !== null,
  });
  const rightOne = () => typeof scene.right === 'function' ? scene.right(state, data) : scene.right;
  const value = part => typeof part === 'function' ? part(state, {data}) : part;

  /* Things with a key glide from their old place. New ones pop up. */
  function draw() {
    const before = new Map([...picture.querySelectorAll('[data-key]')].map(part => [part.dataset.key, [Number(part.dataset.x), Number(part.dataset.y)]]));
    const {height, svg, label} = scene.draw(state, view());
    picture.setAttribute('viewBox', `0 0 ${width} ${Math.ceil(height)}`);
    picture.innerHTML = svg;
    picture.setAttribute('aria-label', say(!opened && scene.covered ? scene.covered : label));
    if (!before.size || calm()) return;
    const duration = scene.play && timer !== null ? Math.min(420, scene.play.pace * .9) : 420;
    for (const part of picture.querySelectorAll('[data-key]')) {
      const old = before.get(part.dataset.key), x = Number(part.dataset.x), y = Number(part.dataset.y);
      if (!old) part.animate([{opacity: 0, transform: `translate(${x}px,${y}px) scale(.4)`}, {opacity: 1, transform: `translate(${x}px,${y}px) scale(1)`}], {duration: duration * .7, easing: 'ease-out'});
      else if (old[0] !== x || old[1] !== y) part.animate([{transform: `translate(${old[0]}px,${old[1]}px)`}, {transform: `translate(${x}px,${y}px)`}], {duration, easing: 'cubic-bezier(.3,0,.2,1)'});
    }
  }

  /* A screen reader reads these words aloud. They stay in the page all the time and change only when there is something new. */
  function tell() {
    const verdict = fresh ? say(answer === rightOne() ? TEXTS.right : TEXTS.wrong) + ' ' : '';
    const words = !opened ? '' : timer !== null ? say(TEXTS.watch) : verdict + say(scene.tell(state, view()));
    if (told.textContent !== words) told.textContent = words;
    told.dataset.tone = !fresh || timer !== null ? 'plain' : answer === rightOne() ? 'right' : 'wrong';
    source.textContent = say(TEXTS.sources[value(scene.source)]) + (scene.note ? '. ' + say(value(scene.note)) : '') + '.';
  }

  function labels() {
    const mood = !opened || answer === null || timer !== null ? 'curious' : answer === rightOne() ? 'happy' : 'surprised';
    frame.lang = language();
    if (face.dataset.mood !== mood) face.innerHTML = evt(mood, 58); // The same face again would shake again.
    face.dataset.mood = mood;
    hint.textContent = say(TEXTS.guess);
    ask.textContent = say(value(scene.ask));
    mount.dataset.open = String(opened);
  }

  function buttons() {
    const focused = choices.contains(document.activeElement) ? document.activeElement.dataset.choice : null;
    choices.replaceChildren(...value(scene.choices).map((words, index) => {
      const button = make('button', 'sc-choice');
      button.type = 'button';
      button.dataset.choice = index;
      button.textContent = say(words);
      const chosen = answer === index;
      button.setAttribute('aria-pressed', String(chosen));
      if (chosen && timer === null) button.dataset.verdict = answer === rightOne() ? 'right' : 'wrong';
      if (answer !== null && timer === null && index === rightOne()) button.dataset.verdict = 'right';
      button.onclick = () => choose(index);
      return button;
    }));
    const other = make('button', 'sc-skip', choices);
    other.type = 'button';
    other.dataset.choice = 'other';
    other.textContent = say(opened ? TEXTS.again : TEXTS.skip);
    other.onclick = () => opened ? close() : open();
    if (focused !== null) choices.querySelector(`[data-choice="${focused}"]`)?.focus({preventScroll: true}); // The reader may have gone on already.
  }

  function controls() {
    const held = tools.contains(document.activeElement) ? document.activeElement.dataset.control : null;
    tools.replaceChildren();
    tools.hidden = !opened;
    if (!opened) return;
    for (const control of value(scene.controls) ?? []) {
      const group = make('div', 'sc-set', tools);
      if (control.kind === 'slide') {
        if (scene.play?.key === control.key) {
          const button = make('button', 'sc-play', group);
          button.type = 'button';
          button.dataset.control = 'play';
          button.textContent = say(timer === null ? TEXTS.play : TEXTS.pause);
          button.onclick = () => timer === null ? play() : pause();
        }
        const label = make('label', '', group), slider = make('input', '', group);
        slider.type = 'range';
        slider.id = `scene-${number}-${control.key}`;
        slider.min = control.min;
        slider.max = control.max;
        slider.step = control.step ?? 1;
        slider.value = state[control.key];
        slider.dataset.control = control.key;
        label.htmlFor = slider.id;
        label.textContent = say(control.label);
        const now = make('b', '', group);
        const name = () => {
          now.textContent = say(control.show ? control.show(state[control.key]) : String(state[control.key]));
          slider.setAttribute('aria-valuetext', now.textContent);
        };
        name();
        slider.oninput = () => {
          if (timer !== null) takenOver = true;
          else if (!takenOver) fresh = false;
          stop();
          state = {...state, [control.key]: Number(slider.value)};
          name();
          draw();
          if (takenOver) {
            labels();
            buttons();
          }
          tell();
          onState?.(state, true);
        };
        const settle = () => {
          takenOver = false;
          controls();
        };
        slider.onchange = settle;
        // A drag that ends where it began is no change, but it ends as well.
        slider.onpointerup = slider.onpointercancel = () => setTimeout(() => { if (takenOver && slider.isConnected) settle(); });
      } else {
        group.setAttribute('role', 'group');
        group.setAttribute('aria-label', say(control.label));
        make('span', 'sc-label', group).textContent = say(control.label);
        for (const [option, words] of control.options) {
          const button = make('button', '', group);
          button.type = 'button';
          button.dataset.control = `${control.key}-${option}`;
          button.textContent = say(words);
          button.setAttribute('aria-pressed', String(state[control.key] === option));
          button.onclick = () => set({[control.key]: option}, {replay: control.replay !== false});
        }
      }
    }
    tools.hidden = !tools.childElementCount;
    if (held) tools.querySelector(`[data-control="${CSS.escape(held)}"]`)?.focus({preventScroll: true});
  }

  function render() {
    labels();
    buttons();
    controls();
    draw();
    tell();
  }

  function stop() {
    clearInterval(timer);
    timer = null;
  }

  function pause() {
    stop();
    onState?.(state);
    render();
  }

  /** Nobody watches any more. Without a slider nobody could go on later, so such a picture goes to its end. */
  function leave() {
    if (!(value(scene.controls) ?? []).some(control => control.key === scene.play.key)) state = {...state, [scene.play.key]: value(scene.play.to)};
    pause();
  }

  function play() {
    stop();
    if (!scene.play) return render();
    const {key, from, to, pace} = scene.play, last = value(to);
    if (calm()) {
      state = {...state, [key]: last};
      onState?.(state);
      return render();
    }
    state = {...state, [key]: value(from)};
    timer = setInterval(() => {
      if (!mount.isConnected) return stop();
      if (state[key] < last) state = {...state, [key]: state[key] + 1};
      if (state[key] >= last) stop();
      if (timer === null) render();
      else {
        draw();
        const slider = tools.querySelector(`[data-control="${CSS.escape(key)}"]`);
        if (slider) {
          slider.value = state[key];
          slider.nextElementSibling.textContent = String(state[key]);
        }
      }
      onState?.(state);
    }, pace);
    render();
    onState?.(state); // The first moment counts as well.
  }

  /** Whoever answers or runs something wants to see the picture. It may stand outside the window. */
  function reveal() {
    const {top, bottom} = picture.getBoundingClientRect();
    if (top < 0 || bottom > innerHeight) picture.scrollIntoView({block: 'nearest', behavior: calm() ? 'instant' : 'smooth'});
  }

  function open() {
    opened = true;
    cover(scene.id, false);
    if (scene.after) state = {...state, ...value(scene.after)};
    onOpen?.();
    onState?.(state);
    play();
    reveal();
  }

  function close() {
    stop();
    opened = false;
    fresh = false;
    takenOver = false;
    answer = null;
    state = {...scene.start, ...given};
    cover(scene.id, true);
    onState?.(state);
    render();
    choices.querySelector('button').focus();
  }

  function choose(index) {
    answer = index;
    fresh = true;
    face.dataset.mood = '';
    guess(scene.id, index === rightOne());
    open();
  }

  function set(patch, {replay = false} = {}) {
    fresh = false;
    state = {...state, ...patch};
    // Whoever types while the picture still plays sees its end, not the moment at which it was cut off.
    if (timer !== null && !replay && !(scene.play.key in patch)) state = {...state, [scene.play.key]: value(scene.play.to)};
    if (!replay) stop();
    onState?.(state, true);
    if (replay && opened) play();
    else {
      stop();
      render();
    }
  }

  /* A drawing for a phone is not a small drawing for a screen: scenes get the width that fits, from the first drawing on. */
  const fitting = room => room > 0 && room < 480 ? 330 : 640;
  const {paddingLeft, paddingRight} = getComputedStyle(frame);
  width = fitting(frame.clientWidth - parseFloat(paddingLeft) - parseFloat(paddingRight));
  const watch = new ResizeObserver(([entry]) => {
    const next = fitting(entry.contentRect.width);
    if (next === width) return;
    width = next;
    draw();
  });
  watch.observe(choices); // As wide as the picture, but not as high. The frame itself would grow with each drawing and call again.
  onChange(event => {
    if (event.type === 'studio-language') render();
  }, signal);
  document.addEventListener('visibilitychange', () => { if (document.hidden && timer !== null) leave(); }, {signal});
  signal.addEventListener('abort', () => {
    stop();
    watch.disconnect();
  });
  if (opened) {
    state = {...state, ...value(scene.after)};
    if (scene.play) state = {...state, [scene.play.key]: value(scene.play.to)}; // It has played before, so it stands at its end.
    cover(scene.id, false);
    onOpen?.();
    onState?.(state);
  } else cover(scene.id, true); // An answer in another tab must not show the idea here.
  render();
  return {set, reveal, get state() { return state; }, get open() { return opened; }, get playing() { return timer !== null; }};
}
