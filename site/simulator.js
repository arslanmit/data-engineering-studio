import {scenarios} from './sim-data.js';
import {renderStage} from './sim-stage.js';
import {delivery} from './delivery-nodes.js';
import {streaming} from './stream-nodes.js';

const el = id => document.getElementById(id);
const repo = 'https://github.com/arslanmit/data-engineering-studio/blob/main/';
const topics = [...streaming,...delivery];
let topic, frames, cursor, timer, unlocked, breakpoint;
const duration = () => 2700 / Number(el('speed').value);
const locked = () => el('mode').value === 'interview' && !unlocked;
const animations = () => el('stage').getAnimations({subtree:true});
function controls() {
  const end = cursor === frames.length-1;
  const block = locked() && cursor === breakpoint;
  el('play').textContent = timer ? 'Pause' : end ? 'Replay' : frames[cursor].stop ? 'Recover' : 'Play';
  el('play').disabled = block;
  el('next').disabled = end || block;
  el('prev').disabled = cursor === 0;
  el('seek').max = locked() ? breakpoint : frames.length-1;
  el('seek').value = cursor;
  el('position').textContent = (cursor+1)+' / '+frames.length;
  el('status').textContent = frames[cursor].stop ? 'Paused · incident' : end ? 'Complete' : timer ? 'Playing' : 'Ready to step';
  el('challenge').hidden = !block;
  el('source').hidden = block;
  el('evidence').parentElement.hidden = block;
}
function pause() {
  clearTimeout(timer);
  timer = null;
  animations().forEach(a=>a.pause());
  controls();
}
function schedule() {
  clearTimeout(timer);
  timer = setTimeout(()=>move(cursor+1,true),duration());
  controls();
}
function move(index, playing=false, animate=true) {
  const previous = frames[cursor];
  clearTimeout(timer);
  timer = null;
  cursor = Math.min(Math.max(0,index),locked()?breakpoint:frames.length-1);
  const frame = frames[cursor];
  const key = frame.topic || topic;
  const lab = topics.find(item=>item.id===key);
  const source = lab.steps[frame.step];
  const prior = previous && (previous.topic || topic) === key ? previous : null;
  renderStage(el('stage'),key,frame,prior,animate ? duration()*.7 : 0);
  el('frame').textContent = frame.title;
  el('detail').textContent = frame.detail;
  el('story').classList.toggle('fault',Boolean(frame.stop));
  el('history').replaceChildren(...frames.slice(0,cursor+1).map(f=>{
    const item = document.createElement('li');
    item.textContent = f.title;
    return item;
  }));
  el('step').textContent = lab.title+' / '+source.name;
  el('file').textContent = source.file;
  el('file').href = repo+source.file;
  el('snippet').replaceChildren(...source.code.split('\n').map((line,i)=>{
    const row = document.createElement(i+1===frame.line ? 'mark' : 'span');
    row.textContent = line;
    return row;
  }));
  el('diagram').href = './technical.html#'+key;
  el('evidence').textContent = source.evidence;
  el('proof').href = repo+lab.proof;
  if (playing && !frame.stop && cursor < frames.length-1) schedule();
  else controls();
}
function reset() {
  const lineage = topic==='lineage';
  el('mode').disabled = lineage;
  if (lineage) el('mode').value='normal';
  const normal = el('mode').value==='normal';
  const scenario = scenarios[topic];
  frames = lineage ? ['scala','kafka','spark'].flatMap(key=>scenarios[key].normal.map(f=>({...f,topic:key,title: key.toUpperCase()+' · '+f.title})))
    : normal ? scenario.normal : scenario.incident;
  el('title').textContent = lineage ? 'Trace evt-042' : scenario.title;
  el('scenario').textContent = lineage ? 'A fictional event connects three independent examples. Follow its validation, partition and output. Choose a technology to inject a fault.'
    : normal ? 'Explore the normal path or choose a failure scenario.' : scenario.fault;
  el('question').textContent = scenario?.question || '';
  unlocked = false;
  breakpoint = frames.findIndex(f=>f.stop);
  cursor = -1;
  move(0,false,false);
}
function selectTopic() {
  const hash = location.hash.slice(1);
  topic = topics.some(t=>t.id===hash) ? hash : 'lineage';
  for (const a of el('topics').children) a.setAttribute('aria-current',a.hash==='#'+topic?'page':'false');
  reset();
}
for (const t of [{id:'lineage',title:'Event lineage'},...topics]) {
  const a = document.createElement('a');
  a.href = '#'+t.id;
  a.textContent = t.title;
  el('topics').append(a);
}
el('mode').onchange = el('reset').onclick = reset;
el('play').onclick = () => {
  if (timer) return pause();
  if (cursor === frames.length-1) reset();
  if (frames[cursor].stop) return move(cursor+1,true);
  animations().forEach(a=>a.play());
  schedule();
};
el('reveal').onclick = () => {
  unlocked=true;
  move(cursor+1,true);
  el('play').focus();
};
el('speed').onchange = () => { if (timer) schedule(); };
el('prev').onclick = () => move(cursor-1,false,false);
el('next').onclick = () => move(cursor+1);
el('seek').oninput = e => move(Number(e.target.value),false,false);
el('present').onclick = () => {
  const on = document.body.classList.toggle('present');
  el('present').setAttribute('aria-pressed',String(on));
  el('present').textContent = on ? 'Exit presentation' : 'Presenter view';
};
window.addEventListener("resize", () => {
  // Motion coordinates belong to the old layout. Keep the current frame.
  animations().forEach(animation => animation.cancel());
  el("stage").querySelectorAll(".sim-stage-particle").forEach(node => node.remove());
});
window.addEventListener('hashchange',selectTopic);
document.addEventListener('visibilitychange',()=>{if(document.hidden && timer) pause();});
window.addEventListener('keydown', e=>{
  if (e.key==='Escape' && document.body.classList.contains('present')) el('present').click();
  if (e.altKey || e.ctrlKey || e.metaKey || e.target.matches('input, select, pre, code')) return;
  if (e.key==='ArrowRight') el('next').click();
  if (e.key==='ArrowLeft') el('prev').click();
  if (e.key===' ' && !e.target.matches('button,a')) { e.preventDefault(); el('play').click(); }
});
selectTopic();
// An address with a topic leads to the diagram, not to the question above it.
if (topics.some(topic => '#' + topic.id === location.hash)) el('topics').scrollIntoView();
