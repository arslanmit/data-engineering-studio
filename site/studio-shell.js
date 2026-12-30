// The bar, the place on the map and the way to the next stop. The same on every page.
import {home, offered} from './home.js';
import {LANGUAGES, OFFERED} from './languages.js';
import {language, learned, onChange, say, setLanguage, state, visit} from './studio-state.js';
import {station, stopAt, stops} from './stops.js';
import {art, evt} from './stop-art.js';

const KINDS = {lesson: {en: 'Lesson', de: 'Lektion', tr: 'Ders'}, mission: {en: 'Mission', de: 'Mission', tr: 'Görev'}, lab: {en: 'Lab', de: 'Labor', tr: 'Laboratuvar'}};
const TEXTS = {
  map: {en: 'Map', de: 'Karte', tr: 'Harita'}, academy: {en: 'Academy', de: 'Akademie', tr: 'Akademi'}, missions: {en: 'Missions', de: 'Missionen', tr: 'Görevler'},
  main: {en: 'Studio', de: 'Studio', tr: 'Stüdyo'}, language: {en: 'Language', de: 'Sprache', tr: 'Dil'}, place: {en: 'Place on the map', de: 'Dein Platz auf der Karte', tr: 'Haritadaki yerin'},
  next: {en: 'Next stop', de: 'Nächster Halt', tr: 'Sıradaki durak'}, go: {en: 'Go on', de: 'Weiter', tr: 'Devam et'},
  done: {en: 'Done', de: 'Geschafft', tr: 'Tamam'}, idea: {en: 'What you found out', de: 'Das hast du herausgefunden', tr: 'Öğrendiğin fikir'}, all: {en: 'stops done', de: 'Halte geschafft', tr: 'durak tamam'},
  english: {en: 'Buttons and output in English', de: 'Buttons und Ausgaben auf Englisch', tr: 'Düğmeler ve çıktılar İngilizce'},
};
export const kind = stop => say(KINDS[stop.kind]);

const bar = document.getElementById('studio-bar');
const strip = document.getElementById('studio-strip');
const foot = document.getElementById('studio-next');
const mine = stops.filter(offered);
let here = null;

function make(tag, look, words) {
  const element = document.createElement(tag);
  if (look) element.className = look;
  if (words !== undefined) element.textContent = words;
  return element;
}

function link(words, href, current) {
  const element = make('a', '', words);
  element.href = href;
  if (current) element.setAttribute('aria-current', 'page');
  return element;
}

const page = () => location.pathname.split('/').pop().replace(/\.html$/, '');

/** The list of the languages. It lies invisible over a sign with the present one, because their names need more room than a phone has. */
function languages() {
  const box = make('div', 'st-language'), sign = make('span'), list = make('select');
  sign.setAttribute('aria-hidden', 'true');
  sign.dataset.code = language().toUpperCase();
  sign.dataset.name = LANGUAGES[language()].name;
  list.setAttribute('aria-label', say(TEXTS.language));
  for (const code of OFFERED) {
    const option = new Option(LANGUAGES[code].name, code, false, code === language());
    option.lang = code;
    list.append(option);
  }
  list.onchange = () => setLanguage(list.value); // draw() gives the focus to the new list.
  box.append(sign, list);
  return box;
}

function drawBar() {
  const name = make('a', 'st-name'), words = make('span'), count = make('div', 'st-count'), meter = make('i');
  name.href = home;
  name.innerHTML = evt('curious', 42);
  words.append(make('strong', '', 'Ümit Arslan'), make('span', '', 'Data Engineering Studio'));
  name.append(words);
  const links = make('div', 'st-links');
  links.setAttribute('role', 'navigation');
  links.setAttribute('aria-label', say(TEXTS.main));
  links.append(link(say(TEXTS.map), home, !here && ['', 'index', 'map'].includes(page())), link(say(TEXTS.academy), './learn.html', page() === 'learn'),
    link(say(TEXTS.missions), './missions.html', page() === 'missions' || here?.kind === 'mission'));
  const finished = mine.filter(stop => state(stop) === 'done').length;
  meter.style.setProperty('--done', `${100 * finished / mine.length}%`);
  meter.setAttribute('aria-hidden', 'true');
  count.append(make('span', '', `${finished} / ${mine.length}`), meter);
  count.title = `${finished} / ${mine.length} ${say(TEXTS.all)}`;
  bar.lang = language();
  bar.replaceChildren(name, links, count, languages());
}

