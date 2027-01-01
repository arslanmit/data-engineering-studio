import {ENVIRONMENTS,agenda,answers,beads,belongs,cause,command,designs,environmentName,fileOf,guessed,lesson,list,moments,notes,original,plan,points,progress,recorded,remains,report,rights,secrets,sheets,steps as judgedSteps,sum,ledger,tell as told,things,told as asked,tried,turning,verdict} from './cluster-story.js';
import {fault,glue,reason,t,write} from './lab-words.js';
import {reported} from './runner-words.js';

const el=id=>document.getElementById(id);
const make=(tag,words,name='')=>{
  const item=Object.assign(document.createElement(tag),{className:name});
  return words===undefined?item:write(item,words);
};
// The names that Kubernetes and Terraform use look the same in each language, so they are code.
const code=text=>Object.assign(document.createElement('code'),{textContent:text});
/** A long name may break only at certain places: PersistentVolumeClaim before each of its words, an account behind each colon. */
const breakable=(item,text,places)=>{
  item.replaceChildren(...text.split(places).flatMap((word,index)=>index?[document.createElement('wbr'),word]:[word]));
  return item;
};
const kindOf=kind=>breakable(document.createElement('code'),String(kind),/(?=[A-Z])/);
const tell=(id,words)=>write(el(id),words);
const NAME='rewards-cluster', LABEL='./cluster.json', DECISIONS=['slip','restart','state','rights','ledger','teardown'];
// What the tables say about each value. The lists of the form have shorter words.
const VALUES={
  state:{own_state:t('A state for each environment','Je Umgebung ein State','Her ortama ayrı state'),workspaces:t('One folder, a workspace for each','Ein Ordner, je ein Workspace','Tek klasör, ayrı çalışma alanları'),one_state:t('One state for both','Ein State für beide','İkisi için tek state')},
  rights:{none:t('The worker may do nothing','Der Worker darf nichts','İşleyicinin hiç yetkisi yok'),edit:t('The worker may do all in its room (edit)','Der Worker darf alles in seinem Raum (edit)','İşleyici odasında her şeyi yapabilir (edit)'),cluster_admin:t('The worker may do all everywhere (cluster-admin)','Der Worker darf überall alles (cluster-admin)','İşleyici her yerde her şeyi yapabilir (cluster-admin)')},
  ledger:{volume:t('Ledger on a disk','Journal auf einer Platte','Defter diskte'),empty_dir:t('Ledger in the pod','Journal im Pod','Defter pod’un içinde'),container:t('Ledger in the container','Journal im Container','Defter kapsayıcının içinde')},
  teardown:{destroy:t('With its state','Mit seinem State','Kendi state’iyle'),by_hand:t('By hand','Von Hand','Elle'),empty_state:t('With an empty state','Mit leerem State','Boş bir state’le')},
  slip:{false:t('Somebody switches','Jemand wechselt','Biri geçişi yapıyor'),true:t('Somebody forgets to switch','Jemand vergisst zu wechseln','Biri geçişi unutuyor')},
  restart:{process:t('The process stops','Der Prozess stoppt','İşlem duruyor'),pod:t('The pod goes','Der Pod geht','Pod gidiyor'),computer:t('The computer stops','Der Computer stoppt','Bilgisayar duruyor')},
};
const HEADS={state:t('The state','Der State','State'),rights:t('The rights','Die Rechte','Yetkiler'),ledger:t('The ledger','Das Journal','Defter'),teardown:t('The teardown','Der Abbau','Kaldırma')};
const ROLES={
  deployer:t('These rights fit the job and nothing else. The deployer builds, changes and removes its own environment. It cannot start a pod directly, and it cannot give rights to anybody.','Diese Rechte passen genau zur Aufgabe. Wer sie hat, baut, ändert und entfernt die eigene Umgebung, kann aber keinen Pod direkt starten und niemandem Rechte geben.','Bu yetkiler tam işe göre. Bu hesap kendi ortamını kurar, değiştirir ve siler. Doğrudan pod başlatamaz ve kimseye yetki veremez.'),
  edit:t('“edit” comes with every cluster. It may read and change almost everything in one room, also what this project does not have: pods, for example, and the programs inside them. It cannot change the rights there. Whoever gets it just in case has far more than the job needs, and nobody notices.','„edit“ bringt jeder Cluster mit. Es darf in einem Raum fast alles lesen und ändern, auch was dieses Projekt gar nicht hat: zum Beispiel Pods und die Programme darin. Die Rechte im Raum kann es nicht ändern. Wer es „zur Sicherheit“ bekommt, darf viel mehr als nötig, und niemand merkt es.','“edit” her kümede hazır gelir. Bir odadaki neredeyse her şeyi okuyup değiştirebilir, bu projede olmayanları bile: örneğin pod’ları ve içlerindeki programları. Odadaki yetkileri değiştiremez. “Ne olur ne olmaz” diye verilirse işin gerektirdiğinden çok fazlasına izin verir ve bunu kimse fark etmez.'),
  admin:t('“cluster-admin” may do everything in every room, and it may give rights to others. With it, the key of staging would open production, too. Here only the administrator of the platform has so much power.','„cluster-admin“ darf alles in jedem Raum und kann anderen Rechte geben. Damit würde der Schlüssel von Staging auch die Produktion öffnen. Hier hat nur der Administrator der Plattform so viel Macht.','“cluster-admin” her odada her şeyi yapabilir ve başkalarına yetki verebilir. Böyle bir yetkiyle staging anahtarı production ortamını da açardı. Burada yalnızca platformun yöneticisi bu kadar yetkili.'),
};
// The checks have their names in cluster/acceptance.py, in English only.
const CHECKS={
  every_story_is_complete:{de:'Jede Geschichte zeigt nach jedem Schritt beide Umgebungen, in einem Cluster aus festgelegten Images',tr:'Her hikâye her adımdan sonra iki ortamı da gösteriyor, küme sabitlenmiş imajlardan kuruluyor'},
  states_never_meet:{de:'Jede Umgebung hat ihren eigenen State, und Arbeit an einem bewegt nie den anderen',tr:'Her ortamın kendi state’i var ve birinde yapılan iş ötekini hiç değiştirmiyor'},
  lock_stops_only_its_own_state:{de:'Eine Sperre stoppt ein zweites Terraform am selben State und sonst niemanden',tr:'Kilit, aynı state’teki ikinci Terraform’u durduruyor, başka kimseyi durdurmuyor'},
  rights_are_enough_and_none_is_spare:{de:'Das Audit-Log zeigt jedes vergebene Recht in Gebrauch und keinen Gebrauch ohne Recht',tr:'Denetim günlüğünde verilen her yetki kullanılmış ve yetkisiz hiçbir kullanım yok'},
  nobody_opens_a_foreign_door:{de:'Schlüssel einer Umgebung öffnen keine Tür der anderen, und niemand startet einen Pod als Root',tr:'Bir ortamın anahtarı ötekinin hiçbir kapısını açmıyor ve kimse tam yetkiyle (root) pod başlatamıyor'},
  thief_reaches_what_the_worker_may:{de:'Ein Dieb im Worker öffnet keine Tür, außer der Entwurf gibt dem Worker einen Schlüssel',tr:'Tasarım işleyiciye anahtar vermedikçe, işleyicinin içindeki hırsız hiçbir kapıyı açamıyor'},
  awards_survive_where_they_should:{de:'Belohnungen auf der Platte überleben das Ende eines Prozesses, eines Pods und des Computers',tr:'Diskteki ödüller işlemin, pod’un ve bilgisayarın durmasından sağ çıkıyor'},
  teardown_leaves_nothing_behind:{de:'Ein Abbau lässt nichts zurück, und ein leerer State entfernt nichts',tr:'Kaldırma geride hiçbir şey bırakmıyor, boş state ise hiçbir şey silmiyor'},
  production_never_notices:{de:'Die Produktion behält in jeder Geschichte des sicheren Entwurfs ihre Objekte, ihren Worker und alle 25 Punkte',tr:'Güvenli tasarımın her hikâyesinde production nesnelerini, işleyicisini ve 25 puanın hepsini koruyor'},
  every_story_goes_as_predicted:{de:'Alle Geschichten verlaufen Schritt für Schritt wie auf dem Papier vorhergesagt',tr:'Bütün hikâyeler adım adım kâğıt üzerinde beklendiği gibi gidiyor'},
  same_choices_give_the_same_rows:{de:'Zwei Cluster mit denselben Entscheidungen veröffentlichen dieselben Zeilen',tr:'Aynı seçimlerle kurulan iki küme aynı satırları yayımlıyor'},
  nothing_of_a_cluster_is_left:{de:'Docker zeigt danach von keinem Cluster einen Container, ein Netz oder eine Platte',tr:'Sonrasında Docker’da hiçbir kümeden kapsayıcı, ağ ya da disk kalmıyor'},
};
const MARKS={new:t('+ new','+ neu','+ yeni'),gone:t('✗ gone','✗ weg','✗ gitti')};
let page, run=null, judged='', local=false, busy=false, picked=false, log='', watching=0;
// A local project keeps its own copy of the files, which the learner may have changed.
const file=name=>run?.files?.[name.replace('project/','')]??page.sources[name];
const {elements:fields}=el('controls');
el('present').onclick=()=>el('present').setAttribute('aria-pressed',document.body.classList.toggle('show'));

