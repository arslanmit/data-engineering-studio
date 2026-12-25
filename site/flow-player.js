import {createFlow, capacity, scaleTop} from './flow-model.js';

const el = id => document.getElementById(id);
const fmt = n => n.toLocaleString('en-US',{maximumFractionDigits:1});
const interval = () => Number(el('rate').value);
const text = (tag,value) => {
  const n = document.createElement(tag);
  n.textContent = value;
  return n;
};

export function createPlayer(canvas, read) {
  let signature, model, timer, failed, snapshot, targets=[], limits={}, previous='';
  const history=[];
  let highest=0;
  const target = () => targets.find(n=>n.id===el('target').value);
  const announce = value => { el('outcome').textContent=value; };
  function log(value) {
    const list=el('incidents');
    list.prepend(text('li',(snapshot?.time || 0)+' s · '+value));
    if (list.children.length>40) list.lastChild.remove();
  }
  function buttons() {
    el('run').textContent=timer?'Pause':snapshot?'Resume':'Run simulation';
    el('tick').disabled=Boolean(timer);
    el('fail').disabled=Boolean(failed) || !target();
    el('recover').disabled=!failed;
    el('recover').textContent=failed?'Recover '+targets.find(n=>n.id===failed)?.label:'Recover';
  }
  function pause() {
    clearInterval(timer);
    timer=null;
    canvas.paint(snapshot||null,0);
    buttons();
  }
  function reset() {
    failed=null;
    model=null;
    snapshot=null;
    previous='';
    history.length=0;
    highest=0;
    el('traceTop').textContent='';
    pause();
    el('time').textContent='0 s';
    for (const id of ['trace','stats','incidents']) el(id).replaceChildren();
    announce(targets.length?'Choose a component to tune or fail. Run uses your directed data paths.':'Draw a path from an event source or try a sample.');
  }
  function select() {
    if (target()) el('limit').value=limits[target().id] ?? capacity(target().type);
    buttons();
  }
  function sync(selected) {
    const state=read();
    const key=JSON.stringify([state.nodes.map(n=>[n.id,n.type]),state.edges.map(e=>[e.id,e.from,e.to]),
      state.dau,state.events,state.peak,state.bytes,state.days,state.realtime]);
    const changed=key!==signature;
    const prior=el('target').value;
    targets=state.nodes.filter(n=>!['airflow','terraform'].includes(n.type));
    el('deltaSample').hidden=el('sample').hidden=!!state.nodes.length;
    el('tune').hidden=!targets.length;
    el('target').replaceChildren(...targets.map(n=>new Option(n.label+' · '+n.id,n.id)));
    const chosen=targets.find(n=>n.id===selected)||targets.find(n=>n.id===prior)||targets[0];
    if (chosen) el('target').value=chosen.id;
    if (changed) {
      signature=key;
      limits=Object.fromEntries(Object.entries(limits).filter(([id])=>targets.some(n=>n.id===id)));
      reset();
    }
    select();
  }
  function ready() {
    if (model) return true;
    try {
      if (['dau','events','peak','bytes','days'].some(id=>!el(id).value||!el(id).validity.valid))
        throw Error('Correct the workload values before running.');
      model=createFlow(read());
      return true;
    } catch(error) { announce(error.message); return false; }
  }
  function step() {
    if (!ready()) return false;
    try {
      snapshot=model.tick({load:Number(el('loadFactor').value),failed,capacities:limits});
    } catch(error) { pause(); announce(error.message); return false; }
    canvas.paint(snapshot,interval()*.9);
    const rows=[], warnings=[];
    let backlog=0;
    for (const n of targets) {
      const data=snapshot.nodes[n.id];
      backlog+=data.queue;
      if (['bottleneck','failed','recovering'].includes(data.status)) warnings.push(n.label+' '+data.status);
      const row=document.createElement('tr');
      for (const value of [n.label+' · '+n.id,data.status,data.incoming,data.processed,data.queue,data.capacity])
        row.append(text('td',typeof value==='number'?fmt(value):value));
      rows.push(row);
    }
    el('stats').replaceChildren(...rows);
    el('time').textContent=snapshot.time+' s';
    const status=warnings.join(' · ') || (Number(el('loadFactor').value)?'No growing queues':'Input stopped');
    if (previous!==status) log(status);
    previous=status;
    announce(status+' · '+fmt(backlog)+' queued');
    history.push(backlog);
    if (history.length>30) history.shift();
    highest=Math.max(highest,backlog);
    const top=scaleTop(highest);
    el('traceTop').textContent='0 to '+fmt(top);
    el('trace').replaceChildren(...history.map((value,index)=>{
      const bar=document.createElement('i');
      bar.style.height=Math.max(2,44*value/top)+'px';
      bar.title=(snapshot.time-history.length+index+1)+' s · '+fmt(value)+' queued';
      return bar;
    }));
    buttons();
    return true;
  }
  function schedule() {
    clearInterval(timer);
    timer=setInterval(step,interval());
    buttons();
  }
  el('run').onclick=()=>{if(timer) pause(); else if(step()) schedule();};
  el('tick').onclick=step;
  el('rate').onchange=()=>{if(timer) schedule();};
  el('target').onchange=select;
  el('stop').onclick=()=>{
    limits={};
    el('loadFactor').value='1';
    reset();
    select();
  };
  el('apply').onclick=()=>{
    if (!target() || !el('limit').reportValidity()) return;
    const n=target();
    limits[n.id]=Number(el('limit').value);
    log(n.label+' limit set to '+fmt(limits[n.id])+'/s');
    if (!timer) announce('Limit updated. Run or step to see its effect.');
  };
  el('loadFactor').onchange=()=>log('Peak load set to '+el('loadFactor').value+'×');
  el('fail').onclick=()=>{
    if (!target() || !ready()) return;
    failed=target().id;
    step();
  };
  el('recover').onclick=()=>{
    if (!failed) return;
    log('Restored '+targets.find(n=>n.id===failed).label);
    failed=null;
    step();
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden && timer) pause();});
  return {sync,reset:()=>{limits={};el('loadFactor').value='1';reset();}};
}
