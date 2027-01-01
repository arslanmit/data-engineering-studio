/* Turn the rows of one story into rooms, lists and sentences, in each language. Nothing here touches the document, so Node can test it. */
import {every,glue,t} from './languages.js';

export const ENVIRONMENTS=['production','staging'];
const NOTHING=every(()=>'');
const plural=(count,en,de,tr)=>t(`${count} ${count===1?en[0]:en[1]}`,`${count} ${count===1?de[0]:de[1]}`,`${count} ${tr}`);
export const points=value=>plural(value,['point','points'],['Punkt','Punkte'],'puan');
const awardsOf=count=>plural(count,['award','awards'],['Belohnung','Belohnungen'],'ödül');
const objectsOf=count=>plural(count,['object','objects'],['Objekt','Objekte'],'nesne');
/** "A, B and C". A name may be a text of its own in each language. */
export const list=names=>every(code=>{
  const words=names.map(name=>typeof name==='object'?name[code]??name.en:String(name)), and={en:' and ',de:' und ',tr:' ve '}[code]??' and ';
  return words.length<2?words.join():words.slice(0,-1).join(', ')+and+words.at(-1);
});
/** Sentences with a space between them. An empty one leaves no gap. */
const say=(...sentences)=>every(code=>sentences.map(words=>words[code]??words.en).filter(Boolean).join(' '));

/* The two environments, in the forms that a sentence needs. */
const PLACES={
  production:{name:t('Production','Produktion','Production'),it:t('production','die Produktion','production'),of:t('of production','der Produktion','production ortamının'),at:t('in production','in der Produktion','production ortamında')},
  staging:{name:t('Staging','Staging','Staging'),it:t('staging','Staging','staging'),of:t('of staging','von Staging','staging ortamının'),at:t('in staging','in Staging','staging ortamında')},
};
/** At the beginning of a sentence. */
const first=words=>words[0].toUpperCase()+words.slice(1);
const place=(environment,form)=>PLACES[environment]?.[form]??every(()=>String(environment));
export const environmentName=environment=>place(environment,'name');

/* ---------- Runs ---------- */

/** The request as its story uses it: a decision that does not belong to the incident counts as the safe one. The local runner wants all of them. */
export const told=(page,request)=>({incident:request.incident,...Object.fromEntries(Object.entries(page.safe).map(([name,safe])=>[name,belongs(page,request.incident,name)?request[name]:safe]))});
export const belongs=(page,incident,decision)=>Boolean(page.belongs[incident]?.includes(decision));
const storyOf=(page,request)=>page.evidence.stories.findIndex(({request:asked})=>Object.entries(asked).every(([name,value])=>request[name]===value));
export function recorded(page,request){
  const number=storyOf(page,request), {attempt,datasets}=page.evidence.stories[number];
  return {request:told(page,request),attempt,datasets,result:page.results[number],steps:steps(datasets)};
}
/** The rows of a run by step. A run without any state publishes no table for it. */
export function steps({steps:rows=[],seen=[],states=[]}){
  return [...rows].sort((a,b)=>a.step-b.step).map(row=>({...row,rooms:Object.fromEntries(ENVIRONMENTS.map(environment=>[environment,
    seen.find(entry=>entry.step===row.step&&entry.environment===environment)??{objects:[],awards:[],disk:null,worker:null,left:0}])),
    states:states.filter(entry=>entry.step===row.step)}));
}
/** Whether a run on this computer used the program, the input and the choices of the exercise. Otherwise its explanations do not apply. */
export const original=({request,attempt:{manifest:{code,input}}},page)=>{
  const {manifest}=page.evidence.stories[0].attempt;
  return code.digest===manifest.code.digest&&input.digest===manifest.input.digest&&storyOf(page,request)>=0;
};

/* ---------- One step ---------- */

/** What Terraform builds has a name in everyday words. Whatever a learner adds keeps the one that Kubernetes gives it. */
const NAMES={'ConfigMap/program':t('program','Programm','program'),'Secret/source':t('password','Passwort','parola'),
  'PersistentVolumeClaim/ledger':t('ledger','Journal','defter'),'Deployment/worker':t('worker','Worker','işleyici'),'Pod/stranger':t('foreign program','fremdes Programm','yabancı program')};
const DISK=t('disk','Platte','disk'), ORDER=['ConfigMap/program','Secret/source','PersistentVolumeClaim/ledger'], ADMIN=['ServiceAccount','Role','RoleBinding'];
export const nameOf=(kind,name)=>kind==='PersistentVolume'?DISK:NAMES[`${kind}/${name}`]??every(()=>String(name));
const rank=({kind,name})=>{const at=ORDER.indexOf(`${kind}/${name}`);return at>=0?at:kind==='PersistentVolume'?3:kind==='Deployment'?4:ADMIN.includes(kind)?6:5;};