function table(id,head,rows){
  const cell=(tag,scope,value)=>{
    if(value instanceof HTMLTableCellElement)return value;
    const item=Object.assign(value instanceof Node?make(tag):make(tag,value),scope&&{scope});
    if(value instanceof Node)item.append(value);
    return item;
  };
  el(id).replaceChildren(...[...head?[head]:[],...rows].map((values,index)=>{
    const row=make('tr'), top=head&&!index;
    row.append(...values.map((value,column)=>top?cell('th','col',value):cell(column?'td':'th',!column&&'row',value)));
    return row;
  }));
}

/* The form: the incident first, then its own decisions, then answers that fit it */
const incident=()=>fields.incident.value;
const chosen=()=>Object.fromEntries(['incident',...DECISIONS].map(name=>[name,fields[name].type==='checkbox'?fields[name].checked:fields[name].value]));
function offer(){
  for(const name of DECISIONS)fields[name].closest('label').hidden=!belongs(page,incident(),name);
  const kept=fields.prediction.value;
  fields.prediction.replaceChildren(...[['',t('Not sure yet','Noch unsicher','Henüz emin değilim')],...answers(page,incident())].map(([value,words])=>write(new Option('',value),words)));
  fields.prediction.value=[...fields.prediction.options].some(({value})=>value===kept)?kept:'';
}
fields.incident.onchange=offer;

