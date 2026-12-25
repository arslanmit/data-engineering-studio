// What this browser remembers for the whole studio. Nothing leaves the browser.
const LANGUAGE = 'studio-language';
const PROGRESS = 'studio-progress-v1';
const ACADEMY = 'studio-academy-v1';
const memory = new Map(); // Takes over when the browser blocks its storage.

function read(key) {
  try {
    return localStorage.getItem(key) ?? memory.get(key) ?? null;
  } catch {
    return memory.get(key) ?? null;
  }
}

function write(key, value) {
  memory.set(key, value);
  try {
    localStorage.setItem(key, value);
  } catch {
    // The value lives as long as the page.
  }
}

function object(value) {
  return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
}

function parsed(key) {
  try {
    return object(JSON.parse(read(key) || '{}'));
  } catch {
    return {};
  }
}

const tell = name => globalThis.document?.dispatchEvent(new CustomEvent(name));

export const language = () => read(LANGUAGE) === 'tr' ? 'tr' : 'en';

export function setLanguage(next) {
  write(LANGUAGE, next === 'tr' ? 'tr' : 'en');
  tell('studio-language');
}

/** Texts come as {en, tr}. Names and numbers are the same in both languages. */
export const say = words => typeof words === 'object' ? words[language()] : String(words);

/** The day as the learner sees it on the wall, not in UTC. */
export function today(now = new Date()) {
  const two = value => String(value).padStart(2, '0');
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

export function progress() {
  const saved = parsed(PROGRESS);
  return {
    visits: object(saved.visits), guesses: object(saved.guesses), daily: object(saved.daily),
    days: Array.isArray(saved.days) ? saved.days : [],
  };
}

function save(next, day) {
  const days = day && !next.days.includes(day) ? [...next.days, day].sort().slice(-90) : next.days;
  write(PROGRESS, JSON.stringify({...next, days}));
  tell('studio-progress');
}

export function visit(stop, day = today()) {
  const now = progress();
  if (now.visits[stop] === day) return;
  save({...now, visits: {...now.visits, [stop]: day}}, day);
}

/** Keeps the first answer for the hit rate and the latest one for the map. */
export function guess(scene, right, day = today()) {
  const now = progress(), old = object(now.guesses[scene]);
  save({...now, guesses: {...now.guesses, [scene]: {first: old.first ?? right, right, tries: (old.tries ?? 0) + 1, day}}}, day);
}

export const guessed = scene => progress().guesses[scene];

/** The idea of a stop would give the answer away, so it shows only after a guess. */
export const learned = (stop, {guesses} = progress()) => Boolean(guesses[stop.scene]);

/** A lesson is done after its challenge. Any other stop is done after a right guess at its picture. */
export function state(stop, {visits, guesses} = progress(), academy = parsed(ACADEMY)) {
  const answers = guesses[stop.scene];
  if (stop.kind === 'lesson') {
    const lesson = object(academy[stop.lesson]);
    if (lesson.passed) return 'done';
    return visits[stop.id] || answers || Object.keys(lesson).length ? 'open' : 'new';
  }
  if (answers?.right) return 'done';
  return visits[stop.id] || answers ? 'open' : 'new';
}

/** The first stop on the way that is not done yet. */
export const following = (stops, saved) => stops.find(stop => state(stop, saved?.progress, saved?.academy) !== 'done');

/** Days in a row with a visit or a guess. Yesterday still counts, because today is not over. */
export function streak({days} = progress(), now = new Date()) {
  const seen = new Set(days);
  const day = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  if (!seen.has(today(day))) day.setDate(day.getDate() - 1);
  let count = 0;
  while (seen.has(today(day))) {
    count++;
    day.setDate(day.getDate() - 1);
  }
  return count;
}

/** Wrong answers of earlier days come back first, then pictures without an answer, then all again. */
export function choose(stops, guesses, day) {
  const wrong = stops.filter(stop => guesses[stop.scene] && !guesses[stop.scene].right && guesses[stop.scene].day !== day);
  const fresh = stops.filter(stop => !guesses[stop.scene]);
  const pool = wrong.length ? wrong : fresh.length ? fresh : stops;
  const number = Math.floor(Date.parse(day + 'T00:00:00Z') / 86400000);
  return pool[number % pool.length];
}

/** The question of the day stays the same until midnight, also after its answer. */
export function daily(stops, day = today()) {
  const now = progress();
  const kept = now.daily.day === day && stops.find(stop => stop.id === now.daily.stop);
  if (kept) return kept;
  const next = choose(stops, now.guesses, day);
  write(PROGRESS, JSON.stringify({...now, daily: {day, stop: next.id}}));
  return next;
}

/** Calls back after each change. A signal ends that. */
export function onChange(run, signal) {
  for (const name of ['studio-language', 'studio-progress']) document.addEventListener(name, run, {signal});
  // Another tab may move the learner on.
  addEventListener('storage', run, {signal});
}