/** The objects of a room, each with what has happened to it since the step before: new, gone, copy or same. */
export function things(now,before){
  const read=row=>new Map((row?.objects??[]).map(([kind,name,number])=>[`${kind}/${name}`,{kind,name,number}])), here=read(now), old=read(before);
  const found=[...here].map(([key,thing])=>({...thing,change:!before||!old.has(key)?'new':old.get(key).number===thing.number?'same':'copy'}));
  for(const [key,thing] of old)if(!here.has(key))found.push({...thing,change:'gone'});
  return found.map(thing=>({...thing,label:nameOf(thing.kind,thing.name),admin:ADMIN.includes(thing.kind)})).sort((a,b)=>rank(a)-rank(b)||(`${a.kind}/${a.name}`<`${b.kind}/${b.name}`?-1:1));
}
const same=(one,other)=>JSON.stringify(one)===JSON.stringify(other);
/** The awards that somebody can still read: through the worker, or without one in the folder on the disk. */
export const ledger=row=>row?.worker?row.awards:row?.disk??[];
const id=award=>String(award?.event_id??'?');
/** The same awards as beads, each new, gone or same. */
export function beads(now,before){
  const here=ledger(now), old=ledger(before), rest=[...old], found=here.map(award=>{
    const at=rest.findIndex(other=>same(other,award));
    if(at>=0)rest.splice(at,1);
    return {id:id(award),points:award.points,change:at>=0?'same':'new'};
  });
  return [...found,...rest.map(award=>({id:id(award),points:award.points,change:'gone'}))].sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
}
export const sum=awards=>awards.reduce((total,award)=>total+(Number(award.points)||0),0);
/** What a room says about its ledger, its worker and what the source still has for it. */
export function notes(now,before){
  const {worker,disk,left}=now, shown=ledger(now), there=(now.objects??[]).some(([kind])=>!ADMIN.includes(kind)&&kind!=='PersistentVolume');
  const pod=worker&&(worker.starts===1?t(`runs in pod ${worker.pod}`,`läuft in Pod ${worker.pod}`,`${worker.pod}. pod’da çalışıyor`):
    t(`runs in pod ${worker.pod}, start ${worker.starts}`,`läuft in Pod ${worker.pod}, Start ${worker.starts}`,`${worker.pod}. pod’da çalışıyor, ${worker.starts}. başlangıç`));
  const ended=worker?.ended!=null?t(`The one before it ended with code ${worker.ended}.`,`Der davor endete mit Code ${worker.ended}.`,`Önceki ${worker.ended} koduyla bitti.`):NOTHING;
  const key=worker?.key?t('It holds a key to the cluster.','Er hat einen Schlüssel zum Cluster.','Kümenin bir anahtarını taşıyor.'):NOTHING;
  return {
    built:there, worker:pod??(there?t('does not run','läuft nicht','çalışmıyor'):t('not there','nicht da','yok')), ended:say(ended,key), moved:Boolean(before)&&!same(worker,before.worker),
    ledger:worker?t('What the worker finds','Was der Worker findet','İşleyicinin bulduğu'):disk?.length?t('On the disk, without a worker','Auf der Platte, ohne Worker','Diskte duruyor, işleyici yok'):t('Nobody writes','Niemand schreibt','Yazan yok'),
    // The folder on the disk is worth a word only if it says something else than the worker.
    disk:disk===null?t('The disk is gone, and its data with it.','Die Platte ist weg und ihre Daten mit ihr.','Disk gitti, verileri de onunla birlikte.'):
      worker&&!same([...disk].map(id).sort(),[...shown].map(id).sort())?disk.length?glue(t('On the disk: ','Auf der Platte: ','Diskte: '),list(disk.map(id).sort()),'.'):t('On the disk: nothing.','Auf der Platte: nichts.','Diskte: hiçbir şey.'):NOTHING,
    left:!left?t('The source has nothing left for it.','Für diese Umgebung hat die Quelle nichts mehr.','Kaynakta onun için teslimat kalmadı.'):t(`The source still has ${left} ${left===1?'delivery':'deliveries'}.`,`Die Quelle hat noch ${left} ${left===1?'Lieferung':'Lieferungen'}.`,`Kaynakta ${left} teslimat daha var.`),
  };
}
/** Each state as a list: what stands in it, what has been added or taken off since the step before, and what is no longer in its room. */
export function sheets(step,before){
  const key=({room,name})=>`${room}/${name}`, line=([kind,room,name])=>JSON.stringify([kind,room,name]);
  const there=(kind,room,name)=>{const row=step.rooms[String(room).replace(/^rewards-/,'')];return !row||row.objects.some(([k,n])=>k===kind&&n===name);};
  const old=new Map((before?.states??[]).map(state=>[key(state),state])), all=[...step.states,...[...old.values()].filter(state=>!step.states.some(now=>key(now)===key(state))).map(state=>({...state,holds:[],closed:true}))];
  return all.map(state=>{
    const was=old.get(key(state))?.holds??[], now=new Set(state.holds.map(line)), then=new Set(was.map(line));
    const row=([kind,room,name],change)=>({kind,name,environment:String(room).replace(/^rewards-/,''),label:nameOf(kind,name),change,lost:change!=='gone'&&!there(kind,room,name)});
    return {room:state.room,name:state.name,fresh:!old.has(key(state)),closed:Boolean(state.closed),passwords:state.closed?[]:state.passwords??[],
      lines:[...state.holds.map(entry=>row(entry,then.has(line(entry))?'same':'new')),...was.filter(entry=>!now.has(line(entry))).map(entry=>row(entry,'gone'))]
        .sort((a,b)=>(a.environment<b.environment?-1:a.environment>b.environment?1:0)||rank(a)-rank(b))};
  });
}

/** The passwords that stand in a state, in plain text. */
export const secrets=passwords=>{
  const whose=list(passwords.map(environment=>place(environment,'of')));
  return passwords.length?t(`It also holds the password ${whose.en}.`,`Auch das Passwort ${whose.de} steht darin.`,`İçinde ${whose.tr} parolası da var.`):NOTHING;
};

/** The command that the operator has given in this step. The rows name the folder and the workspace. Only Terraform has one. */
export function command({event,folder,workspace,environment,status}){
  if(status===null||status===undefined||!folder)return '';
  const lines=[`cd ${folder}`];
  // Whoever forgets to switch does not give this command.
  if(workspace&&workspace===environment)lines.push(`terraform workspace select -or-create=true ${workspace}`);
  const says=folder==='environments/shared'?`TF_VAR_environment=${environment} \\\n  `:'';
  return [...lines,`${says}terraform ${event==='destroy'?'destroy':'apply'} -auto-approve`].join('\n');
}

/* ---------- Sentences ---------- */