/* Steps */
const mark=change=>MARKS[change]?[make('i',MARKS[change])]:[];
/** The classes of a thing: what has happened to it, and how the shared look shows that. */
const LOOKS={new:'new st-mark-ok',copy:'copy st-mark-wait',lost:'lost st-mark-wait',gone:'gone st-mark-stop'}, looks=change=>LOOKS[change]??'same';
const GOOD='good st-cell-ok', BAD='bad st-cell-stop';
function room(environment,step,before){
  const now=step.rooms[environment], old=before?.rooms[environment], all=things(now,old), said=notes(now,old), box=make('article',undefined,'room'), head=make('h3');
  box.classList.toggle('empty',!said.built);
  head.append(make('span',environmentName(environment)),code('rewards-'+environment));
  const built=all.filter(({admin})=>!admin), item=({kind,number,change,label})=>{
    const entry=make('li',undefined,looks(change));
    entry.append(make('b',label),kindOf(kind),...(change==='copy'?[make('i',t(`↻ another copy, no. ${number}`,`↻ ein anderes Exemplar, Nr. ${number}`,`↻ başka bir kopya, ${number}. kopya`))]:mark(change)),
      ...(change==='same'&&number>1?[make('i',t(`copy no. ${number}`,`Exemplar Nr. ${number}`,`${number}. kopya`))]:[]));
    return entry;
  };
  const shelf=make('ul',undefined,'things');
  shelf.append(...built.map(item));
  box.append(head,built.length?shelf:make('p',t('Nothing stands here.','Hier steht nichts.','Burada hiçbir şey yok.')));
  // The accounts and rights of the administrator matter only when the worker gets one. The room itself never changes.
  const admin=all.filter(({admin})=>admin), grant=make('p',undefined,'admin');
  if(admin.length){
    grant.append(make('span',t('Accounts and rights: ','Konten und Rechte: ','Hesaplar ve yetkiler: ')),...admin.flatMap(({kind,name,change},index)=>[...index?[', ']:[],code(`${kind}/${name}`),...(before&&change!=='same'?[' ',...mark(change)]:[])]));
    box.append(grant);
  }
  const worker=make('p',undefined,'worker');
  worker.append(make('b',t('Worker: ','Worker: ','İşleyici: ')),make('span',glue(said.worker,'. ',said.ended)),...(said.moved&&now.worker&&old.worker?[' ',make('b',t('↻ started again','↻ neu gestartet','↻ yeniden başladı'))]:[]));
  const book=make('div',undefined,'book'), row=make('ul',undefined,'beads');
  row.append(...beads(now,old).map(({id,points:value,change})=>{
    const bead=make('li',undefined,looks(change)), name=document.createElement('b'), number=document.createElement('small');
    name.textContent=id;
    number.textContent=' '+(value??'–');
    bead.append(name,number,...mark(change));
    return bead;
  }),make('li',points(sum(ledger(now))),'sum'));
  book.append(make('p',glue(t('Ledger. ','Journal. ','Defter. '),said.ledger)),row);
  for(const words of [said.disk])if(words.en)book.append(make('p',words));
  box.append(worker,book,make('p',said.left,'rest'));
  return box;
}
function sheet({room:place,name,fresh,closed,passwords,lines},first){
  const box=make('article',undefined,closed?'sheet closed':'sheet'), head=make('p'), shelf=make('ul',undefined,'lines');
  head.append(code(`${place}/${name}`),...(closed?[' ',make('b',t('✗ removed','✗ entfernt','✗ silindi'))]:fresh&&!first?[' ',make('b',MARKS.new)]:[]));
  shelf.append(...lines.map(({label,environment,change,lost})=>{
    const line=make('li',undefined,looks(change==='same'&&lost?'lost':change));
    line.append(make('b',label),make('span',environmentName(environment)),...mark(change),...(lost?[make('i',t('? not in the room any more','? nicht mehr im Raum','? artık odada yok'))]:[]));
    return line;
  }));
  box.append(head,lines.length?shelf:make('p',t('This list is empty.','Diese Liste ist leer.','Bu liste boş.')));
  if(passwords.length)box.append(make('p',secrets(passwords)));
  return box;
}
function show(index){
  const {steps}=run, step=steps[index], before=steps[index-1], last=index===steps.length-1, states=sheets(step,before);
  tell('told',last?glue(told(steps,index,run),' ',judged):told(steps,index,run));
  el('command').textContent=command(step);
  breakable(el('said'),step.said??'',/(?<=:)(?=\w)/);
  el('terminal').hidden=!command(step);
  el('rooms').replaceChildren(...ENVIRONMENTS.map(environment=>room(environment,step,before)));
  el('states').replaceChildren(...states.map(state=>sheet(state,!before)));
  el('states-title').hidden=!states.length;
  el('legend').hidden=false;
  el('position').textContent=index+1+' / '+steps.length;
  el('step').value=index+1;
  write(el('step'),t(`Step ${index+1} of ${steps.length}`,`Schritt ${index+1} von ${steps.length}`,`Adım ${index+1} / ${steps.length}`),'aria-valuetext');
  el('back').disabled=index===0;
  el('next').disabled=el('end').disabled=el('pending').hidden=last;
  el('result').hidden=el('verdict').hidden=!last;
}
function legend(){
  el('legend').replaceChildren(...[['new',MARKS.new,t('since the step before','seit dem Schritt davor','önceki adımdan beri')],['gone',MARKS.gone,t('was there one step before','war einen Schritt davor noch da','bir adım önce buradaydı')],
    ['copy',t('↻ no. 2','↻ Nr. 2','↻ 2.'),t('same name, but another object','gleicher Name, aber ein anderes Objekt','adı aynı, ama başka bir nesne')]].map(([kind,sign,meaning])=>{
    const item=make('li');
    item.append(make('b',sign,looks(kind)),make('span',meaning));
    return item;
  }));
}
const at=()=>el('step').value-1;
const go=index=>{
  if(!run)return;
  const target=Math.min(Math.max(0,index),run.steps.length-1);
  el('step').value=target+1;
  show(target);
};
el('step').oninput=()=>go(at());
for(const [id,target] of Object.entries({back:()=>at()-1,next:()=>at()+1,end:()=>run.steps.length-1}))el(id).onclick=()=>{
  go(target());
  // A disabled button drops the focus. The slider takes it, so the keys keep working.
  if(el(id).disabled)el('step').focus({preventScroll:true});
};
document.addEventListener('keydown',event=>{
  const move={ArrowRight:1,ArrowLeft:-1}[event.key];
  if(!move||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||event.target.closest('input,select,textarea,pre,.wide'))return;
  go(at()+move);
});

