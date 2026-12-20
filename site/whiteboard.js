import {createPlayer} from './flow-player.js';
import {createCanvas} from './board-canvas.js';
import {review, assumptions} from './board-review.js';

const el = id => document.getElementById(id);
const types = {source:'Event source',kafka:'Kafka',spark:'Spark',databricks:'Databricks',lake:'Object storage',
  airflow:'Airflow',snowflake:'Snowflake',duckdb:'DuckDB',dbt:'dbt',bi:'BI dashboard',
  terraform:'Terraform',redis:'Redis',custom:'Custom service'};
const numbers = ['dau','events','peak','bytes','days'];
let graph = {nodes:[],edges:[]};
let selected = null, connecting = false, serial = 0;
const undo = [], redo = [];
const message = text => {el('message').textContent = text;};
const canvas = createCanvas(el('canvas'), {
  select(id) { selected = id; draw(); },
  move(id,x,y) {
    const node = graph.nodes.find(n=>n.id===id);
    if (!node || (node.x===x && node.y===y)) return;
    change(()=>Object.assign(node,{x,y}),id);
  },
  add,
  connect(from,to) {
    if (from===to || graph.edges.some(e=>e.from===from && e.to===to)) {
      selected=null; draw();
      message('Choose two different components without an existing link in that direction.');
      return;
    }
    const id = 'e'+(++serial);
    const type = graph.nodes.find(n=>n.id===from).type;
    const label = ({terraform:'provisions',airflow:'schedules',lake:'files',spark:'results',databricks:'Delta writes',dbt:'models'})[type] || 'events';
    change(()=>graph.edges.push({id,from,to,label}),id);
  }
});

const player = createPlayer(canvas, () => ({...graph,...settings()}));
el('sample').onclick = () => sample('spark');
el('deltaSample').onclick = () => sample('databricks');
function sample(engine) {
  if (graph.nodes.length) return;
  change(()=>{
    for (const [i,type] of ['source','kafka',engine,'lake','bi'].entries()) {
      const id='n'+(++serial);
      graph.nodes.push({id,type,label:engine==='databricks' && type==='lake'?'Delta tables':types[type],x:12+i*196,y:152});
      if (i) graph.edges.push({id:'e'+(++serial),from:graph.nodes[i-1].id,to:id,label:['','events','records',engine==='databricks'?'Delta writes':'results',engine==='databricks'?'SQL':'files'][i]});
    }
  });
};
function settings() {
  return {brief:el('brief').value,decisions:el('decisions').value,realtime:el('realtime').checked,
    ...Object.fromEntries(numbers.map(id=>[id,el(id).valueAsNumber]))};
}
function assess() {
  el('metrics').replaceChildren();
  el('notes').replaceChildren();
  if (!numbers.every(id=>el(id).value && el(id).validity.valid)) {
    el('notes').textContent = 'Enter valid workload values to recalculate.';
    return;
  }
  const result = review({...settings(),...graph});
  for (const [label,value] of result.metrics) {
    const cell = document.createElement('div');
    const amount = document.createElement('strong');
    amount.textContent = value;
    cell.append(label,amount);
    el('metrics').append(cell);
  }
  for (const note of result.notes) {
    const li = document.createElement('li');
    li.textContent = note;
    el('notes').append(li);
  }
}
function item() {return [...graph.nodes,...graph.edges].find(n=>n.id===selected);}
function draw() {
  canvas.render(graph,selected,connecting);
  player.sync(selected);
  const name = id => graph.nodes.find(n=>n.id===id).label;
  el('edgeList').replaceChildren(...graph.edges.map(edge=>{
    const li=document.createElement('li');
    const button=document.createElement('button');
    button.textContent=name(edge.from)+' → '+name(edge.to)+' · '+edge.label;
    button.onclick=()=>{connecting=false;selected=edge.id;draw();el('label').select();};
    li.append(button);
    return li;
  }));
  el('connections').hidden=!graph.edges.length;
  const current = item();
  el('inspector').hidden = !current || connecting;
  el('instruction').hidden = !el('inspector').hidden;
  el('instruction').textContent = connecting
    ? (current ? 'Choose a destination for '+current.label+'.' : 'Choose the source, then the destination.')
    : 'Select a component or arrow to rename or delete it. Move a focused card with arrow keys. Hold Shift for larger steps.';
  if (current) {
    el('selected').textContent = current.type ? 'Component' : 'Connection';
    el('label').value = current.label;
  }
  el('link').setAttribute('aria-pressed',String(connecting));
  el('link').textContent = connecting ? 'Cancel connection' : 'Connect';
  el('undo').disabled = !undo.length;
  el('redo').disabled = !redo.length;
  el('clear').disabled = !graph.nodes.length;
  message(connecting ? (current ? 'Select the destination.' : 'Select the source.') :
    graph.nodes.length ? graph.nodes.length+' components · '+graph.edges.length+' connections' : 'Start with an event source or a custom service.');
  assess();
}
function change(update, id=null) {
  undo.push(structuredClone(graph));
  if (undo.length>60) undo.shift();
  redo.length=0;
  update();
  selected=id;
  connecting=false;
  draw();
}
function restore(stack,other) {
  if (!stack.length) return;
  other.push(graph);
  graph=stack.pop();
  selected=null;
  connecting=false;
  draw();
}
function add(type,x,y) {
  if (!Object.hasOwn(types,type)) return;
  if (graph.nodes.length>=20) return message('This board supports 20 components.');
  if (!Number.isFinite(x)||!Number.isFinite(y)) {
    const positions = Array.from({length:20},(_,i)=>[12+(Math.floor(i/5)%2 ? 4-i%5 : i%5)*196,44+Math.floor(i/5)*132]);
    [x,y] = positions.find(([a,b])=>graph.nodes.every(n=>Math.abs(n.x-a)>=148||Math.abs(n.y-b)>=64)) ||
      positions.find(([a,b])=>graph.nodes.every(n=>n.x!==a||n.y!==b));
  }
  const id='n'+(++serial);
  const label=types[type];
  change(()=>graph.nodes.push({id,type,label,x,y}),id);
  el('canvas').querySelector('[data-id="'+id+'"]')?.scrollIntoView({block:'nearest',inline:'nearest'});
  if (type==='custom') el('label').select();
}
for (const [key,name] of Object.entries(types)) {
  const button=document.createElement('button');
  const icon=document.createElement('b');
  icon.setAttribute('aria-hidden','true');
  icon.textContent=key==='custom'?'+':name.slice(0,2).toUpperCase();
  button.append(icon,name);
  button.dataset.type=key;
  button.draggable=true;
  button.ondragstart=e=>e.dataTransfer.setData('text/plain',key);
  button.onclick=()=>add(key);
  el('palette').append(button);
}
el('assumptions').textContent=assumptions;
el('link').onclick=()=>{connecting=!connecting; selected=null; draw();};
el('undo').onclick=()=>restore(undo,redo);
el('redo').onclick=()=>restore(redo,undo);
el('clear').onclick=()=>change(()=>{graph={nodes:[],edges:[]};});
el('remove').onclick=()=>change(()=>{
  graph.nodes=graph.nodes.filter(n=>n.id!==selected);
  graph.edges=graph.edges.filter(e=>![e.id,e.from,e.to].includes(selected));
});
el('inspector').onsubmit=e=>{
  e.preventDefault();
  const label=el('label').value.trim();
  if (label && item()) change(()=>{item().label=label;},selected);
};
for (const id of [...numbers,'realtime']) el(id).oninput=()=>{assess();player.sync(selected);};

