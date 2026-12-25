// Puts the picture of a lab above the lab. The lab itself works without it.
import {show} from './scene-kit.js';
import {scenes} from './scenes-labs.js';
import {stopAt} from './stops.js';
import {onChange, say} from './studio-state.js';

const MISSING = {en: 'The picture did not load. The lab below works without it.', tr: 'Resim yüklenemedi. Aşağıdaki laboratuvar onsuz da çalışır.'};

async function recorded(name) {
  const response = await fetch('./pictures.json');
  if (!response.ok) throw new Error(`pictures.json: ${response.status}`);
  const data = (await response.json())[name];
  if (!data) throw new Error(`pictures.json has nothing for "${name}"`);
  return data;
}

/**
 * Some labs offer the same choice as their picture. Then a choice in one of them is a choice in both.
 * links: a key of the scene and its control in the lab, which is a list, a slider or a group of buttons with a value.
 * form: the numbers of the lab that the picture draws. place: its element, drawn(state): what the picture shows, take(state, numbers): the new state.
 */
function together(mount, picture, links, form) {
  const parts = key => [...document.querySelectorAll(links[key])].filter(part => !part.closest('[hidden]'));
  const chosen = key => {
    const found = parts(key);
    return (found.length > 1 ? found.find(part => part.checked || part.getAttribute('aria-pressed') === 'true') : found[0])?.value;
  };
  const start = picture.state, linked = Object.values(links).join(', ');
  let telling = false, own = false;

  function choose(key) {
    const value = String(picture.state[key]), found = parts(key), part = found.length > 1 ? found.find(one => one.value === value) : found[0];
    if (!part || part.matches(':disabled') || chosen(key) === value) return;
    if (found.length > 1) return part.click();
    if (part.options && ![...part.options].some(option => option.value === value)) return; // The lab still loads its list.
    part.value = value;
    for (const kind of ['input', 'change']) part.dispatchEvent(new Event(kind, {bubbles: true}));
  }

  function tell(byHand = false) {
    // An answer must not throw away what somebody has set up in the lab. A choice in the picture may.
    if (!picture.open || picture.playing || own && !byHand) return;
    telling = true;
    Object.keys(links).forEach(choose);
    telling = false;
    if (form) setTimeout(follow); // Another choice brings other numbers into the form.
  }

  function numbers(state) {
    const fields = form ? [...document.querySelectorAll(`${form.place} input`)] : [], shown = form?.drawn(state);
    if (fields.every(field => field.valueAsNumber === shown[field.id])) return {};
    return form.take(state, Object.fromEntries(fields.map(field => [field.id, field.valueAsNumber])));
  }

  function follow() {
    if (!picture.open) return;
    const news = {};
    for (const key of Object.keys(links)) {
      const value = chosen(key);
      if (value && value !== String(picture.state[key])) news[key] = typeof start[key] === 'number' ? Number(value) : value;
    }
    Object.assign(news, numbers({...picture.state, ...news}));
    if (Object.keys(news).length) picture.set(news);
  }

  for (const kind of ['input', 'change', 'click']) document.addEventListener(kind, event => {
    if (telling || event.composedPath().includes(mount)) return;
    if (kind !== 'click' && !event.target.closest(linked)) own = true;
    // What happens before the guess must not change the answer. A field also reports its change when it loses the focus to a guess.
    if (picture.open) setTimeout(follow); // The lab answers first. It may move its other controls.
  });
  const lists = new MutationObserver(() => tell());
  for (const place of Object.values(links)) {
    const list = document.querySelector(place.split(' ')[0]);
    if (list) lists.observe(list, {childList: true});
  }
  return tell;
}

const mount = document.querySelector('.st-scene');
const scene = scenes[stopAt(location.pathname, location.search)?.scene];
if (mount && scene) {
  try {
    let tell;
    const picture = show(mount, scene, {data: scene.recorded ? await recorded(scene.id) : undefined, onState: (state, byHand) => tell?.(byHand)});
    if (scene.lab) {
      tell = together(mount, picture, scene.lab, scene.form);
      tell();
    }
  } catch (error) {
    console.error(error);
    const explain = () => { mount.textContent = say(MISSING); };
    explain();
    onChange(explain);
  }
}
