const el=id=>document.getElementById(id);
const local=location.hostname==='127.0.0.1' && location.pathname==='/delivery.html';
const set=(id,text)=>el(id).textContent=text;
const tf=env=>'environment = "'+env+'"\nmin_players = 2\nmin_points = 25';
const gate=JSON.stringify({trigger:'push',branch:'main',requireChecks:true,verifyDigest:true},null,2);
const examples={
  scala:[
    `case class Award(id: String, points: Int)
val events = List(Award("r1", 8), Award("r2", 8),
                  Award("r3", 9), Award("r1", 8))
val unique = events.distinctBy(_.id)
println(unique.map(_.points).sum)`,
    `import scala.util.Try
def parse(raw: Option[String]): Either[String,Int] =
  raw match {
    case None => Left("missing award")
    case Some(s) => Try(s.toInt).toEither
      .left.map(_ => "invalid number")
      .filterOrElse(_ > 0, "non-positive")
  }
List(Some("8"), None, Some("x"), Some("-1"))
  .map(parse).foreach(println)`,
    `import scala.concurrent.{Future,Await}
import scala.concurrent.ExecutionContext.Implicits.global
import scala.concurrent.duration._
val ds = Seq(("A",8), ("A",8), ("B",9)).toDS()
val df = ds.toDF("player","points")
val totals = Future {
  df.groupBy("player").sum("points")
    .orderBy("player").collect().toList
}
println(Await.result(totals, 45.seconds))`
  ],
  tf:[tf('development'),tf('staging'),tf('staging').replace('25','26')],
  ci:[gate,gate.replace('push','pull_request'),gate.replace('true','false')]
};
const lessons={
  scala:['Model an award as a case class. Deduplicate by stable event ID, then map and sum. Equal point values can represent separate events.',
    'Pattern matching separates missing input from malformed numbers. Try captures conversion failures. Either keeps the error reason available to the caller.',
    'A Dataset carries typed tuples. A DataFrame uses named columns. A Future schedules the Spark action asynchronously. Await is bounded at the notebook boundary.'],
  tf:['The root module reads a Scala report. Variables select a target and minimum acceptable totals. The child module returns a manifest output.',
    'A state lineage identifies an independent history. Delete only the temporary staging manifest and inspect the next refresh. Development must keep its own resources.',
    'Try a 26-point threshold. The lifecycle precondition must reject 25 points. Review the saved plan before applying a correction.'],
  ci:['A pull request validates changes. Only a push to main with passing checks and the approved candidate can pass this practice policy.',
    'An artifact digest identifies exact bytes. Changing the candidate after approval must block promotion. Try changing the event type.',
    'Review missing gates. If health checks fail after promotion, restore the previous manifest and verify its bytes. Reconcile state before retrying.']
};
const captions={scala:'Scala 2.13 · Spark cell',tf:'HCL · terraform.tfvars',ci:'Release policy · JSON'};
const actions={scala:'Run Scala',tf:'Plan with Terraform',ci:'Check policy'};
const scope={
 scala:'The local editor runs Spark in a disposable container. The separate release project below uses Scala 3 with ScalaTest and ScalaCheck. Its tests also reject conflicting IDs.',
 tf:'Only the three literal inputs below reach a fixed module. Plan runs locally against a sample. Apply, drift and destroy are recorded CLI steps.',
 ci:'This editor evaluates a practice policy. The GitHub workflow is shown in Source. No branch, environment or approval changes are made.'};
set('runtime',local?'Loopback · local tools':'Pages · examples and simulation');
let mode='scala',revision=0;
const drafts={};
const key=()=>mode+el('level').selectedIndex;
function forecast(){
  const players=Number(el('players').value),points=Number(el('points').value);
  set('forecast','Design preview · '+el('env').value+' · '+(players<=2 && points<=25?'sample meets thresholds':'sample would be blocked')+'. Generate HCL to update the editor.');
}
for(const id of ['players','points','env'])el(id).oninput=forecast;
function dirty(){
  revision++;
  drafts[key()]=el('code').value;
  set('result',local?'Ready.':'Open the local runner to execute. Editing and the pipeline simulation work here.');
  el('execute').disabled=!local;
}
function render(){
  const i=el('level').selectedIndex;
  for(const b of el('tracks').children)b.setAttribute('aria-pressed',b.dataset.mode===mode);
  set('topic',['Process events','Design a manifest','Inspect release rules'][['scala','tf','ci'].indexOf(mode)]);
  set('lesson',lessons[mode][i]);
  set('why',scope[mode]);
  set('caption',captions[mode]);
  el('infra').hidden=el('architecture').hidden=mode!=='tf';
  el('code').value=drafts[key()]??examples[mode][i];
  if(mode==='tf'){
    el('env').value=el('code').value.includes('staging')?'staging':'development';
    el('players').value=el('code').value.match(/min_players\s*=\s*(\d+)/)?.[1]||2;
    el('points').value=el('code').value.match(/min_points\s*=\s*(\d+)/)?.[1]||25;
  }
  forecast();
  set('execute',actions[mode]);
  dirty();
}
for(const b of el('tracks').children)b.onclick=()=>{mode=b.dataset.mode;render();};
el('goTf').onclick=()=>el('tracks').children[1].click();
el('goScala').onclick=()=>el('tracks').children[0].click();
el('generate').onclick=()=>{
  if(!el('players').reportValidity()||!el('points').reportValidity()) return;
  el('code').value='environment = "'+el('env').value+'"\nmin_players = '+el('players').value+'\nmin_points = '+el('points').value;
  dirty();
};
el('level').onchange=render;
el('resetCode').onclick=()=>{delete drafts[key()];render();};
el('code').oninput=dirty;
render();
async function send(path,language,code){
  const res=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({language,code})});
  const data=await res.json();
  if(!res.ok||data.error)throw Error([data.error||'Runner failed',data.output].filter(Boolean).join('\n'));
  return data;
}
el('execute').onclick=async()=>{
  const token=++revision;
  el('execute').disabled=true;
  set('result','Running locally…');
  try{
    const data=await send(mode==='scala'?'cell':'delivery',{scala:'scala',tf:'plan',ci:'gate'}[mode],el('code').value);
    if(token===revision)set('result',data.output);
  }catch(e){if(token===revision)set('result',e.message);}
  finally{if(token===revision)el('execute').disabled=false;}
};
function steps(id,out,values){
  for(const [name,detail] of Object.entries(values)){
    const b=document.createElement('button');
    b.textContent=name;
    b.onclick=()=>{
      for(const other of el(id).children)other.setAttribute('aria-pressed',other===b);
      set(out,detail);
    };
    el(id).append(b);
  }
  el(id).firstChild.click();
}
steps('path','explanation',{
 'Scala JSON':'Input contract: two players and 25 points after deduplication.',
 'Root variables':'The root reads JSON and passes the report and minimum thresholds into module.release.',
 'Child module':'The module builds a manifest and checks the player and point thresholds before creating local_file.manifest.',
 'Output':'The manifest output returns the environment, player count and total points.'
});
const answerScala=`import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.functions._
def awards(events: DataFrame): DataFrame =
  events.filter(col("points") > 0)
    .groupBy("player")
    .agg(sum("points").as("total"))
    .orderBy("player")`;