function validInputs() {
  return numbers.every(id=>el(id).value && el(id).reportValidity());
}
el('save').onclick=()=>{
  if (!validInputs()) return;
  const a=document.createElement('a');
  const json=JSON.stringify({version:1,...settings(),...graph},null,2);
  a.href=URL.createObjectURL(new Blob([json],{type:'application/json'}));
  a.download='system-design.json';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),10000);
};
function validate(data) {
  const ids=new Set();
  function check(ok) { if (!ok) throw Error('Invalid design'); }
  check(data.version===1 && Array.isArray(data.nodes) && Array.isArray(data.edges) &&
    data.nodes.length<=20 && data.edges.length<=380 && typeof data.realtime==='boolean');
  for (const key of ['brief','decisions']) check(typeof data[key]==='string' && data[key].length<=el(key).maxLength);
  for (const key of numbers) {
    const input=el(key).cloneNode();
    input.value=data[key];
    check(Number.isFinite(data[key]) && input.validity.valid && input.value);
  }
  function common({id,label},prefix) {
    check(typeof id==='string' && /^[ne][1-9]\d{0,8}$/.test(id) && id[0]===prefix && !ids.has(id));
    check(typeof label==='string' && label.trim() && label.length<=36);
    ids.add(id);
    return {id,label};
  }
  const nodes=data.nodes.map(({type,x,y,...rest})=>{
    check(typeof type==='string' && Object.hasOwn(types,type) && Number.isFinite(x) && Number.isFinite(y) &&
      x>=0 && x<=812 && y>=0 && y<=496);
    return {...common(rest,'n'),type,x,y};
  });
  const pairs=new Set();
  const edges=data.edges.map(({from,to,...rest})=>{
    check([from,to].every(id=>nodes.some(n=>n.id===id)) && from!==to && !pairs.has(from+'-'+to));
    pairs.add(from+'-'+to);
    return {...common(rest,'e'),from,to};
  });
  return {nodes,edges};
}
el('load').onclick=()=>el('upload').click();
el('upload').onchange=async e=>{
  const file=e.target.files[0];
  if (!file) return;
  e.target.value='';
  try {
    if (file.size>250000) throw Error();
    const data=JSON.parse(await file.text());
    const next=validate(data);
    if ((graph.nodes.length||el('brief').value||el('decisions').value||undo.length) &&
        !confirm('Replace the current design, notes and undo history?')) return;
    player.reset();
    graph=next;
    for (const k of ['brief','decisions',...numbers]) el(k).value=data[k];
    el('realtime').checked=data.realtime;
    serial=Math.max(0,...[...graph.nodes,...graph.edges].map(n=>Number(n.id.slice(1))));
    selected=null;
    connecting=false;
    undo.length=redo.length=0;
    draw();
  } catch {message('Cannot open this file. Choose a valid Studio design JSON.');}
};
el('present').onclick=()=>{
  const enabled=document.body.classList.toggle('present');
  selected=null;
  connecting=false;
  draw();
  el('present').textContent=enabled?'Exit presentation':'Presenter view';
  el('present').setAttribute('aria-pressed',String(enabled));
};
window.addEventListener('keydown',e=>{
  if (e.key==='Escape') {
    if(document.body.classList.contains('present')) el('present').click();
    selected=null; connecting=false; draw();
  }
});
el('print').onclick=()=>window.print();
let wasOpen;
window.onbeforeprint=()=>{
  wasOpen=el('connections').open;
  el('connections').open=true;
  for (const id of ['brief','decisions']) {
    const text=document.createElement('div');
    text.className='paper';
    text.textContent=el(id).value;
    el(id).after(text);
  }
};
window.onafterprint=()=>{
  el('connections').open=wasOpen;
  document.querySelectorAll('.paper').forEach(node=>node.remove());
};
draw();