const isShared=folder=>folder==='environments/shared';
/** Who does what in this step. It needs only the facts of the row, so it also fits a changed project. */
export function action({event,environment,folder,workspace},request={}){
  const own=folder===`environments/${environment}`, other=String(folder).split('/').at(-1);
  if(event==='platform')return t('The administrator prepares both environments: rooms, keys, rights and a disk for each.','Der Administrator bereitet beide Umgebungen vor: für jede Räume, Schlüssel, Rechte und eine Platte.','Yönetici iki ortamı da hazırlıyor: her birine odalar, anahtarlar, yetkiler ve bir disk.');
  if(event==='build')return own?t(`Somebody builds ${environment} from its own folder.`,`Jemand baut ${place(environment,'it').de} aus dem Ordner dieser Umgebung.`,`Biri ${environment} ortamını, o ortamın kendi klasöründen kuruyor.`):
    isShared(folder)?!workspace?t(`Somebody builds ${environment} from the folder that both environments share.`,`Jemand baut ${place(environment,'it').de} aus dem Ordner, den sich beide Umgebungen teilen.`,`Biri ${environment} ortamını iki ortamın ortak klasöründen kuruyor.`):
      workspace===environment?t(`Somebody switches to the workspace “${workspace}” and builds ${environment}.`,`Jemand wechselt in den Workspace „${workspace}“ und baut ${place(environment,'it').de}.`,`Biri “${workspace}” adlı çalışma alanına geçip ${environment} ortamını kuruyor.`):
        t(`Somebody means to build ${environment}, but is still in the workspace “${workspace}”.`,`Jemand will ${place(environment,'it').de} bauen, ist aber noch im Workspace „${workspace}“.`,`Biri ${environment} ortamını kurmak istiyor, ama hâlâ “${workspace}” adlı çalışma alanında.`):
      t(`Somebody means to build ${environment}, but is still in the folder ${place(other,'of').en}.`,`Jemand will ${place(environment,'it').de} bauen, ist aber noch im Ordner ${place(other,'of').de}.`,`Biri ${environment} ortamını kurmak istiyor, ama hâlâ ${place(other,'of').tr} klasöründe.`);
  if(event==='theft')return t('A stranger runs code inside the worker of staging and tries the doors of the cluster.','Ein Fremder führt Code im Worker von Staging aus und rüttelt an den Türen des Clusters.','Bir yabancı, staging işleyicisinin içinde kod çalıştırıyor ve kümenin kapılarını yokluyor.');
  if(event==='stop_process')return t('Somebody kills the process of the worker in staging.','Jemand bricht den Prozess des Workers in Staging gewaltsam ab.','Biri staging işleyicisinin işlemini zorla durduruyor.');
  if(event==='stop_pod')return t('Somebody deletes the pod of the worker in staging.','Jemand löscht den Pod des Workers in Staging.','Biri staging işleyicisinin pod’unu siliyor.');
  if(event==='stop_computer')return t('The power goes, and the whole computer starts again.','Der Strom fällt aus, und der ganze Computer startet neu.','Elektrik kesiliyor ve bilgisayar baştan açılıyor.');
  if(event==='by_hand')return t('Somebody deletes the worker of staging by hand, without Terraform.','Jemand löscht den Worker von Staging von Hand, ohne Terraform.','Biri staging işleyicisini Terraform kullanmadan elle siliyor.');
  if(event==='destroy')return request.teardown==='empty_state'?t(`Somebody tears ${environment} down from a new computer. The setting that names the state is missing there.`,`Jemand baut ${place(environment,'it').de} von einem neuen Computer aus ab. Dort fehlt die Einstellung, die den State nennt.`,`Biri ${environment} ortamını yeni bir bilgisayardan kaldırıyor. State’in yerini söyleyen ayar orada yok.`):
    t(`Somebody tears ${environment} down with its state.`,`Jemand baut ${place(environment,'it').de} mit dem State dieser Umgebung ab.`,`Biri ${environment} ortamını, o ortamın kendi state’iyle kaldırıyor.`);
  if(event==='go_on')return t('The source offers the rest of the deliveries.','Die Quelle bietet die übrigen Lieferungen an.','Kaynak kalan teslimatları sunuyor.');
  return every(()=>String(event));
}
/** What Terraform says that it has done, in plain words. */
export function outcome({status,done,said}){
  if(status===null||status===undefined)return NOTHING;
  if(status!==0)return /is forbidden/.test(said??'')?t('Terraform stops with an error, because this key may not open the state of the folder.','Terraform bricht mit einem Fehler ab, denn dieser Schlüssel darf den State des Ordners nicht öffnen.','Terraform hatayla duruyor, çünkü bu anahtar klasörün state’ini açamıyor.'):
    t('Terraform stops with an error.','Terraform bricht mit einem Fehler ab.','Terraform hatayla duruyor.');
  if(!done)return t('Terraform ends without an error.','Terraform endet ohne Fehler.','Terraform hatasız bitiyor.');
  const [added,changed,removed]=done, parts=[[added,'adds','ergänzt','ekliyor'],[changed,'changes','ändert','değiştiriyor'],[removed,'removes','entfernt','siliyor']].filter(([count])=>count);
  if(!parts.length)return t('Terraform reports success and removes nothing.','Terraform meldet Erfolg und entfernt nichts.','Terraform başarılı olduğunu söylüyor ve hiçbir şey silmiyor.');
  return glue('Terraform ',list(parts.map(([count,en,de,tr],index)=>t(`${en} ${index?count:objectsOf(count).en}`,`${de} ${index?count:objectsOf(count).de}`,`${index?count:objectsOf(count).tr} ${tr}`))),'.');
}
/** Whether a list has lost one environment and got the other one in this step. */
function swapped(step,before){
  for(const {lines} of sheets(step,before)){
    const [old,now]=['gone','new'].map(wanted=>lines.find(({change})=>change===wanted)?.environment);
    if(old&&now&&old!==now)return t(`The list held ${old}, but the code says ${now}.`,`In der Liste stand ${place(old,'it').de}, aber der Code sagt ${place(now,'name').de}.`,`Listede ${old} vardı, ama kod ${now} diyor.`);
  }
  return NOTHING;
}
/** The accounts and rights of a room count as one thing, because nobody reads five names in a sentence. The room itself shows each of them. */
const together=all=>[...all.filter(({admin})=>!admin),...[...new Set(all.filter(({admin})=>admin).map(({change})=>change))].map(change=>({change,label:t('accounts or rights','Konten oder Rechte','hesap ya da yetki')}))];
/** What has changed in one room, as the cluster shows it. */
function changes(environment,step,before){
  const now=step.rooms[environment], old=before.rooms[environment], all=together(things(now,old)), copied=all.filter(({change})=>change==='copy'), gone=all.filter(({change})=>change==='gone'), added=all.filter(({change})=>change==='new');
  const awards=beads(now,old), lost=awards.filter(({change})=>change==='gone'), got=awards.filter(({change})=>change==='new'), total=points(sum(ledger(now))), found=[], ids=list(ledger(now).map(id).sort());
  if(gone.length)found.push(glue(t(`Gone ${place(environment,'at').en}: `,`Weg ${place(environment,'at').de}: `,`${first(place(environment,'at').tr)} silindi: `),list(gone.map(({label})=>label)),'.'));
  if(copied.length)found.push(glue(t(`Replaced ${place(environment,'at').en}: `,`Ersetzt ${place(environment,'at').de}: `,`${first(place(environment,'at').tr)} yenisiyle değişti: `),list(copied.map(({label})=>label)),'.'));
  if(lost.length){
    const names=list(lost.map(({id})=>id));
    found.push(t(`The ledger ${place(environment,'of').en} has lost ${names.en}.`,`Dem Journal ${place(environment,'of').de} ${lost.length===1?'fehlt':'fehlen'} jetzt ${names.de}.`,`${first(place(environment,'of').tr)} defterinden ${names.tr} kayboldu.`));
  }
  if(added.length&&!before.rooms[environment].worker&&now.worker&&got.length)found.push(t(`${place(environment,'name').en} stands, and its ledger holds ${ids.en}: ${total.en}.`,`${first(place(environment,'it').de)} steht, und das Journal enthält ${ids.de}: ${total.de}.`,`${place(environment,'name').tr} ortamı kuruldu ve defterinde ${ids.tr} var: ${total.tr}.`));
  else{
    if(added.length)found.push(glue(t(`New ${place(environment,'at').en}: `,`Neu ${place(environment,'at').de}: `,`${first(place(environment,'at').tr)} yeni: `),list(added.map(({label})=>label)),'.'));
    if(got.length)found.push(t(`The ledger ${place(environment,'of').en} now holds ${ids.en}: ${total.en}.`,`Im Journal ${place(environment,'of').de} stehen jetzt ${ids.de}: ${total.de}.`,`${first(place(environment,'of').tr)} defterinde artık ${ids.tr} var: ${total.tr}.`));
  }
  if(now.worker&&old.worker&&!same(now.worker,old.worker)){
    const kept=awards.length&&!lost.length&&!got.length, there=now.worker.pod===old.worker.pod;
    found.push(there?t(`A new container of the worker ${place(environment,'at').en} runs in the same pod${kept?' and still finds '+ids.en:''}.`,`Ein neuer Container des Workers ${place(environment,'at').de} läuft im selben Pod${kept?' und findet noch '+ids.de:''}.`,`${first(place(environment,'at').tr)}ki işleyici aynı pod’da yeni bir kapsayıcıyla çalışıyor${kept?`, ${ids.tr} hâlâ yerinde`:''}.`):
      t(`The worker ${place(environment,'at').en} runs in another pod${kept?' and still finds '+ids.en:''}.`,`Der Worker ${place(environment,'at').de} läuft in einem anderen Pod${kept?' und findet noch '+ids.de:''}.`,`${first(place(environment,'at').tr)}ki işleyici başka bir pod’da çalışıyor${kept?`, ${ids.tr} hâlâ yerinde`:''}.`));
  }
  return found.length?say(...found):null;
}
/** One step in a few sentences: who does what, what Terraform says, and what the cluster shows afterwards. */
export function tell(all,index,{request,datasets}={}){
  const step=all[index], before=all[index-1], doors=step.event==='theft'?tried(datasets):[], open=doors.filter(door=>door.open).length;
  const knocked=step.event!=='theft'||!doors.length?NOTHING:!doors.some(door=>door.answered)?t('No door answers.','Keine Tür antwortet.','Hiçbir kapı yanıt vermiyor.'):!open?t(`None of the ${doors.length} doors opens.`,`Keine der ${doors.length} Türen geht auf.`,`${doors.length} kapının hiçbiri açılmıyor.`):
    open===doors.length?t(`All ${doors.length} doors open.`,`Alle ${doors.length} Türen gehen auf.`,`${doors.length} kapının hepsi açılıyor.`):t(`${open} of ${doors.length} doors open.`,`${open} von ${doors.length} Türen gehen auf.`,`${doors.length} kapıdan ${open} tanesi açılıyor.`);
  if(!before)return say(action(step,request),outcome(step),t('No program runs yet.','Noch läuft kein Programm.','Henüz hiçbir program çalışmıyor.'));
  const found=ENVIRONMENTS.map(environment=>changes(environment,step,before)), other=step.environment==='staging'&&!found[0]&&found[1];
  return say(action(step,request),swapped(step,before),outcome(step),knocked,
    ...found.filter(Boolean),other?t('Production does not change.','Die Produktion ändert sich nicht.','Production ortamı değişmiyor.'):
      found.some(Boolean)?NOTHING:t('Nothing changes in the two environments.','In den beiden Umgebungen ändert sich nichts.','İki ortamda da hiçbir şey değişmiyor.'));
}
/** What a run on this computer does now. staged_rows counts the finished steps, and at the very end some rows more. */
export function progress(names,finished){
  const total=names.length;
  if(!finished)return t('A new cluster starts. No step is finished yet.','Ein neuer Cluster startet. Noch ist kein Schritt fertig.','Yeni bir küme açılıyor. Henüz biten adım yok.');
  if(!total)return t(`${finished} ${finished===1?'step is':'steps are'} finished.`,`${finished} ${finished===1?'Schritt ist':'Schritte sind'} fertig.`,`${finished} adım bitti.`);
  if(finished>=total)return t('Every step is finished. The cluster is being removed.','Alle Schritte sind fertig. Der Cluster wird abgebaut.','Bütün adımlar bitti. Küme kaldırılıyor.');
  return say(t(`${finished} of ${total} steps ${finished===1?'is':'are'} finished.`,`${finished} von ${total} Schritten ${finished===1?'ist':'sind'} fertig.`,`${total} adımdan ${finished} tanesi bitti.`),t('Now:','Jetzt:','Şimdi:'),names[finished]);
}
/** The steps of the story that a request plays. The recorded one with the same choices names them. */
export function agenda(page,request){
  const number=storyOf(page,request);
  return number<0?[]:steps(page.evidence.stories[number].datasets).map(step=>action(step,told(page,request)));
}