function drawStrip() {
  if (!strip) return;
  strip.hidden = !here;
  if (!here) return;
  const from = station(here.station), where = make('div', 'st-where'), path = make('div', 'st-path');
  strip.dataset.station = from.id;
  strip.lang = language();
  strip.setAttribute('aria-label', say(TEXTS.place));
  path.append(link(say(TEXTS.map), home), make('span', '', '›'), link(say(from), home + '#' + from.id), make('span', '', '› ' + kind(here)));
  if (here.english && language() !== 'en') path.append(make('span', '', '· ' + say(TEXTS.english)));
  where.append(path, make('p', 'st-title', say(here)));
  if (learned(here)) where.append(make('p', 'st-idea', `${say(TEXTS.idea)}: ${say(here.idea)}`));
  const picture = make('div');
  picture.innerHTML = art(from.id);
  strip.replaceChildren(picture, where);
  if (state(here) === 'done') strip.append(make('span', 'st-done', '✓ ' + say(TEXTS.done)));
}

/** The next stop on the way that is still open. After the last one the way starts again. */
function nextAfter(stop) {
  const at = mine.indexOf(stop), way = [...mine.slice(at + 1), ...mine.slice(0, at)];
  return way.find(other => state(other) !== 'done') ?? way[0];
}

function drawFoot() {
  if (!foot) return;
  foot.hidden = !here;
  if (!here) return;
  const next = nextAfter(here), words = make('div'), picture = make('div');
  foot.dataset.station = next.station;
  foot.lang = language();
  foot.setAttribute('aria-label', say(TEXTS.next));
  picture.innerHTML = art(next.station);
  words.append(make('small', '', `${say(TEXTS.next)} · ${say(station(next.station))} · ${kind(next)}`), make('strong', '', say(next)), make('p', '', say(learned(next) ? next.idea : station(next.station).idea)));
  const go = link(say(TEXTS.go) + ' →', next.href);
  go.setAttribute('aria-label', `${say(TEXTS.go)}: ${say(next)}`);
  foot.replaceChildren(picture, words, go);
}

const originals = new Map();
/** The parts of the page that have a twin in any language: [data-de], [data-tr] and so on, or [data-de-title] for an attribute. */
const withTwin = (name = '') => document.querySelectorAll(Object.keys(LANGUAGES).map(code => `[data-${code}${name}]`).join());

/**
 * Fixed words of a lab carry their German twin in data-de. {0} stands for the first element inside, {0:words} gives it new words.
 * An attribute has its twin beside it: data-de-aria-label. The words that a lab writes by itself are in lab-words.js.
 */
function translate() {
  for (const element of withTwin()) {
    if (!originals.has(element)) originals.set(element, [...element.childNodes]);
    const twin = element.getAttribute('data-' + language()), nodes = originals.get(element), inside = nodes.filter(node => node.nodeType === Node.ELEMENT_NODE);
    // Without a twin the English words stand there, and on a page in another language they say so.
    const spoken = language() === 'en' ? '' : twin === null ? 'en' : language();
    if (element.lang === spoken) continue; // The same words again would be news for a screen reader.
    if (spoken) element.lang = spoken;
    else element.removeAttribute('lang');
    element.replaceChildren(...twin === null ? nodes : twin.split(/(\{\d(?::[^}]*)?\})/).map(part => {
      const [, number, words] = /^\{(\d)(?::(.*))?\}$/.exec(part) ?? [];
      if (number === undefined) return part;
      const copy = inside[number].cloneNode(true);
      if (words) copy.textContent = words;
      return copy;
    }));
  }
  for (const name of ['aria-label', 'placeholder', 'title']) for (const element of withTwin('-' + name)) {
    if (!element.hasAttribute('data-en-' + name)) element.setAttribute('data-en-' + name, element.getAttribute(name));
    element.setAttribute(name, element.getAttribute(`data-${language()}-${name}`) ?? element.getAttribute('data-en-' + name));
  }
}

/** The way from the page to one of its elements, and back. New words may bring a new element to the same place. */
const way = element => element.parentElement ? [...way(element.parentElement), [...element.parentElement.children].indexOf(element)] : [];
const at = steps => steps.reduce((element, step) => element?.children[step], document.documentElement);

function draw() {
  const held = document.activeElement, place = held ? way(held) : [];
  drawBar();
  drawStrip();
  drawFoot();
  translate();
  if (here?.kind === 'lab' && !here.english) document.documentElement.lang = language();
  if (held && !held.isConnected) at(place)?.focus({preventScroll: true}); // Another tab has changed the language.
}

/** Pages with several stops call this whenever the learner moves on. */
export function arrive(stop) {
  here = stop ?? null;
  if (here) visit(here.id);
  draw();
}

onChange(draw);
arrive(['learn', 'missions'].includes(page()) ? null : stopAt(location.pathname, location.search));
