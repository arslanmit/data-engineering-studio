import {studio} from './session.js';
import {execute} from './duck-engine.js';

const el=id=>document.getElementById(id);
const node=(tag,text)=>Object.assign(document.createElement(tag),{textContent:text});
const sample={
  duck:'SELECT id % 3 AS team, SUM(id) AS points\nFROM range(12) AS t(id) GROUP BY team ORDER BY team',
  sql:'SELECT SUM(id) AS total FROM range(5)',
  pyspark:'spark.range(5).groupBy().sum("id").show()',
  scala:'spark.range(5).groupBy().sum("id").show()'
};
let local=false;
if(location.hostname==='127.0.0.1' && location.pathname==='/notebook.html'){
  try {local=(await (await fetch('/api/runtime')).json()).spark===true;} catch { /* static preview */ }
}
el('runtime').textContent=local?'Local runner · Spark + DuckDB':'Browser · DuckDB only';
el('scope').textContent=local?
  'Run cell and Run all use independent containers. Use Run selected together for shared state.':
  'Run DuckDB here. Spark SQL, PySpark and Scala remain editable examples until opened with the local runner. Save explicitly to keep code in this browser.';
async function post(path,language,code){
  const r=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({language,code})});
  const data=await r.json();
  if(!r.ok||data.error) throw Error([data.error||'Runner failed',data.output].filter(Boolean).join('\n'));
  return data;
}
function ready(){
  for(const cell of el('cells').children){
    const locked=!local && cell.querySelector('select').value!=='duck';
    const run=cell.querySelector('.execute');
    run.disabled=locked;
    run.textContent=locked?'Local Spark required':'▶ Run cell';
    cell.querySelector('.remove').disabled=el('cells').childElementCount===1;
  }
}
async function run(cells){
  el('cells').inert=el('session').inert=el('io-tools').inert=true;
  el('add').disabled=el('all').disabled=true;
  try {
    for(const cell of cells){
      const lang=cell.querySelector('select').value, code=cell.querySelector('textarea').value;
      const out=cell.querySelector('pre');
      if(lang!=='duck'&&!local){ out.textContent='Skipped · local Spark required';continue; }
      out.textContent='Running '+lang+'…';
      try {
        if(lang==='duck'){
          const {columns,rows,elapsedMs}=await execute('',code);
          out.textContent='DuckDB · '+elapsedMs.toFixed(1)+' ms\n'+[columns,...rows].map(r=>r.join('    ')).join('\n');
        } else {
          const data=await post('cell',lang,code);
          out.textContent='Spark · '+lang+'\n'+data.output;
        }
      } catch(error){out.textContent='Stopped · '+error.message;break;}
    }
  } finally {
    el('cells').inert=el('session').inert=el('io-tools').inert=false;
    el('add').disabled=el('all').disabled=false;
  }
}
function add(lang){
  const cell=el('cell').content.firstElementChild.cloneNode(true);
  const select=cell.querySelector('select'), editor=cell.querySelector('textarea');
  const drafts={...sample};
  select.value=lang;
  editor.value=drafts[lang];
  editor.oninput=()=>{ drafts[select.value]=editor.value;cell.querySelector('pre').textContent=''; };
  select.onchange=()=>{editor.value=drafts[select.value];editor.oninput();ready();};
  cell.querySelector('.execute').onclick=()=>run([cell]);
  cell.querySelector('.remove').onclick=()=>{cell.remove();ready();};
  editor.onkeydown=e=>{
    if(e.shiftKey && e.key==='Enter'){e.preventDefault();cell.querySelector('.execute').click();}
  };
  el('cells').append(cell);
  ready();
}
Object.keys(sample).forEach(add);
studio(local,add,post);
el('add').onclick=()=>add('duck');
el('all').onclick=()=>run([...el('cells').children]);
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));