/* ---------- The end ---------- */

/** What judge() can find at the end of an incident, short enough for a list and with the numbers of the run. */
const ANSWERS={
  state:{both:()=>t('Both run','Beide laufen','İkisi de çalışır'),refused:()=>t('Terraform refuses','Terraform bricht ab','Terraform reddeder'),lost:()=>t('Production is gone','Produktion ist weg','Production gider')},
  theft:{nothing:()=>t('No door opens','Keine Tür geht auf','Hiçbir kapı açılmaz'),staging:()=>t('Only staging opens','Nur Staging geht auf','Yalnızca staging'),everything:()=>t('Production opens too','Auch die Produktion','Production da açılır')},
  restart:{kept:value=>t(`All ${value} points stay`,`${value} Punkte bleiben`,`${value} puan da kalır`),lost:value=>t(`Only ${value} points left`,`Nur ${value} Punkte`,`Yalnızca ${value} puan`)},
  teardown:{clean:()=>t('Nothing is left','Nichts bleibt übrig','Hiçbir şey kalmaz'),rest:()=>t('Some things stay','Ein Rest bleibt','Bir şeyler kalır'),all:()=>t('The worker goes on','Worker läuft weiter','İşleyici sürer')},
};
/** The answers of a prediction. They fit the incident, and their numbers come from the recorded stories. */
export function answers(page,incident){
  const numbers=(found)=>page.results[page.ends.findIndex(end=>end.incident===incident&&end.found===found)]?.points.staging;
  return Object.entries(ANSWERS[incident]??{}).map(([found,words])=>[found,words(numbers(found))]);
}
const FOUND={
  state:{both:t('Both environments run side by side','Beide Umgebungen laufen nebeneinander','İki ortam yan yana çalışıyor'),refused:t('Terraform refused, and production did not notice','Terraform hat abgebrochen, und die Produktion hat nichts bemerkt','Terraform reddetti ve production bir şey fark etmedi'),
    lost:t('Production is gone','Die Produktion ist weg','Production ortamı yok oldu')},
  theft:{nothing:t('No door has opened','Keine Tür ging auf','Hiçbir kapı açılmadı'),staging:t('Doors of staging have opened, but none of production','Türen von Staging gingen auf, aber keine der Produktion','Staging kapıları açıldı, production kapıları açılmadı'),
    everything:t('The doors of production have opened as well','Auch die Türen der Produktion gingen auf','Production kapıları da açıldı')},
  teardown:{clean:t('Nothing of staging is left','Von Staging ist nichts übrig','Staging ortamından hiçbir şey kalmadı'),rest:t('The worker is gone, but other things of staging are still there','Der Worker ist weg, aber anderes von Staging ist noch da','İşleyici gitti, ama staging ortamının başka parçaları duruyor'),
    all:t('The worker of staging still runs','Der Worker von Staging läuft noch','Staging işleyicisi hâlâ çalışıyor')},
};
const GOOD=['both','refused','nothing','kept','clean'];
/** The verdict in one sentence, with the numbers of this run. A changed project can end in a way that the exercise does not know. */
export function verdict({request:{incident},result:{found,right,points:shown,wanted}}){
  const own=points(shown.staging), all=points(wanted.points);
  const words=incident==='restart'&&found==='kept'?t(`All awards are there: ${own.en}`,`Alle Belohnungen sind da: ${own.de}`,`Bütün ödüller duruyor: ${own.tr}`):
    incident==='restart'&&found==='lost'?shown.staging===wanted.points?t('The awards are not the right ones','Es sind nicht die richtigen Belohnungen','Ödüller doğru olanlar değil'):
      t(`Staging shows ${own.en} instead of ${wanted.points}`,`Staging zeigt ${own.de} statt ${wanted.points}`,`Staging ${wanted.points} yerine ${own.tr} gösteriyor`):
    FOUND[incident]?.[found]??t('The story ended in another way than the exercise knows','Die Geschichte endete anders, als die Übung es kennt','Hikâye, alıştırmanın bildiğinden başka türlü bitti');
  // Each of these ends is good only while production is the same as before.
  return glue(right?'✓ ':'✗ ',words,!right&&GOOD.includes(found)?t(', but production is not as it was',', aber die Produktion ist nicht mehr wie vorher',', ama production eskisi gibi değil'):'','.');
}
export function guessed(page,{request:{incident},result:{found}},guess){
  if(!guess)return NOTHING;
  const words=answers(page,incident).find(([name])=>name===guess)?.[1];
  return !words?NOTHING:guess===found?t(' You predicted this.',' Das hast du getippt.',' Tahminin tuttu.'):t(` You predicted: ${words.en}.`,` Dein Tipp war: ${words.de}.`,` Tahminin şuydu: ${words.tr}.`);
}
/** What was wanted of each environment and what it shows. ok is null where nothing is right or wrong. */
export function report({request:{incident},steps:all,result:{found,points:shown,awards,wanted,left,production_unharmed:unharmed}}){
  const last=all.at(-1).rooms, full=t(`${awardsOf(wanted.awards).en}, ${points(wanted.points).en}`,`${awardsOf(wanted.awards).de}, ${points(wanted.points).de}`,`${awardsOf(wanted.awards).tr}, ${points(wanted.points).tr}`);
  const shows=environment=>last[environment].worker?t(`${awardsOf(awards[environment]).en}, ${points(shown[environment]).en}`,`${awardsOf(awards[environment]).de}, ${points(shown[environment]).de}`,`${awardsOf(awards[environment]).tr}, ${points(shown[environment]).tr}`):
    t('no worker','kein Worker','işleyici yok');
  const fits=environment=>Boolean(last[environment].worker)&&awards[environment]===wanted.awards&&shown[environment]===wanted.points, gone=incident==='teardown', clean=gone&&!last.staging.worker&&!left.length;
  // A power cut stops the worker of production as well. It has lost nothing, but nobody may call it untouched.
  const begun=all.find(({event,environment})=>event==='build'&&environment==='production')?.rooms.production.worker, again=begun&&last.production.worker&&!same(begun,last.production.worker);
  const kept=t('the same objects','dieselben Objekte','nesneler aynı'), restarted=t('the same objects, but its worker has started again','dieselben Objekte, aber ihr Worker ist neu gestartet','nesneler aynı, ama işleyicisi yeniden başladı');
  return [
    {environment:'production',wanted:glue(full,', ',kept),shows:glue(shows('production'),', ',unharmed?again?restarted:kept:t('not as before','nicht wie vorher','eskisi gibi değil')),ok:unharmed},
    {environment:'staging',wanted:gone?t('nothing left','nichts mehr da','hiçbir şey kalmasın'):full,shows:clean?t('nothing left','nichts mehr da','hiçbir şey kalmadı'):gone&&!last.staging.worker?t(`no worker, but ${left.length} other ${left.length===1?'thing':'things'}`,`kein Worker, aber noch ${left.length} ${left.length===1?'anderes Ding':'andere Dinge'}`,`işleyici yok, ama ${left.length} parça daha duruyor`):
      found==='refused'?t('not built yet','noch nicht gebaut','henüz kurulmadı'):shows('staging'),
      ok:gone?clean:found==='refused'?null:fits('staging')},
  ];
}