const questions={
 scala:['The input has already been deduplicated by event ID. Fix awards(events) to sum all positive points by player. Return player and total ordered by player, omitting players without positive points.',answerScala.replace('events.filter','events.distinct().filter').replace('> 0','>= 0'),answerScala,'Can two awards have the same value?','Drop the extra distinct and filter strictly positive awards before grouping.'],
 thresholds:['Protect staging. Accept exactly the reports with at least two players and at least 25 points.',tf('development').replace('25','24'),tf('staging'),'Check the target and both boundary values.','A lower threshold admits an incomplete report. A higher one rejects a valid release.'],
 gate:['Repair the JSON policy. Require a push to main, successful checks and a digest matching the approved artifact.',gate.replace('push','pull_request').replaceAll('true','false'),gate,'Consider a replacement artifact after review.','A branch match alone cannot prove that the reviewed bytes passed their checks.']
};
let until=0,timer,attempt=0;
function choose(){
  attempt++;
  clearInterval(timer);
  until=0;
  const [question,broken,solution,hint,reason]=questions[el('problem').value];
  for(const [id,text] of Object.entries({question,solution,hint,reason}))set(id,text);
  el('answer').value=broken;
  el('submit').disabled=true;
  el('help').open=el('reveal').open=false;
  set('timer','5 min');
  set('verdict',local?'Start the timer to submit.':'Practice mode. Private cases are evaluated locally.');
}
el('problem').onchange=choose;
choose();
el('start').onclick=()=>{
  attempt++;
  clearInterval(timer);
  until=Date.now()+300000;
  el('help').open=el('reveal').open=false;
  el('submit').disabled=!local;
  set('verdict',local?'Edit and submit before time expires.':'Self-check with the solution or use the local runner.');
  function tick(){
    const left=Math.ceil((until-Date.now())/1000);
    set('timer',left>0?left+' s':'Time up');
    if(left<=0){clearInterval(timer);el('submit').disabled=true;}
  }
  tick();timer=setInterval(tick,500);
};
el('answer').oninput=()=>{attempt++;el('submit').disabled=!local||Date.now()>=until;set('verdict','Edited · ungraded');};
el('submit').onclick=async()=>{
  if(Date.now()>=until)return;
  const id=++attempt, lang=el('problem').value;
  el('submit').disabled=true;
  set('verdict','Checking…');
  try{
    const r=await send(lang==='scala'?'grade':'delivery',lang,el('answer').value);
    if(id!==attempt)return;
    set('verdict',r.output);
    if(r.passed){clearInterval(timer);until=0;set('timer','Passed');}
  }catch(e){if(id===attempt)set('verdict',e.message);}
  finally{if(id===attempt)el('submit').disabled=Date.now()>=until;}
};
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));
fetch('./delivery.json').then(r=>r.json()).then(({sources,evidence})=>{
  const tf=evidence.terraform;
  steps('states','state',{
    Plan:'Recorded CLI · Terraform '+tf.terraform+' · initial detailed exit '+tf.initial_plan_exit+' (changes).',
    Apply:'Applied the saved plan in separate temporary development and staging roots. Next plan exit '+tf.unchanged_plan_exit+'.',
    Drift:'Detected '+tf.drift+' · refresh-only exit '+tf.drift_plan_exit+'.',
    Repair:'Manifest restored: '+tf.recovered+'. Stricter quality gate exit '+tf.quality_gate_exit+'.',
    Destroy:'Temporary resources removed and state checked: '+tf.destroyed+'.'
  });
  const files={'Local verification record':JSON.stringify(evidence,null,2),...sources};
  for(const name of Object.keys(files))el('source').add(new Option(name,name));
  el('source').onchange=()=>set('listing',files[el('source').value]);
  el('source').onchange();
}).catch(()=>set('listing','Verification record unavailable.'));