/* Result */
const sign=(ok,words)=>make('td',glue(ok===null?'– ':ok?'✓ ':'✗ ',words),ok===null?'':ok?GOOD:BAD);
const inside=awards=>awards.length?glue(list(awards.map(({event_id})=>String(event_id??'?')).sort()),': ',points(sum(awards))):t('nothing','nichts','hiçbir şey');
/** What belongs to the incident: the plan, the doors, the ledger around the restart, or what is left. */
function part(){
  const {request:{incident:what}}=run, step=turning(run);
  el('part').parentElement.hidden=false;
  el('quote').hidden=what==='theft'||!step?.said;
  breakable(el('quote').firstElementChild,step?.said??'',/(?<=:)(?=\w)/);
  if(what==='theft'){
    const doors=tried(run.datasets), open=doors.filter(door=>door.open).length;
    tell('part-title',t(`${doors.length} doors`,`${doors.length} Türen`,`${doors.length} kapı`));
    tell('part-told',t(`${open} of ${doors.length} were open for the stranger in the worker of staging.`,`${open} von ${doors.length} standen dem Fremden im Worker von Staging offen.`,`Staging işleyicisindeki yabancıya ${doors.length} kapıdan ${open} tanesi açıktı.`));
    table('part',[t('What the stranger tried','Was der Fremde versuchte','Yabancının denediği'),t('The door','Die Tür','Kapı')],doors.map(door=>[door.label,make('td',door.open?t('✗\u00a0open','✗\u00a0offen','✗\u00a0açık'):door.answered?t('✓\u00a0closed','✓\u00a0zu','✓\u00a0kapalı'):t('–\u00a0no answer','–\u00a0keine Antwort','–\u00a0yanıt yok'),door.open?BAD:door.answered?GOOD:'')]));
  }else if(what==='restart'){
    tell('part-title',t('The ledger of staging','Das Journal von Staging','Staging defteri'));
    tell('part-told',t('Look at the moment directly after the stop. Later deliveries can hide a loss.','Sieh dir den Moment direkt nach dem Stopp an. Spätere Lieferungen können einen Verlust verdecken.','Durmanın hemen ardındaki ana bak. Sonra gelen teslimatlar kaybı gizleyebilir.'));
    table('part',[t('Moment','Moment','An'),t('The worker finds','Der Worker findet','İşleyicinin bulduğu'),t('On the disk','Auf der Platte','Diskte')],moments(run).map(({label,awards,disk})=>[label,inside(awards),disk===null?t('no disk','keine Platte','disk yok'):inside(disk)]));
  }else if(what==='teardown'){
    const rest=remains(run);
    tell('part-title',t('What is left of staging','Was von Staging übrig ist','Staging ortamından kalanlar'));
    tell('part-told',glue(rest.length?t(`${rest.length} ${rest.length===1?'thing':'things'}.`,`${rest.length} ${rest.length===1?'Ding':'Dinge'}.`,`${rest.length} parça.`):t('Nothing.','Nichts.','Hiçbir şey.'),
      step?.status===0?t(' Terraform ended with success.',' Terraform endete mit Erfolg.',' Terraform başarıyla bitti.'):step?.status?t(' Terraform ended with an error.',' Terraform endete mit einem Fehler.',' Terraform hatayla bitti.'):t(' Nobody has asked Terraform.',' Terraform hat niemand gefragt.',' Terraform’a kimse sormadı.')));
    table('part',[t('Still there','Noch da','Hâlâ duran'),t('Its kind','Seine Art','Türü')],rest.map(({kind,label})=>[label,kindOf(kind)]));
    el('part').parentElement.hidden=!rest.length;
  }else{
    tell('part-title',t('What Terraform had planned','Was Terraform vorhatte','Terraform’un planı'));
    tell('part-told',plan(step));
    const [added,changed,removed]=step?.planned??[];
    table('part',[t('To add','Hinzufügen','Eklenecek'),t('To change','Ändern','Değişecek'),t('To destroy','Löschen','Silinecek')],[[...[added,changed].map(count=>String(count??'–')),make('td',removed?`✗ ${removed}`:String(removed??'–'),removed?BAD:'')]]);
    el('part').parentElement.hidden=!step?.planned;
  }
}
function result(guess){
  judged=glue(verdict(run),guessed(page,run,guess));
  tell('verdict',judged);
  table('report',[t('Environment','Umgebung','Ortam'),t('Wanted','Gewollt','İstenen'),t('The cluster shows','Der Cluster zeigt','Kümenin gösterdiği')],report(run).map(({environment,wanted,shows,ok})=>[environmentName(environment),wanted,sign(ok,shows)]));
  part();
  const fits=!local||original(run,page);
  el('changed').hidden=fits;
  el('explained').hidden=!fits;
  if(!fits)return;
  tell('lesson',lesson(run));
  const {rows,columns,values,table:cells}=designs(page,run.request);
  table('map',[HEADS[rows],...(columns?values.map(value=>VALUES[columns][value]):[t('The end','Das Ende','Son')])],
    cells.map(({value,cells})=>[VALUES[rows][value],...cells.map(({right,words,chosen:now})=>{
      const cell=make('td',undefined,[right?GOOD:BAD,now&&'now'].filter(Boolean).join(' '));
      cell.append(make('span',glue(right?'✓ ':'✗ ',words)),...(now?[make('small',t('your run','dein Lauf','senin koşun'))]:[]));
      return cell;
    })]));
}
function open(record,predicted=''){
  run=record;
  const {request}=run, chosen=name=>fields[name].type==='checkbox'?null:[...fields[name].options].find(({value})=>value===request[name])?.text??String(request[name]);
  // The lists hold the words of their choices, so they are asked again after each change of the language.
  tell('shown',()=>['incident',...DECISIONS].filter(name=>name==='incident'||belongs(page,request.incident,name)).map(chosen).filter(Boolean).join(' · '));
  Object.assign(el('step'),{max:run.steps.length,disabled:false});
  result(predicted);
  if(!picked){
    const name=fileOf(request), option=[...el('file').options].find(({value})=>value===name);
    if(option)el('file').prepend(option);
    el('file').value=option?name:el('file').options[0].value;
  }
  source();
  go(0);
}