/* What a thief tries, see cluster/project/thief.py. A changed one may try other doors, and they keep their own words. */
const DOORS={
  'read the password of staging':t('Read the password of staging','Das Passwort von Staging lesen','Staging parolasını oku'),'read the state of staging':t('Read the state of staging','Den State von Staging lesen','Staging state’ini oku'),
  'read the password of production':t('Read the password of production','Das Passwort der Produktion lesen','Production parolasını oku'),'read the state of production':t('Read the state of production','Den State der Produktion lesen','Production state’ini oku'),
  'become the administrator':t('Become the administrator','Zum Administrator werden','Yönetici ol'),'start a program in staging':t('Start a program in staging','Ein Programm in Staging starten','Staging ortamında program başlat'),
  'delete the ledger of production':t('Delete the ledger of production','Das Journal der Produktion löschen','Production defterini sil'),'delete the worker of production':t('Delete the worker of production','Den Worker der Produktion löschen','Production işleyicisini sil'),
  'delete the worker of staging':t('Delete the worker of staging','Den Worker von Staging löschen','Staging işleyicisini sil'),
};
export const tried=datasets=>(datasets?.doors??[]).filter(({who})=>who==='thief').map(({door,status})=>({label:DOORS[door]??every(()=>String(door)),open:status>=200&&status<300,answered:status>0}));
/** The ledger of staging around the restart: before it, directly after it and at the end. */
export function moments({steps:all}){
  const at=all.findIndex(({event})=>String(event).startsWith('stop_'));
  if(at<1)return [];
  const row=(label,step)=>({label,awards:ledger(step.rooms.staging),disk:step.rooms.staging.disk});
  return [row(t('Before the stop','Vor dem Stopp','Durmadan önce'),all[at-1]),row(t('Directly after it','Direkt danach','Hemen ardından'),all[at]),row(t('At the end','Am Ende','En sonda'),all.at(-1))];
}
/** The step in which the incident happens: the one after which the two environments are no longer built in peace. */
export const turning=({request:{incident},steps:all})=>all.find(({event,environment})=>incident==='state'?event==='build'&&environment==='staging':!['platform','build','go_on'].includes(event));
/** The plan of Terraform in words, or why there is none. */
export function plan(step){
  if(!step?.planned)return t('There was no plan. Terraform stopped before it could compare anything.','Es gab keinen Plan. Terraform hat abgebrochen, bevor es etwas vergleichen konnte.','Plan yoktu. Terraform herhangi bir şeyi karşılaştıramadan durdu.');
  const [added,changed,removed]=step.planned;
  return t(`The plan: ${added} to add, ${changed} to change, ${removed} to destroy.`,`Der Plan: ${added} hinzufügen, ${changed} ändern, ${removed} löschen.`,`Plan: ${added} eklenecek, ${changed} değişecek, ${removed} silinecek.`);
}
/** What a teardown has left behind, by the names of the exercise. */
export const remains=({result:{left}})=>left.map(([kind,name])=>({kind,name,label:nameOf(kind,name)})).sort((a,b)=>rank(a)-rank(b));

