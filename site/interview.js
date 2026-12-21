import {bank} from './interview-bank.js';
import {challenges,assess} from './interview-code.js';
import {mountVoice,clearAudio} from './interview-voice.js';
import {evaluate,follow,missing,priorities,summary} from './interview-review.js';

const el=id=>document.getElementById(id);
const node=(tag,text='')=>Object.assign(document.createElement(tag),{textContent:text});
const txt=(id,value)=>el(id).textContent=value;
const levels=['Junior','Mid-level','Senior','Advanced'];
const labs={
 Scala:'delivery',Terraform:'delivery','CI/CD':'delivery',Python:'notebook',SQL:'analytics',Spark:'execution',
 Kafka:'streaming',Airflow:'technical',Databricks:'lakehouse',Snowflake:'architecture',
 'Data Modeling':'modeling','System Design':'whiteboard','Data Reliability':'reliability'
};
const extra={'Release simulator':'delivery','SQL & dbt':'analytics','Learning academy':'learn','Portfolio map':'atlas','System design':'architecture','Execution notebook':'notebook','Lakehouse':'lakehouse','Technical diagrams':'technical','Failure engineering':'resilience','Operations':'operations','Streaming':'streaming','Spark UI explorer':'execution','Data missions':'missions','Flow simulator':'simulator','Whiteboard':'whiteboard','Gaming events':'index','Modeling':'modeling','Recovery':'reliability'};
function link(label,path){
  const a=node('a',label+' ↗');
  a.href='./'+path+'.html';a.target='_blank';a.rel='noopener';
  return a;
}
for(const [name,path] of Object.entries(extra))el('library').append(link(name,path));
const primary=['Scala','Terraform','CI/CD'];
const storage='studio-interviews-v1';
let history=[],session,index,clock,minutes=30,review,voice,playback=[],local=false;
try {history=JSON.parse(localStorage.getItem(storage)||'[]');if(!Array.isArray(history)) history=[];}
catch{txt('warning','Browser history unavailable. Download reports before leaving.');}
if(location.hostname==='127.0.0.1' && location.pathname==='/interview.html'){
  try{const r=await fetch('/api/runtime');if(r.ok)local=typeof (await r.json()).spark==='boolean';}catch{}
}
txt('runtime',local?'Local runner · private practice':'Public practice · browser SQL');
const options=[];
for(const topic of Object.keys(bank)){
  const label=node('label'), input=node('input');
  input.type='checkbox';input.value=topic;input.checked=true;
  input.onchange=schedule;
  label.append(input,' '+topic);el('topics').append(label);options.push(input);
}
function selected(){
  return options.filter(c=>c.checked&&!c.disabled).map(c=>c.value);
}
function schedule(){
  const code=el('format').value==='code';
  for(const c of options)c.disabled=code&&!challenges[c.value];
  const count=selected().length;
  el('start').disabled=!count;
  txt('schedule',count?count+' topics · about '+Math.floor(minutes*60/count)+' seconds each. One shared timer. '+(code?'Code tasks are fixed, discussion depth follows your level.':'Adjust topics for deeper answers.'):'Select at least one available topic.');
}
function chooseTime(value){
  minutes=value;
  const limit={15:3,30:5,45:7,60:9,90:13}[value];
  options.forEach((c,i)=>c.checked=i<limit);
  for(const b of el('times').children)b.setAttribute('aria-pressed',b.value===String(value));
  schedule();
}
for(const m of [15,30,45,60,90]){
  const b=node('button',m+' min');b.value=m;b.onclick=()=>chooseTime(m);el('times').append(b);
}
chooseTime(30);
el('focus').onclick=()=>{options.forEach(c=>c.checked=primary.includes(c.value));schedule();};
el('every').onclick=()=>{options.forEach(c=>c.checked=true);schedule();};
el('format').onchange=schedule;
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));
const current=()=>session.questions[index];
const active=()=>session&&Date.now()<session.end;
const key=(s,i)=>s.id+'-'+i;
function cleanup(){
  voice?.();voice=null;
  playback.forEach(stop=>stop());playback=[];
}
function view(page){
  for(const name of ['setup','interview','report'])el(name).hidden=name!==page;
  el('history').hidden=page==='interview';
  window.scrollTo(0,0);
}
el('start').onclick=()=>{
  const level=el('level').selectedIndex;
  const start=Date.now();
  session={id:crypto.randomUUID(),level:levels[level],minutes,start,end:start+minutes*60000,
    questions:selected().map(topic=>{
      const coding=el('format').value!=='talk' && !!challenges[topic];
      return {...bank[topic][level],topic,coding,answer:'',response:'',probe:'',code:coding?challenges[topic].starter:'',result:null};
    })};
  index=0;
  view('interview');show();tick();clock=setInterval(tick,500);
};
function tick(){
  if(!session)return;
  const left=Math.ceil((session.end-Date.now())/1000);
  if(left<=0){finish('Time expired');return;}
  txt('clock',String(Math.floor(left/60)).padStart(2,'0')+':'+String(left%60).padStart(2,'0'));
  el('progress').value=100*(1-left/(minutes*60));
}
document.addEventListener('visibilitychange',tick);
function show(){
  cleanup();
  const q=current(), count=session.questions.length;
  txt('position','Question '+(index+1)+' of '+count+' · '+session.level);
  txt('badge',q.topic+' / '+(q.coding?'LIVE CODING + DISCUSSION':q.topic==='System Design'?'WHITEBOARD':'TECHNICAL DISCUSSION'));
  txt('prompt',q.prompt);
  el('coding').hidden=!q.coding;
  if(q.coding){
    const task=challenges[q.topic];
    txt('instructions',task.prompt);txt('language',task.language);
    el('code').value=q.code;
    showCheck(q);
  }
  el('answer').value=q.answer;
  el('response').value=q.response;
  el('follow').hidden=!q.probe;txt('followText',q.probe);
  el('back').disabled=index===0;
  txt('next',index===count-1?'Finish & review':'Next →');
  el('panel').hidden=true;
  el('external').href='./'+labs[q.topic]+'.html';
  el('voice').replaceChildren();
  voice=mountVoice(el('voice'),key(session,index));
  if(q.topic==='System Design')open('whiteboard');
  window.scrollTo(0,0);
}
function open(name){
  let frame=el('frames').querySelector('[data-lab="'+name+'"]');
  if(!frame){
    frame=node('iframe');frame.src='./'+name+'.html';frame.title=name+' workspace';frame.dataset.lab=name;
    el('frames').append(frame);
  }
  for(const f of el('frames').children)f.hidden=f!==frame;
  el('panel').hidden=false;
}
el('openLab').onclick=()=>open(labs[current().topic]);
el('draw').onclick=()=>open('whiteboard');
el('hideLab').onclick=()=>el('panel').hidden=true;
for(const id of ['answer','response','code']){
  el(id).oninput=()=>{
    if(!active()){tick();return;}
    const q=current();q[id]=el(id).value;
    if(id==='code'){q.result=null;q.attempt=null;showCheck(q);}
  };
}
function showCheck(q){
  el('execute').disabled=!!q.attempt||(!local&&q.topic!=='SQL');
  txt('kind',q.attempt?'Checking…':q.result?.kind||(el('execute').disabled?'Local runner required':'Not run'));
  txt('output',q.result?.output||'');
}
el('execute').onclick=async()=>{
  if(!active())return;
  const q=current(),id=crypto.randomUUID();
  q.attempt=id; q.result=null;showCheck(q);
  let result;
  try{result=await assess(q.topic,q.code,local);}
  catch(e){result={kind:'Not verified',output:e.message,passed:null};}
  if(!active()||q.attempt!==id)return;
  q.result=result;q.attempt=null;
  if(q===current())showCheck(q);
};
el('probe').onclick=()=>{
  if(!active())return;
  const q=current();
  if(q.response.trim()&&!confirm('Replace this follow-up and clear its response?'))return;
  q.probe=follow(q);q.response=el('response').value='';
  txt('followText',q.probe);el('follow').hidden=false;el('response').focus();
};
el('back').onclick=()=>{if(active()&&index>0){index--;show();}};
el('next').onclick=()=>{
  if(!active()){tick();return;}
  if(index+1===session.questions.length){finish('Round submitted');return;}
  index++;show();
};
el('finish').onclick=()=>{if(confirm('End this round and review all answers?'))finish('Finished early');};
function store(){
  try{localStorage.setItem(storage,JSON.stringify(history));}
  catch{txt('warning','History could not be saved. Download your report now.');}
}
function finish(reason){
  clearInterval(clock);
  cleanup();
  const s=session;session=null;
  s.reason=reason;s.finished=Math.min(Date.now(),s.end);
  for(const q of s.questions){
    if(q.attempt)q.result={kind:'Unverified',output:'Pending at submission.',passed:null};
    delete q.attempt;
  }
  history.unshift(s);store();trend();report(s);
}
function line(target,title,body){
  const p=node('p');p.append(node('strong',title+' · '),body);target.append(p);
}
const date=s=>new Date(s.start).toLocaleString('en-GB');
const checks=s=>s.questions.filter(q=>typeof q.result?.passed==='boolean');
const totals=s=>!checks(s).length?'No completed checks':checks(s).filter(q=>q.result.passed).length+' / '+checks(s).length+' checked tasks passed';
function trend(){
  el('trend').replaceChildren();
  if(!history.length)txt('trend','Your finished rounds will appear here.');
  for(const s of history){
    const row=node('div');row.className='row';
    const b=node('button',date(s)+' · '+s.minutes+' min · '+s.level);
    b.onclick=()=>report(s);
    row.append(b,totals(s)+' · term coverage '+pct(summary(s)['Technical accuracy']));
    el('trend').append(row);
  }
}
function pct(score){return score===null?'N/A':score+'%';}
function report(s){
  cleanup();review=s;view('report');
  const root=el('results');root.replaceChildren();
  const part=name=>{const box=node('section');box.append(node('h2',name));root.append(box);return box;};
  const actual=part('01 / Execution evidence');
  line(actual,date(s),s.reason+' · '+s.level+' · '+Math.ceil((s.finished-s.start)/1000)+' seconds');
  line(actual,totals(s),s.questions.filter(q=>q.answer.trim()).length+' / '+s.questions.length+' written explanations');
  actual.append(node('p','Unrun and unavailable checks are excluded. A public sample pass covers only the visible fixture.'));
  for(const q of s.questions.filter(q=>q.coding))line(actual,q.topic,(q.result?.kind||'Not run')+' · '+(q.result?.passed===true?'Pass':q.result?.passed===false?'Fail':'Unverified'));
  const metrics=part('02 / Estimated discussion signals');
  metrics.append(node('p','Practice estimates only. Technical accuracy is estimated by model-answer term overlap. Other signals count two groups of writing cues per answer. Code quality uses coding explanations only. Blank answers are excluded. Audio and diagrams are not graded. No hiring prediction.'));
  const grid=node('div');grid.className='scores';
  for(const [name,score] of Object.entries(summary(s))){
    const cell=node('div',name);
    cell.append(node('h2',pct(score)));
    grid.append(cell);
  }
  metrics.append(grid);
  const plan=part('03 / Daily practice plan');
  const topics=priorities(s);
  for(let i=0;i<7;i++){
    const q=topics[i%topics.length];
    const row=node('p');
    row.append(node('strong','Day '+(i+1)+' · '),link(q.topic,labs[q.topic]),' · 20 min · ',
      ['Reproduce the failure or explain the first assumption.','Compare two designs and name the cost.','Repeat without notes and record a 90-second answer.'][Math.floor(i/topics.length)%3],
      ' Review '+(missing(q).join(', ')||q.keys[0])+'.');
    plan.append(row);
  }
  const details=part('04 / Answers and alternatives');
  s.questions.forEach((q,i)=>{
    const d=node('details');d.append(node('summary',q.topic+' · '+q.prompt));
    line(d,'Your explanation',q.answer||'No written answer');
    if(q.probe)line(d,q.probe,q.response||'No response');
    const audio=node('div');d.append(audio);playback.push(mountVoice(audio,key(s,i),true));
    if(q.coding){
      line(d,'Task',challenges[q.topic].prompt);
      d.append(node('pre',q.code),node('pre',q.result?.output||'No verified output'));
      if(q.result?.passed===false)line(d,'Debugging checkpoint',{
        Scala:'Two awards of 8 for one player must yield 16. Distinct rows can lose a valid award. Exclude zero before grouping.',
        SQL:'SUM(DISTINCT points) collapses equal awards. Test two eights and a zero-only player separately.',
        Terraform:'Check staging at (2, 25), then lower one input at a time. A loose threshold can promote an incomplete manifest.',
        'CI/CD':'Try a green PR and a main push with a wrong digest. Neither should promote. A branch match alone cannot prove artifact identity.',
        Python:'Replay an ID with a changed value. A set of pairs retains both values and sorting can change first-arrival order.'
      }[q.topic]);
      line(d,'Reference implementation',challenges[q.topic].solution);
      line(d,'Alternative',challenges[q.topic].alternative);
    }
    line(d,'Terms to revisit',missing(q).join(', ')||'All anchor terms appeared. Check your reasoning against the example.');
    line(d,'Writing cues',Object.entries(evaluate(q).signals).map(([k,v])=>k+' ('+v.join(', ')+')').join(' · '));
    line(d,'Model answer',q.solution);line(d,'Alternative approach',q.alternative);
    details.append(d);
  });
}
el('again').onclick=()=>{cleanup();el('frames').replaceChildren();view('setup');};
el('download').onclick=()=>{
  const a=node('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify({...review,estimates:summary(review),report:el('results').textContent},null,2)],{type:'application/json'}));
  a.download='interview-'+review.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
};
el('print').onclick=()=>{
  const ds=[...el('results').querySelectorAll('details')],closed=ds.filter(d=>!d.open);
  ds.forEach(d=>d.open=true);window.print();closed.forEach(d=>d.open=false);
};
el('clear').onclick=async()=>{
  if(!confirm('Delete all interview reports and recordings on this browser?'))return;
  try{await clearAudio();}catch{txt('warning','Could not clear recording storage. Clear site data to remove audio.');}
  history=[];store();trend();cleanup();el('results').replaceChildren();view('setup');
};
trend();