/* Rights */
function deployer(){
  const {verbs,rows,count,exact,equal}=rights(page);
  const object=(resource,place)=>{
    const head=Object.assign(make('th'),{scope:'row'});
    head.append(breakable(document.createElement('code'),resource,/(?<=^persistent|volume)/),code(place+'-*'));
    return head;
  };
  table('rights',[t('Objects, and their room','Objekte und ihr Raum','Nesneler ve odaları'),...verbs.map(verb=>{const head=Object.assign(make('th'),{scope:'col'});head.append(code(verb));return head;})],
    rows.map(({room:place,resource,cells})=>[object(resource,place),...cells.map(used=>make('td',used?'✓':'–',used?GOOD:''))]));
  tell('exact',exact&&equal?t(`These are ${count} rights, the same for production and for staging. On the recorded day, the audit log of the cluster shows each of them in use, and nothing else.`,`Das sind ${count} Rechte, dieselben für die Produktion und für Staging. Am aufgezeichneten Tag zeigt das Audit-Log des Clusters jedes davon in Gebrauch und sonst nichts.`,`Toplam ${count} yetki var, production ve staging için aynı. Kaydedilen günde kümenin denetim günlüğü her birinin kullanıldığını, başka hiçbir şeyin kullanılmadığını gösteriyor.`):
    t(`These are ${count} rights. On the recorded day, some were not used, or the two environments had other ones.`,`Das sind ${count} Rechte. Am aufgezeichneten Tag wurden manche nicht benutzt, oder die beiden Umgebungen hatten verschiedene.`,`Toplam ${count} yetki var. Kaydedilen günde bazıları kullanılmadı ya da iki ortamın yetkileri farklıydı.`));
  tell('role',ROLES.deployer);
}
for(const button of el('roles').children)button.onclick=()=>{
  for(const other of el('roles').children)other.setAttribute('aria-pressed',other===button);
  tell('role',ROLES[button.value]);
};