/** What this design has cost or saved. Only for the original exercise. */
export function lesson({request:{incident,state,slip,rights,ledger:where,restart,teardown}}){
  if(incident==='state')return {
    own_state:slip?t('The mistake has happened, and it has cost nothing. The key of staging does not open the state of production, so Terraform stopped before it could touch anything.','Der Fehler ist passiert und hat nichts gekostet. Der Schlüssel von Staging öffnet den State der Produktion nicht. Darum hat Terraform abgebrochen, bevor es etwas anfassen konnte.','Hata yapıldı ve hiçbir bedeli olmadı. Staging anahtarı production state’ini açmıyor. Terraform bu yüzden hiçbir şeye dokunamadan durdu.'):
      t('Staging had a list of its own, and this list was empty. So there was nothing that Terraform could remove. Production stands in another list, and another key opens it.','Staging hatte eine eigene Liste, und die war leer. Darum gab es nichts, was Terraform entfernen konnte. Die Produktion steht in einer anderen Liste, und die öffnet ein anderer Schlüssel.','Staging ortamının kendi listesi vardı ve boştu. Bu yüzden Terraform’un silebileceği bir şey yoktu. Production başka bir listede duruyor ve onu başka bir anahtar açıyor.'),
    workspaces:slip?t('The workspace was still that of production. Terraform found production in this list and staging in the code, so it replaced one with the other. The plan had announced it, but -auto-approve asks nobody.','Es war noch der Workspace der Produktion. Terraform fand in dieser Liste die Produktion und im Code Staging. Darum hat es das eine durch das andere ersetzt. Der Plan hatte es angekündigt, aber -auto-approve fragt niemanden.','Çalışma alanı hâlâ production ortamınındı. Terraform bu listede production, kodda staging buldu ve birini ötekiyle değiştirdi. Plan bunu haber vermişti, ama -auto-approve kimseye sormaz.'):
      t('It went well, because somebody thought of the switch. The lists are apart, but the same folder and the same key open both. Try it again and forget to switch.','Es ging gut, weil jemand an den Wechsel gedacht hat. Die Listen sind getrennt, aber derselbe Ordner und derselbe Schlüssel öffnen beide. Versuch es noch einmal und vergiss den Wechsel.','İyi gitti, çünkü biri geçiş yapmayı unutmadı. Listeler ayrı, ama ikisini de aynı klasör ve aynı anahtar açıyor. Bir de geçişi unutarak dene.'),
    one_state:slip?t('With one list there is no other place to switch to, so the slip changes nothing. Terraform makes the world equal to the code. The code said staging, and production had to go.','Bei nur einer Liste gibt es keinen anderen Ort, zu dem man wechseln könnte. Der Fehler ändert darum nichts. Terraform macht die Welt so, wie der Code sie beschreibt. Der Code sagte Staging, und die Produktion musste gehen.','Tek liste varken geçilecek başka bir yer yok, bu yüzden unutmak bir şey değiştirmiyor. Terraform dünyayı koda uydurur. Kod staging dedi ve production gitmek zorunda kaldı.'):
      t('Nobody has slipped this time. Terraform makes the world equal to the code. The list held production, the code said staging, and so production had to go with its ledger.','Diesmal hat niemand einen Fehler gemacht. Terraform macht die Welt so, wie der Code sie beschreibt. In der Liste stand die Produktion, der Code sagte Staging, und so musste die Produktion mit ihrem Journal gehen.','Bu kez kimse hata yapmadı. Terraform dünyayı koda uydurur. Listede production vardı, kod staging diyordu, bu yüzden production defteriyle birlikte gitti.'),
  }[state]??NOTHING;
  if(incident==='theft')return {
    none:t('The worker asks the cluster for nothing, so it gets no key. The stranger stands inside the worker and still cannot open a door.','Der Worker will vom Cluster nichts, darum bekommt er keinen Schlüssel. Der Fremde sitzt mitten im Worker und bekommt trotzdem keine Tür auf.','İşleyicinin kümeden bir isteği yok, bu yüzden anahtarı da yok. Yabancı işleyicinin içinde, ama yine de hiçbir kapıyı açamıyor.'),
    edit:t('“edit” sounds harmless, but it reads passwords, starts programs and stops the worker. It ends at the walls of its own room, so production stays closed. The worker had needed none of it.','„edit“ klingt harmlos, aber es liest Passwörter, startet Programme und stoppt den Worker. An den Wänden des eigenen Raums ist Schluss, darum bleibt die Produktion zu. Gebraucht hätte der Worker nichts davon.','“edit” zararsız gibi duruyor, ama parola okuyor, program başlatıyor ve işleyiciyi durduruyor. Kendi odasının duvarında bitiyor, bu yüzden production kapalı kalıyor. İşleyicinin bunların hiçbirine ihtiyacı yoktu.'),
    cluster_admin:t('This right knows no walls. A stranger in staging reads the password of production and deletes its ledger. It often begins with “just to get it running”.','Dieses Recht kennt keine Wände. Ein Fremder in Staging liest das Passwort der Produktion und löscht ihr Journal. Oft fängt es an mit „nur, damit es läuft“.','Bu yetki duvar tanımıyor. Staging ortamındaki bir yabancı production parolasını okuyor ve defterini siliyor. Çoğu zaman “yeter ki çalışsın” diye başlar.'),
  }[rights]??NOTHING;
  if(incident==='restart'){
    if(where==='volume')return t('The disk belongs to the environment and not to the pod. The next worker found the ledger as the last one had left it, whatever had stopped.','Die Platte gehört zur Umgebung und nicht zum Pod. Der nächste Worker fand das Journal so vor, wie der letzte es verlassen hat, egal was stehen blieb.','Disk pod’a değil, ortama ait. Ne durursa dursun, sıradaki işleyici defteri öncekinin bıraktığı gibi buldu.');
    if(where==='empty_dir'&&restart!=='pod')return t('The folder belongs to the pod, and it is still the same pod. So the ledger is there this time. Delete the pod, and the folder goes with it.','Der Ordner gehört zum Pod, und es ist noch derselbe Pod. Darum ist das Journal diesmal da. Lösch den Pod, und der Ordner geht mit.','Klasör pod’a ait ve pod hâlâ aynı. Bu yüzden defter bu kez yerinde. Pod’u silersen klasör de onunla gider.');
    const lost=t('The source never repeats what was confirmed, so B is lost for good. A is back only because the source sent it twice. And nothing has reported an error.','Die Quelle wiederholt nichts, was bestätigt ist. B ist darum endgültig weg. A ist nur wieder da, weil die Quelle es zweimal geschickt hat. Und nirgends stand ein Fehler.','Kaynak onaylanan teslimatı tekrarlamaz, bu yüzden B artık geri gelmez. A yalnızca iki kez gönderildiği için geri geldi. Üstelik hiçbir yerde hata görünmedi.');
    return say(where==='empty_dir'?t('The folder belonged to the pod and went with it.','Der Ordner gehörte zum Pod und ging mit ihm.','Klasör pod’a aitti ve onunla gitti.'):t('The ledger lay in the container, and every start gives the worker a new one.','Das Journal lag im Container, und bei jedem Start bekommt der Worker einen neuen.','Defter kapsayıcının içindeydi ve işleyici her başlangıçta yeni bir kapsayıcı alır.'),lost);
  }
  return {
    destroy:t('The state knew all four objects, so Terraform could remove them. The data went with the ledger, so a teardown is final.','Der State kannte alle vier Objekte, darum konnte Terraform sie entfernen. Mit dem Journal gingen auch die Daten. Ein Abbau ist darum endgültig.','State dört nesneyi de biliyordu, bu yüzden Terraform hepsini silebildi. Veriler de defterle birlikte gitti. Yani kaldırmanın geri dönüşü yok.'),
    by_hand:t('Only the worker is gone. The password, the ledger and the data stay, and the state still lists a worker that nobody can find.','Nur der Worker ist weg. Passwort, Journal und Daten bleiben, und im State steht noch ein Worker, den es nicht mehr gibt.','Yalnızca işleyici gitti. Parola, defter ve veriler duruyor, state’te de artık var olmayan bir işleyici yazıyor.'),
    empty_state:t('On the new computer Terraform began with an empty list, and an empty list holds nothing to remove. “Success” only means that the list is empty now. Ask the cluster, and not the tool.','Auf dem neuen Computer begann Terraform mit einer leeren Liste, und in einer leeren Liste steht nichts, was man entfernen könnte. „Erfolg“ heißt nur, dass die Liste jetzt leer ist. Frag den Cluster und nicht das Werkzeug.','Yeni bilgisayarda Terraform boş bir listeyle başladı ve boş listede silinecek bir şey yoktur. “Başarılı” yalnızca listenin artık boş olduğunu söyler. Araca değil, kümeye sor.'),
  }[teardown]??NOTHING;
}

