const el=id=>document.getElementById(id);
const make=(tag,text)=>Object.assign(document.createElement(tag),{textContent:text});
const fmt=n=>n.toLocaleString('en-US');
const text=(id,value)=>el(id).textContent=value;
const json=(id,value)=>text(id,JSON.stringify(value,null,2));
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));

function choices(id,items,label,choose,first=0) {
  const parent=el(id);
  parent.replaceChildren();
  items.forEach((item,i)=>{
    const button=make('button',label(item,i));
    button.onclick=()=>{
      for(const sibling of parent.children)sibling.setAttribute('aria-pressed',sibling===button);
      choose(item,i);
    };
    parent.append(button);
  });
  parent.children[first]?.click();
}
const trades={
  join:'Broadcast a small dimension to avoid shuffling the larger table. Check its size against executor memory first.',
  salting:'Split a hot key across buckets and combine partial results. Compare the longest task against the extra work.',
  aqe:'Adaptive execution uses runtime statistics to change the plan. Inspect the final operators before attributing any timing difference to skew splitting.',
  cache:'Materialization consumes time and memory. Compare reuse under the measured conditions before choosing to persist data.',
  repartition:'Repartition redistributes rows with an exchange. Coalesce can reduce partitions without a full shuffle but may retain imbalance.',
  pruning:'Look for partition filters in the scan. Reading fewer files can save work before any aggregation.'
};
const metrics=[
  ['Action (ms)','elapsed_ms'],['Task GC sum (ms)','gc_ms'],['Tasks','task_count'],['P50 (ms)','task_p50_ms'],['P95 (ms)','task_p95_ms'],
  ['P99 (ms)','task_p99_ms'],['Shuffle read (B)','shuffle_read_bytes'],['Shuffle write (B)','shuffle_write_bytes'],
  ['Peak task memory (B)','peak_task_memory_bytes'],['Memory spill (B)','memory_spill_bytes'],['Disk spill (B)','disk_spill_bytes']
];
function trace(stage){
  const tasks=stage.tasks;
  const max=Math.max(...tasks.map(t=>t.duration_ms));
  text('stage','Stage '+stage.id+' · parents '+(stage.parent_ids.join(', ')||'none')+' · '+tasks.length+' tasks · longest in amber');
  choices('tasks',tasks,()=>'',t=>{
    text('details','Task '+t.id+' · executor '+t.executor+' · partition '+t.partition+' · GC '+t.gc_ms+' ms · peak '+fmt(t.peak_task_memory_bytes)+' B · shuffle read / write '+fmt(t.shuffle_read_bytes)+' / '+fmt(t.shuffle_write_bytes)+' B · memory / disk spill '+fmt(t.memory_spill_bytes)+' / '+fmt(t.disk_spill_bytes)+' B');
  },tasks.findIndex(t=>t.duration_ms===max));
  tasks.forEach((t,i)=>{
    const b=el('tasks').children[i], line=make('i','');
    line.style.width=100*t.duration_ms/Math.max(max,1)+'%';
    if(t.duration_ms===max)b.className='slow';
    b.append(make('span','Task '+t.id),line,make('span',t.duration_ms+' ms'));
  });
}
let snapshot;
function compare(exp){
  text('title',exp.title);
  const median=r=>r.samples.map(s=>s.elapsed_ms).sort((a,b)=>a-b)[1];
  text('trade',trades[exp.id]+' Median of three runs after warm-up: '+median(exp.baseline)+' ms → '+median(exp.optimized)+' ms.');
  text('parity',exp.parity===true?'Results matched':'Check parity evidence');
  const pair=[exp.baseline,exp.optimized];
  el('run').replaceChildren(...pair[0].samples.map((_,i)=>new Option('Run '+(i+1),i)));
  function draw(){
    const idx=Number(el('run').value), table=el('comparison');
    table.replaceChildren();
    const head=table.insertRow();
    for(const label of ['Metric',...pair.map(r=>r.label)]) head.append(make('th',label));
    const fields=exp.id==='pruning'?[...metrics,['Scan files','scan_files']]:metrics;
    for(const [label,key] of fields){
      const row=table.insertRow();
      row.insertCell().textContent=label;
      for(const r of pair)row.insertCell().textContent=fmt(r.samples[idx][key]);
    }
    const run=exp[el('side').value], sample=run.samples[idx];
    text('jobs',run.label+' · Job IDs '+sample.job_ids.join(', ')+' · select a stage and a task');
    const showStages=stages=>choices('stages',stages,s=>'Stage '+s.id,trace);
    choices('joblist',[null,...sample.job_ids],id=>id===null?'All jobs':'Job '+id,id=>{
      const job=snapshot.jobs.find(j=>j.jobId===id);
      const stages=job?sample.stages.filter(s=>job.stageIds.includes(s.id)):sample.stages;
      text('jobinfo',job?job.status+' · '+job.numTasks+' tasks · '+stages.length+' measured stages':'Select a job to restrict the stage list.');
      if(!stages.length){
        for(const key of ['stages','tasks','details','stage'])el(key).replaceChildren();
      } else showStages(stages);
    });
    text('plan',run.plan);
  }
  el('run').onchange=el('side').onchange=draw;
  draw();
}
fetch('./execution.json').then(r=>r.json()).then(data=>{
  text('machine','Recorded Spark '+data.spark+' · '+data.environment+' · '+fmt(data.workload.rows)+' synthetic rows · '+data.generated_utc);
  snapshot=data.ui;
  const executor=snapshot.executors[0];
  text('executor','Executor '+executor.id+' · '+executor.totalCores+' cores · '+executor.completedTasks+' tasks across the application · '+executor.totalGCTime+' ms GC · '+fmt(executor.memoryUsed)+' B storage memory at capture');
  json('ui',data.ui);
  choices('experiments',data.experiments,e=>e.id,compare);
}).catch(()=>text('machine','Execution evidence unavailable.'));
fetch('./incidents.json').then(r=>r.json()).then(data=>{
  text('origin','Isolated Spark '+data.spark+' · controlled faults · '+data.generated_utc);
  choices('cases',data.cases,c=>c.title,c=>{
    text('case',c.title+' · '+c.status+' · '+(c.captured_utc||data.generated_utc).slice(0,10));
    el('steps').replaceChildren();
    for(const k of ['trigger','observed','recovery']){
      const li=make('li','');
      li.append(make('strong',k.toUpperCase()),c[k]);
      el('steps').append(li);
    }
    json('facts',c.metrics);
  });
}).catch(()=>text('origin','Incident evidence unavailable.'));