/* Runs */
function source(){
  const name=el('file').value, body=file(name)??(name==='log'?log||null:!run?null:name==='manifest'?JSON.stringify(run.attempt.manifest,null,2):(run.datasets[name.replace('rows/','')]??[]).map(row=>JSON.stringify(row)).join('\n'));
  el('source').replaceChildren(body??make('span',name==='log'?t('No log is available. The local runner keeps the log of the last run until it stops.','Es gibt kein Log. Der lokale Runner behält das Log des letzten Laufs, bis er beendet wird.','Günlük yok. Yerel ortam, son koşunun günlüğünü kapanana kadar saklar.'):
    t('Run once to see this.','Starte einen Lauf, dann siehst du es hier.','Bunu görmek için bir kez çalıştır.')));
}
el('file').onchange=()=>{picked=true;source();};
const problem=(message,rest='')=>fault(glue(typeof message==='string'?reported(message):message,...rest?[' ',reported(rest)]:[]));
async function api(path,body){
  const response=await fetch('/api/cluster'+path,body&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).catch(()=>{throw fault('The local runner does not answer.','Der lokale Runner antwortet nicht.','Yerel ortam yanıt vermiyor.');});
  if(response.status===404&&!path)return null; // This server does not offer the exercise.
  const data=await response.json().catch(()=>{throw fault('The local runner gave no readable answer.','Die Antwort des lokalen Runners ist nicht lesbar.','Yerel ortamın yanıtı okunamadı.');});
  if(data.error)throw problem(data.error);
  if(!response.ok)throw fault('The local runner failed.','Im lokalen Runner ist ein Fehler aufgetreten.','Yerel ortam hata verdi.');
  return data;
}
/* Say why the last run published nothing. After a restart of the runner only its history knows, without the log. */
function failure({last,runs}){
  const attempt=last?.attempt??runs?.[0];
  log=last?.attempt.log||'';
  return !attempt||attempt.manifest.status==='succeeded'?null:problem(attempt.reason||
    (attempt.manifest.status==='timed_out'?t('The run exceeded its time limit.','Der Lauf hat sein Zeitlimit überschritten.','Koşu süre sınırını aştı.'):t('The run was cancelled.','Der Lauf wurde abgebrochen.','Koşu iptal edildi.')),
    // The runner writes its own reason at the end of the log, but only when the story itself could not go on.
    /exited with status/.test(attempt.reason??'')?cause(log):'');
}
function finished(project){
  const failed=failure(project);
  if(failed)throw failed;
  return published(project);
}
function published({current,errors}){
  if(!current)throw errors.snapshot?problem(errors.snapshot):fault('Nothing is published yet.','Es ist noch nichts veröffentlicht.','Henüz yayımlanan bir şey yok.');
  if(!current.summary)throw errors.snapshot?problem(errors.snapshot):fault('This project publishes something else.','Dieses Projekt veröffentlicht etwas anderes.','Bu proje başka bir şey yayımlıyor.');
  const {manifest,summary:{files,...result},datasets}=current;
  if(!page.choices.incident.includes(manifest.parameters.incident))throw fault('This run played a story that the page does not show.','Dieser Lauf hat eine Geschichte gespielt, die diese Seite nicht zeigt.','Bu koşu, sayfanın göstermediği bir hikâyeyi oynattı.');
  return {request:manifest.parameters,attempt:{manifest},files,datasets,result,steps:judgedSteps(datasets)};
}
/* The old story stays usable during a local run, so the sign of the run has a place of its own. */
function wait(active,request){
  busy=active;
  // A disabled button would drop the focus.
  el('run').setAttribute('aria-disabled',active);
  tell('run',active&&local?t('Running…','Läuft …','Çalışıyor…'):t('Run','Ausführen','Çalıştır'));
  if(!active&&el('busy').contains(document.activeElement))el('run').focus({preventScroll:true});
  el('busy').hidden=!active||!local;
  el('cancel').disabled=false;
  if(active&&local)watch(request);
}
/** A cluster takes one to three minutes, so say which step is on its way. staged_rows counts the finished ones. */
async function watch(request){
  const turn=++watching, names=agenda(page,request), old=run?t('Everything below is from the run before it.','Alles darunter stammt noch vom Lauf davor.','Aşağıdaki her şey bir önceki koşudan.'):null;
  const say=finished=>tell('running',glue(progress(names,finished),...old?[' ',old]:[]));
  for(say(0);busy&&turn===watching;await new Promise(resolve=>setTimeout(resolve,700))){
    // An answer that got lost is no news. The run itself says how it ends.
    const {active}=await api('/progress').catch(()=>({}));
    if(busy&&turn===watching&&active&&!el('cancel').disabled)say(active.progress?.staged_rows??0);
  }
}
el('cancel').onclick=async()=>{
  el('run').focus({preventScroll:true}); // The button goes away with the run.
  el('cancel').disabled=true;
  tell('running',t('The run stops and removes its cluster.','Der Lauf stoppt und baut seinen Cluster ab.','Koşu duruyor ve kümesini kaldırıyor.'));
  try{await api('/cancel',{});}
  catch(error){
    tell('running',glue(t('The run goes on. ','Der Lauf geht weiter. ','Koşu sürüyor. '),reason(error)));
    el('cancel').disabled=false;
  }
};
const NONE=t('There is no new result. ','Es gibt kein neues Ergebnis. ','Yeni bir sonuç yok. ');
async function present(note,result,predicted,request){
  const from=document.activeElement;
  wait(true,request);
  tell('told',note);
  try{
    const record=await result();
    wait(false);
    open(record,predicted);
    // Do not pull away a visitor who has gone on to another part of the page.
    if([from,document.body].includes(document.activeElement)||el('story').contains(document.activeElement)){
      el('story').scrollIntoView({block:'nearest'});
      el('step').focus({preventScroll:true});
    }
  }catch(error){
    wait(false);
    tell('told',glue(NONE,reason(error)));
    source();
  }
}
el('controls').onsubmit=event=>{
  event.preventDefault();
  if(busy)return;
  const request=asked(page,chosen());
  present(local?t('A real cluster is being built for this run. This takes one to three minutes.','Für diesen Lauf entsteht ein echter Cluster. Das dauert ein bis drei Minuten.','Bu koşu için gerçek bir küme kuruluyor. Bu bir ila üç dakika sürer.'):'',async()=>
    local?finished((await api('/run',{project:NAME,cancel_after_rows:0,...request})).project):recorded(page,request),fields.prediction.value,request);
};
/* A reload does not stop a run. Wait for its end, then show what it published. */
async function resumed(){
  while((await api('/progress')).active)await new Promise(resolve=>setTimeout(resolve,700));
  return finished((await api('')).projects[0]);
}