/** Every design of an incident with its end. Two decisions make rows and columns, one makes rows only. */
export function designs(page,request){
  const {incident}=request, [first,second]=page.belongs[incident], ends=page.ends.filter(end=>end.incident===incident), of=name=>[...new Set(ends.map(end=>end[name]))];
  const columns=second?of(second):[undefined], good=page.results.map(({right})=>right);
  return {rows:first,columns:second,values:second?columns:[],table:of(first).map(value=>({value,cells:columns.map(other=>{
    const end=ends.find(entry=>entry[first]===value&&(!second||entry[second]===other)), {found}=end, number=page.ends.indexOf(end);
    return {found,right:good[number],words:ANSWERS[incident][found](page.results[number].points.staging),chosen:request[first]===value&&(!second||request[second]===other)};
  })}))};
}
/** The file in which somebody would change the design of this run. */
export function fileOf({incident,state,rights,teardown}){
  const [shared,staging]=['designs/shared/main.tf','environments/staging/main.tf'];
  return 'project/'+({state:state==='own_state'?staging:shared,theft:{edit:'designs/edit.tf',cluster_admin:'designs/cluster_admin.tf'}[rights]??'platform/main.tf',restart:'rewards/main.tf',
    teardown:{empty_state:'designs/local_state.tf',by_hand:'rewards/main.tf'}[teardown]??staging}[incident]??staging);
}

