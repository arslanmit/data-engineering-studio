// Puts the picture of a lab above the lab. The lab itself works without it.
import {show} from './scene-kit.js';
import {scenes} from './scenes-labs.js';
import {stopAt} from './stops.js';
import {onChange, say} from './studio-state.js';

const MISSING = {en: 'The picture did not load. The lab below works without it.', de: 'Das Bild wurde nicht geladen. Das Labor darunter funktioniert auch ohne.', tr: 'Resim yüklenemedi. Aşağıdaki laboratuvar onsuz da çalışır.'};

async function recorded(name) {
  const response = await fetch('./pictures.json');
  if (!response.ok) throw new Error(`pictures.json: ${response.status}`);
  const data = (await response.json())[name];
  if (!data) throw new Error(`pictures.json has nothing for "${name}"`);
  return data;
}

/**
 * Some labs offer the same choice as their picture. Then a choice in one of them is a choice in both.
 * lab: a key of the scene and its control in the lab, which is a list, a slider or a group of buttons with a value.
 * knows: the values that the picture can draw, if the lab offers more. With another one in the lab, both stay as they are until the next choice.
 * joins: the lab keeps its last choice by itself. So on a new visit the picture joins the lab, and an answer explains its own example and leaves
 * the lab alone. The next choice in one of them brings both together.
 * keep: what somebody can set up in the lab and another choice would overwrite.
 * form: the numbers of the lab that the picture draws. place: its element, drawn(state): what the picture shows, take(state, numbers): the new state.
 */
function together(mount, picture, {lab: links, knows = {}, joins, keep, form}) {
  const keys = Object.keys(links), linked = Object.values(links).join(', '), start = picture.state;
  const parts = key => [...document.querySelectorAll(links[key])].filter(part => !part.closest('[hidden]'));
  const chosen = key => {
    const found = parts(key);
    return (found.length > 1 ? found.find(part => part.checked || part.getAttribute('aria-pressed') === 'true') : found[0])?.value;
  };
  const fields = () => form ? [...document.querySelectorAll(`${form.place} input`)] : [];
  const standing = () => JSON.stringify([keys.map(key => chosen(key) ?? ''), fields().map(field => field.value)]);
  const setUp = () => keep ? JSON.stringify([...document.querySelectorAll(keep)].map(part => part.type === 'checkbox' ? part.checked : part.value)) : '';
  const unknown = key => Boolean(knows[key]) && !knows[key].includes(chosen(key));
  const drawn = () => keys.map(key => String(picture.state[key]));
  let telling = false, owed = false;
  let shown = drawn(); // The choices of the picture when it last spoke with the lab.
  let heard = standing(); // What the picture knows of the lab. A click that changes nothing there is no news.
  let given = setUp(); // What the lab has filled in by itself. Anything else is the work of the learner.

  /** Says whether the lab has the choice now. */
  function choose(key) {
    const value = String(picture.state[key]), found = parts(key), group = found.length > 1, part = group ? found.find(one => one.value === value) : found[0];
    if (!part || chosen(key) === value || unknown(key) && shown[keys.indexOf(key)] === value) return true;
    if (part.matches(':disabled') || part.options && ![...part.options].some(option => option.value === value)) return false;
    if (group) part.click();
    else {
      part.value = value;
      for (const kind of ['input', 'change']) part.dispatchEvent(new Event(kind, {bubbles: true}));
    }
    given = setUp();
    return true;
  }

  function tell(byHand = false) {
    owed ||= byHand; // The picture still plays, or the lab is busy: the choice waits.
    if (!picture.open || picture.playing) return;
    const before = standing();
    // An answer must not throw away what somebody has set up in the lab. A choice in the picture may.
    if (owed || !joins && setUp() === given) {
      telling = true;
      owed = keys.map(choose).includes(false);
      telling = false;
      shown = drawn();
    }
    heard = standing();
    if (form && heard !== before) setTimeout(() => follow(true)); // Another choice brings other numbers into the form.
  }

  function numbers(state) {
    const typed = fields(), shown = form?.drawn(state);
    if (typed.every(field => field.valueAsNumber === shown[field.id])) return {};
    return form.take(state, Object.fromEntries(typed.map(field => [field.id, field.valueAsNumber])));
  }

  function follow(anyway = false) {
    const now = standing();
    if (!picture.open || now === heard && !anyway) return;
    heard = now;
    const news = {};
    for (const key of keys) {
      const value = chosen(key);
      if (value && !unknown(key) && value !== String(picture.state[key])) news[key] = typeof start[key] === 'number' ? Number(value) : value;
    }
    Object.assign(news, numbers({...picture.state, ...news}));
    if (Object.keys(news).length) picture.set(news);
  }

  for (const kind of ['input', 'change', 'click']) document.addEventListener(kind, event => {
    // The list of languages in the bar reports a change as well, and it is no choice in the lab.
    if (telling || event.composedPath().some(part => part === mount || part.matches?.('.st-bar'))) return;
    if (event.target.closest?.(linked) && (kind === 'change' || event.target.closest('button'))) given = setUp();
    // Whoever sets something in the lab goes on there, so the picture joins them. A click beside the controls is no step.
    // Before the guess nothing counts. A field reports its change late, when the guess takes the focus away.
    if (picture.open) setTimeout(() => follow(kind !== 'click')); // The lab answers first. It may move its other controls.
  });
  /* A lab may fill its lists later, and it may be busy for a while. */
  const ready = new MutationObserver(changes => {
    if (changes.some(change => change.type === 'childList')) given = setUp();
    tell();
  });
  for (const place of Object.values(links)) {
    const list = document.querySelector(place.split(' ')[0]), group = list?.closest('fieldset');
    if (list) ready.observe(list, {childList: true});
    if (group) ready.observe(group, {attributes: true, attributeFilter: ['disabled']});
  }
  const begin = () => joins ? follow(true) : tell();
  addEventListener('pageshow', begin); // After "back" the browser fills the form in again without a word.
  begin();
  return tell;
}

const mount = document.querySelector('.st-scene');
const scene = scenes[stopAt(location.pathname, location.search)?.scene];
if (mount && scene) {
  try {
    let tell;
    const picture = show(mount, scene, {data: scene.recorded ? await recorded(scene.id) : undefined, onState: (state, byHand) => tell?.(byHand)});
    if (scene.lab) tell = together(mount, picture, scene);
  } catch (error) {
    console.error(error);
    const explain = () => { mount.textContent = say(MISSING); };
    explain();
    onChange(explain);
  }
}
