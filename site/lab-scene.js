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
 */
function together(mount, picture, links) {
  const parts = key => [...document.querySelectorAll(links[key])].filter(part => !part.closest('[hidden]'));
  const chosen = key => {
    const found = parts(key);
    return (found.length > 1 ? found.find(part => part.checked || part.getAttribute('aria-pressed') === 'true') : found[0])?.value;
  };
  const start = picture.state;
  let telling = false, typed = false;

  function choose(key) {
    const value = String(picture.state[key]), found = parts(key), part = found.length > 1 ? found.find(one => one.value === value) : found[0];
    if (!part || part.matches(':disabled') || chosen(key) === value) return;
    if (found.length > 1) return part.click();
    if (part.options && ![...part.options].some(option => option.value === value)) return; // The lab still loads its list.
    part.value = value;
    for (const kind of ['input', 'change']) part.dispatchEvent(new Event(kind, {bubbles: true}));
  }

  function tell(byHand = false) {
    // An answer must not throw away what somebody has typed into the lab. A choice in the picture may.
    if (!picture.open || picture.playing || typed && !byHand) return;
    telling = true;
    Object.keys(links).forEach(choose);
    telling = false;
  }

  function follow() {
    if (!picture.open) return; // The closed picture stays with its question.
    const news = Object.keys(links).map(key => [key, chosen(key)]).filter(([key, value]) => value && value !== String(picture.state[key]));
    if (news.length) picture.set(Object.fromEntries(news.map(([key, value]) => [key, typeof start[key] === 'number' ? Number(value) : value])));
  }

  for (const kind of ['input', 'change', 'click']) document.addEventListener(kind, event => {
    if (telling || event.composedPath().includes(mount)) return;
    if (kind === 'input' && event.target.matches('textarea, input:not([type=range], [type=radio], [type=checkbox])')) typed = true;
    setTimeout(follow); // The lab answers first. It may move its other controls.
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
      tell = together(mount, picture, scene.lab);
      tell();
    }
  } catch (error) {
    console.error(error);
    const explain = () => { mount.textContent = say(MISSING); };
    explain();
    onChange(explain);
  }
}