let deadline, timer, generation=0;
const mode=local?'Private DuckDB tests':'Public sample only';
el('grade').textContent=mode;
const initialPrompt=el('prompt').textContent, initialSQL=el('example').textContent, initialReason=el('reason').textContent;
const drafts={sum:el('answer').value,count:el('answer').value};
let counting=false;
el('question').onchange=()=>{
  drafts[counting?'count':'sum']=el('answer').value;
  counting=el('question').value==='count';
  el('answer').value=drafts[el('question').value];
  el('prompt').textContent=counting?'Count positive awards for each player with at least one positive award. Keep repeated awards. Return player and awards in ascending player order.':initialPrompt;
  el('example').textContent=counting?initialSQL.replace('SUM(points) AS total','COUNT(*) AS awards'):initialSQL;
  el('reason').textContent=counting?'Filter before counting. COUNT(DISTINCT points) would merge two awards of the same value.':initialReason;
  el('start').click();
};
el('start').onclick=()=>{
  generation++;
  clearInterval(timer);
  deadline=Date.now()+180000;
  el('submit').disabled=false;
  el('solution').open=false;
  el('grade').textContent=mode;
  el('start').textContent='Restart';
  function tick(){
    const seconds=Math.max(0,Math.ceil((deadline-Date.now())/1000));
    el('timer').textContent=seconds+' s';
    if(!seconds){
      clearInterval(timer);
      el('submit').disabled=true;
      el('grade').textContent='Time up. Review the solution or restart.';
    }
  }
  tick();
  timer=setInterval(tick,500);
};
el('answer').oninput=()=>{generation++;el('grade').textContent=mode;el('submit').disabled=!(deadline>Date.now());};
el('submit').onclick=async()=>{
  if(Date.now()>=deadline) return;
  const id=++generation, code=el('answer').value;
  el('submit').disabled=true;
  el('grade').textContent='Checking…';
  let msg,pass=false;
  try {
    if(local){
      const result=await post('grade',counting?'sql-count':'sql',code);
      pass=result.passed;
      msg=result.output;
    } else {
      const r=await execute('CREATE TABLE events(player INT, points INT); INSERT INTO events VALUES (1,5),(1,5),(2,-3),(3,2)',code);
      pass=counting
        ? r.columns.join(',')==='player,awards' && JSON.stringify(r.rows)==='[[1,2],[3,1]]'
        : r.columns.join(',')==='player,total' && JSON.stringify(r.rows)==='[[1,10],[3,2]]';
      msg=pass?'Public sample passed. Private checks require the local runner.':'Check aliases, positive points and row order.';
    }
  } catch(e){msg=e.message;}
  if(id!==generation||Date.now()>=deadline) return;
  el('grade').textContent=msg;
  el('submit').disabled=pass;
  if(pass){clearInterval(timer);deadline=0;}
};

const measures=[
  ['Execution · ms','elapsed_ms'],['Tasks','task_count'],
  ['Task P50 · ms','task_p50_ms'],['Task P95 · ms','task_p95_ms'],['Task P99 · ms','task_p99_ms'],
  ['Shuffle read · B','shuffle_read_bytes'],['Shuffle write · B','shuffle_write_bytes'],
  ['Peak task memory · B','peak_task_memory_bytes'],['Memory spill · B','memory_spill_bytes'],['Disk spill · B','disk_spill_bytes']
];
function show(data){
  const {baseline,optimized}=data.runs;
  const pair=[baseline,optimized];
  el('machine').textContent=data.environment+' · Spark '+data.spark+' · '+data.rows.toLocaleString('en-US')+' input rows · '+data.generated_utc+' · JVM warm-up excluded';
  el('trial').add(new Option('Median per metric',-1));
  baseline.samples.forEach((_,i)=>el('trial').add(new Option(i+1,i)));
  el('trial').onchange=()=>{
    const idx=Number(el('trial').value), t=el('comparison');
    t.replaceChildren();
    const row=t.insertRow();
    for(const label of ['Metric',...pair.map(r=>r.join_operator)]) row.append(node('th',label));
    for(const [label,key] of measures){
      const vals=pair.map(r=>idx<0
        ? r.samples.map(s=>s[key]).sort((a,b)=>a-b)[Math.floor(r.samples.length/2)]
        : r.samples[idx][key]);
      const tr=t.insertRow();
      tr.insertCell().textContent=label;
      for(const v of vals){
        const td=tr.insertCell();
        td.textContent=v.toLocaleString('en-US');
        const bar=document.createElement('i');
        bar.style.width=100*v/Math.max(1,...vals)+'%';
        td.append(bar);
      }
    }
    el('plans').textContent=pair.map(r=>r.plan+'\n'+JSON.stringify(idx<0?r.samples.map(s=>s.stages):r.samples[idx].stages,null,2)).join('\n');
  };
  el('trial').onchange();
  const d=data.delta_exercise;
  el('files').textContent='Delta '+data.delta+' · OPTIMIZE compacted '+d.files_before+' files to '+d.files_after+'. Filtered rows came from '+d.files_with_partition_filter+' file(s) ('+d.rows_with_partition_filter+' of '+d.rows+' rows). Time travel points at v0: '+d.time_travel_points+' · latest: '+d.latest_points+'.';
  for(const tx of d.transactions){
    const entry=d.history.find(v=>v.version===tx.version);
    const b=node('button','v'+tx.version+' · '+entry.operation);
    b.onclick=()=>{
      for(const tab of el('versions').children) tab.setAttribute('aria-pressed',tab===b);
      el('op').textContent=['Small files add scheduling and metadata overhead.','Compaction replaces files while preserving the rows. Removed files remain available until cleanup.','MERGE updates the matching record. Historical reads use the earlier snapshot.'][tx.version];
      el('transaction').textContent=JSON.stringify({actions:tx.actions,metrics:entry.operation_metrics,partitionFilter:d.partition_filter_plan},null,2);
    };
    el('versions').append(b);
  }
  el('versions').firstChild.click();
}
fetch('./performance.json').then(r=>r.json()).then(show).catch(()=>{el('machine').textContent='Recorded evidence unavailable.';});