async function start(){
  page=await(await fetch(LABEL)).json();
  const {evidence,checks,sources}=page, date=evidence.generated_utc.slice(0,10), {attempt:{manifest:{dependencies:{python,machine}}},datasets:{cluster:[{kubernetes,terraform,node_mb}]}}=evidence.stories[0], clusters=evidence.stories.length+evidence.days.length;
  tell('recorded',t(`${clusters} clusters, recorded on ${date} on a local Docker engine · Kubernetes ${kubernetes} · Terraform ${terraform} · Python ${python} · ${machine} · ${node_mb} MB per cluster`,
    `${clusters} Cluster, aufgezeichnet am ${date} mit einer lokalen Docker Engine · Kubernetes ${kubernetes} · Terraform ${terraform} · Python ${python} · ${machine} · ${node_mb} MB je Cluster`,
    `${clusters} küme, ${date} tarihinde yerel bir Docker’da kaydedildi · Kubernetes ${kubernetes} · Terraform ${terraform} · Python ${python} · ${machine} · küme başına ${node_mb} MB bellek`));
  el('checklist').replaceChildren(...Object.entries(checks).map(([name,label])=>make('li',glue('✓ ',{en:label,...CHECKS[name]}))));
  legend();
  deployer();
  offer();
  // Only a server without this API means a recorded page. Any other failure must stay visible.
  const state=location.hostname==='127.0.0.1'&&location.pathname==='/cluster.html'?await api(''):null;
  local=state!==null;
  tell('mode',local?t('Local runner · every run builds a real cluster and removes it again','Lokaler Runner · jeder Lauf baut einen echten Cluster auf und danach wieder ab','Yerel ortam · her koşu gerçek bir küme kurar ve sonra siler'):
    t('Recorded runs · this page replays captured results and builds no cluster','Aufgezeichnete Läufe · diese Seite zeigt gespeicherte Ergebnisse und baut keinen Cluster','Kaydedilmiş koşular · bu sayfa saklanan sonuçları gösterir, küme kurmaz'));
  const shown={'rows/steps':t('Rows of the steps','Zeilen der Schritte','Adımların satırları'),'rows/seen':t('Rows of the rooms','Zeilen der Räume','Odaların satırları'),'rows/states':t('Rows of the states','Zeilen der States','State satırları'),manifest:t('Run manifest','Manifest des Laufs','Koşunun manifest’i'),
    ...(local&&{log:t('Terraform log','Log von Terraform','Terraform günlüğü')})};
  el('file').replaceChildren(...Object.keys(sources).map(name=>new Option(name.replace(/^project\/(environments\/|designs\/)?/,''),name)),...Object.entries(shown).map(([value,label])=>write(new Option('',value),label)));
  source();
  el('run').disabled=false;
  if(local)restore(state.projects[0]);
  if(state?.active)present(t('A run is still active. Its result will appear here.','Ein Lauf ist noch aktiv. Sein Ergebnis erscheint hier.','Bir koşu hâlâ sürüyor. Sonucu burada görünecek.'),resumed,'',asked(page,chosen()));
}
function restore(project){
  // A value that was edited by hand gets its own option, so running does not replace it unnoticed.
  for(const name of project.parameters?['incident',...DECISIONS]:[]){
    const control=fields[name], value=project.parameters[name];
    if(control.type==='checkbox'){control.checked=value===true;continue;}
    if(![...control.options].some(option=>option.value===value))control.append(write(new Option('',value),glue(String(value),t(' (stored)',' (gespeichert)',' (kayıtlı)'))));
    control.value=value;
    control.dispatchEvent(new Event('change',{bubbles:true})); // The picture above offers one of these choices too.
  }
  const failed=failure(project);
  source();
  if(project.current||project.errors.snapshot)try{open(published(project));}
  catch(error){
    tell('told',glue(t('The last local result cannot be shown. ','Das letzte lokale Ergebnis lässt sich nicht anzeigen. ','Son yerel sonuç gösterilemiyor. '),reason(error)));
    return;
  }
  // The form holds the values of the failed run, and the story is older.
  if(failed)tell('told',glue(NONE,reason(failed),run?t(' The story is from the run before it.',' Die Schritte stammen noch vom Lauf davor.',' Aşağıdaki adımlar bir önceki koşudan.'):''));
}
start().catch(error=>{
  tell('mode',page?glue(t('The local runner is unavailable. ','Der lokale Runner ist nicht verfügbar. ','Yerel ortam kullanılamıyor. '),reason(error)):t('The recorded runs are unavailable.','Die aufgezeichneten Läufe sind nicht verfügbar.','Kaydedilmiş koşulara ulaşılamıyor.'));
  tell('told',t('Nothing can be run.','Im Moment lässt sich nichts ausführen.','Şu an hiçbir şey çalıştırılamıyor.'));
});