/* ---------- The rights ---------- */

const VERBS=['get','list','create','update','patch','delete'], OBJECTS=['configmaps','secrets','persistentvolumeclaims','deployments','leases'];
/** The rights of one deployer from the recorded day: objects against verbs, and whether somebody has granted or used more. */
export function rights(page){
  const all=page.evidence.days[0].datasets.rights, own=all.filter(({who})=>who==='production'), strip=row=>JSON.stringify([row.room.replace(/-\w+$/,''),row.resource,row.verb,row.granted,row.used]);
  const verbs=[...new Set([...VERBS,...own.map(({verb})=>verb)])].filter(verb=>own.some(row=>row.verb===verb)), places=[...new Set(own.map(({room,resource})=>`${room} ${resource}`))];
  return {verbs,count:own.length,used:own.filter(({granted,used})=>granted&&used).length,
    exact:all.every(({granted,used})=>granted&&used), equal:same(own.map(strip).sort(),all.filter(({who})=>who==='staging').map(strip).sort()),
    rows:places.map(entry=>{
      const [room,resource]=entry.split(' ');
      return {room:room.replace(/-production$/,''),resource:resource.split('/').at(-1),cells:verbs.map(verb=>own.some(row=>row.room===room&&row.resource===resource&&row.verb===verb&&row.used))};
    }).sort((a,b)=>(a.room<b.room?-1:a.room>b.room?1:0)||OBJECTS.indexOf(a.resource)-OBJECTS.indexOf(b.resource))};
}
/** The line of a log that says why a run could not go on. The runner writes it last. */
export const cause=log=>String(log??'').split('\n').map(line=>line.trim()).filter(Boolean).at(-1)??'';
