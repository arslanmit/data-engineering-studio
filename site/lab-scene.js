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

const mount = document.querySelector('.st-scene');
const scene = scenes[stopAt(location.pathname, location.search)?.scene];
if (mount && scene) {
  try {
    show(mount, scene, {data: scene.recorded ? await recorded(scene.id) : undefined});
  } catch (error) {
    console.error(error);
    const explain = () => { mount.textContent = say(MISSING); };
    explain();
    onChange(explain);
  }
}
