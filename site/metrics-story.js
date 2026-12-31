/* Turn the reports of one run into tables and sentences, in each language. Nothing here touches the document, so Node can test it. */
import {every,glue,LANGUAGES,t} from './languages.js';

export const METRICS=['players','awards','gross_points','refunded_points','net_points'];
export const OUTCOMES={
  right:t('Both reports are right','Beide Berichte stimmen','İki rapor da doğru'),
  file:t('Only SQL is right','Nur SQL stimmt','Yalnızca SQL doğru'),
  both:t('Both are wrong, and they agree','Beide sind falsch und trotzdem gleich','İkisi de yanlış ama birbirini tutuyor'),
  apart:t('Both are wrong, and they differ','Beide sind falsch und verschieden','İkisi de yanlış ve birbirini tutmuyor'),
  sql:t('Only the file is right','Nur die Datei stimmt','Yalnızca dosya doğru'),
};
/* The ways in which the refunds can arrive, in the order in which the check has recorded them. */
export const CASES=[[true,true],[true,false],[false,true],[false,false]];
export const isDay=value=>/^\d{4}-\d\d-\d\d$/.test(value);
const month=(date,code,style)=>date.toLocaleDateString(LANGUAGES[code].locale,{month:style,timeZone:'UTC'});
/** "4 January". Whatever is no day stays as it is, because a learner can change the program. */
export const day=(value,style='long')=>!isDay(value)?every(()=>String(value??'–')):every(code=>{
  const date=new Date(value+'T00:00:00Z');
  return `${date.getUTCDate()}${code==='de'?'.':''} ${month(date,code,style)}`;
});
export const later=(value,days)=>{
  if(!isDay(value)||!Number.isInteger(days))return value;
  const date=new Date(value+'T00:00:00Z');
  date.setUTCDate(date.getUTCDate()+days);
  return Number.isNaN(date.getTime())?value:date.toISOString().slice(0,10);
};
const plural=(count,en,de,tr)=>t(`${count} ${count===1?en[0]:en[1]}`,`${count} ${count===1?de[0]:de[1]}`,`${count} ${tr}`);
export const points=value=>plural(value,['point','points'],['Punkt','Punkte'],'puan');
/** At most two digits behind the point, in the way of each language. */
export const ratio=value=>typeof value!=='number'?every(()=>'–'):every(code=>value.toLocaleString(LANGUAGES[code].locale,{maximumFractionDigits:2}));

/* ---------- Runs ---------- */

/** The evidence stores equal rows once, see pack() in metrics/acceptance.py. */
export function recorded({evidence:{pool,designs},cases,read},request){
  const {attempt,datasets}=designs.find(({request:r})=>r.day===request.day&&r.refunds===request.refunds), rows=number=>pool[number].map(place=>pool[place]);
  const number=CASES.findIndex(([split,late])=>split===request.split_refund&&late===request.late_refund), {builds:right,...raw}=cases[number];
  return {request,attempt,...raw,steps:[0,1,2+2*number,3+2*number].map((step,index)=>{
    const {cohort_day,cohort_total}=datasets.reports[step], file=datasets.exports.find(row=>row.step===step+1&&row.clock===request.clock&&row.export===request.export);
    return {build:datasets.builds[step],sql:rows(cohort_day),total:rows(cohort_total),refund:rows(datasets.reports[step].refund),right:right[index],
      file:{...read[file.text],text:pool[file.text],differences:rows(file.differences)}};
  })};
}
/** The same for a run on this computer. The host has judged it, see MetricsLab in metrics/lab.py. */
export function steps({builds,reports,exports},judged){
  return builds.map((build,index)=>{
    const file=exports.find(row=>row.step===build.step), right=judged.builds[index];
    return {build,sql:reports[index].cohort_day,total:reports[index].cohort_total,refund:reports[index].refund,right,file:{...right.files[0],text:file.text,differences:file.differences}};
  });
}
/** Whether a run on this computer used the program, the input and the choices of the exercise. Otherwise its explanations do not apply. */
export const original=({attempt:{manifest:{code,input,parameters}}},{evidence:{designs:[{attempt:{manifest}}]},choices})=>code.digest===manifest.code.digest&&
  input.digest===manifest.input.digest&&parameters.fault===manifest.parameters.fault&&choices.clock.includes(parameters.clock);

/** The rows of a report by their names. A changed program can give two rows the same name, and then both belong to it. */
const named=(rows,name)=>{
  const found=new Map();
  for(const row of rows||[])found.set(name(row),[...found.get(name(row))||[],row]);
  return found;
};
const byPlace=rows=>named(rows,({cohort_day,day_number})=>`${cohort_day}/${day_number}`);
const byCohort=rows=>named(rows,({cohort_day})=>cohort_day);
/** Each name once, whatever number of rows it has. */
const names=(by,one,other,differ)=>{
  const [first,second]=[by(one),by(other)];
  return [...new Set([...first.keys(),...second.keys()])].filter(name=>differ(first.get(name),second.get(name)));
};
const same=(one,other)=>METRICS.every(name=>one[name]===other[name]);
/** How many rows of one name have no equal row in the other report. */
const alone=(some=[],others=[],equal=same)=>{
  const rest=[...others];
  let count=0;
  for(const row of some){
    const partner=rest.findIndex(other=>equal(row,other));
    if(partner<0)count++;
    else rest.splice(partner,1);
  }
  return Math.max(count,rest.length);
};
/** The days for which two reports do not hold the same rows. */
export const apart=(one,other)=>names(byPlace,one,other,alone);

/** What the days of a report add up to. The players of day 0 are the size of the cohort. */
export function totals(rows){
  const found=new Map();
  for(const row of rows||[]){
    // Without a day 0, nobody knows the size of a cohort. SQL reports no number then, and not 0.
    const total=found.get(row.cohort_day)||{cohort_day:row.cohort_day,...Object.fromEntries(METRICS.map(name=>[name,name==='players'?null:0]))};
    for(const name of METRICS)if(name!=='players'||row.day_number===0)total[name]=(total[name]??0)+row[name];
    found.set(row.cohort_day,total);
  }
  return [...found.values()].map(total=>({...total,net_points_per_player:total.players?total.net_points/total.players:null})).sort((a,b)=>a.cohort_day<b.cohort_day?-1:1);
}
// Each side divides for itself, so the last digit of a ratio may differ.
const near=(one,other)=>one===other||typeof one==='number'&&typeof other==='number'&&Math.abs(one-other)<1e-9*Math.max(1,Math.abs(one));
/** The cohorts whose totals differ. SQL reports its totals itself, so they can be wrong although every day is right. */
export const unlike=(one,other)=>names(byCohort,one,other,(some,others)=>alone(some,others,(a,b)=>same(a,b)&&near(a.net_points_per_player,b.net_points_per_player)));
/** The same without the points per player. */
export const unlikeSums=(one,other)=>names(byCohort,one,other,alone);
// An empty value is no number, so only the other report has one there.
const numbers=(rows,name)=>{
  const found=(rows||[]).map(row=>row[name]).filter(value=>value!==null&&value!==undefined);
  return found.length?found:[null];
};
/** Whether reconcile.sql finds a difference between the rows of one name. It puts each number of SQL beside each one of the file, so an equal row that stands there twice is none. */
const differ=(some,others)=>METRICS.some(name=>numbers(some,name).some(one=>numbers(others,name).some(other=>one!==other)));
/** What the comparison of the project has to find: the days and the cohorts for which SQL and the file say something else. The file holds no points per player, so nobody compares them. */
export const between=({sql,total,file})=>({days:names(byPlace,sql,file.rows,differ),cohorts:names(byCohort,total,totals(file.rows),differ)});
export function outcome(step){
  const {sql,total,file,right}=step, {days,cohorts}=between(step), agree=file.rows&&!days.length&&!cohorts.length;
  const wrong=[apart(sql,right.cohort_day).length>0||unlike(total,right.cohort_total).length>0,!file.rows||apart(file.rows,right.cohort_day).length>0];
  return wrong[0]?!wrong[1]?'sql':agree?'both':'apart':wrong[1]?'file':'right';
}

/** Whether a cohort has the right total although some of its days are wrong. */
export const hidden=({sql,total,file,right})=>[[sql,total],[file.rows,totals(file.rows)]].some(([rows,sums])=>rows&&right.cohort_total.some(truth=>{
  const its=list=>list.filter(row=>row.cohort_day===truth.cohort_day);
  return !unlike(its(sums),[truth]).length&&apart(its(rows),its(right.cohort_day)).length>0;
}));

/* ---------- The two tables ---------- */

/**
 * Both reports after one build, with a row for each cohort and a column for each calendar day. All builds of a run share the
 * rows and columns, so nothing moves from one step to the next.
 */
export function grids(all,index){
  const rows=all.flatMap(({sql,file,right})=>[...sql,...(file.rows||[]),...right.cohort_day]);
  const cohorts=[...new Set(rows.map(({cohort_day})=>cohort_day))].sort(), days=[...new Set(rows.map(row=>later(row.cohort_day,row.day_number)))].sort();
  const read=(step,name)=>(name==='sql'?step?.sql:step?.file.rows)||[], step=all[index];
  return {days,reports:['sql','file'].map(name=>{
    const now=read(step,name), before=read(all[index-1],name), other=read(step,name==='sql'?'file':'sql');
    return {name,cohorts:cohorts.map(cohort=>{
      const cells=days.map(date=>{
        const [found,theirs,truth,old]=[now,other,step.right.cohort_day,before].map(rows=>rows.filter(row=>row.cohort_day===cohort&&later(cohort,row.day_number)===date));
        const [first]=[...found,...theirs,...truth,...old];
        return first?{number:first.day_number,rows:found,fresh:found.length>0&&apart(found,old).length>0,differs:names(byPlace,found,theirs,differ).length>0,wrong:apart(found,truth).length>0}:null;
      });
      // Everybody was there on day 0. Rows that say the same say it once.
      const [size,...others]=new Set(now.filter(row=>row.cohort_day===cohort&&row.day_number===0).map(({players})=>players??'–'));
      return {cohort,players:others.length?[size,...others].join(' + '):size,cells};
    })};
  })};
}

/** The awards and refunds that a build finds in its loads. */
export function arrivals({fct_award,arrived=fct_award,refund},all,index){
  const {first_load,last_load}=all[index].build, inside=({load})=>load>=first_load&&load<=last_load;
  const state=(step,{refund_id,event_id,points})=>step?.refund.find(row=>row.refund_id===refund_id&&row.event_id===event_id&&row.points===points)?.state;
  const refunds=refund.map(row=>({...row,state:state(all[index],row)??row.state,waited:!inside(row)&&state(all[index-1],row)==='no award'}));
  return {first_load,last_load,awards:arrived.filter(inside),refunds:refunds.filter(row=>inside(row)||row.waited&&row.state==='counts')};
}

/* ---------- Sentences ---------- */

export const NOTHING=every(()=>'');
export const list=names=>{
  const joined=and=>names.length<2?names.join():names.slice(0,-1).join(', ')+and+names.at(-1);
  return t(joined(' and '),joined(' und '),joined(' ve '));
};
const pick=(words,code)=>words[code]??words.en;

/** The points that are left on a day, for the table and for the sentences. A changed program can put a day into two rows, or report no number. */
export const left=rows=>rows.map(({net_points})=>String(net_points??'–').replace('-','−')).join(' + ')||'–';
function changed(all,index){
  const [old,current]=[all[index-1].sql,all[index].sql], [before,now]=[old,current].map(byPlace), older=[...before].filter(([name,rows])=>alone(rows,now.get(name)));
  if(!older.length)return now.size>before.size?t('In SQL, only new days are added.','In SQL kommen nur neue Tage dazu.','SQL’de yalnızca yeni günler ekleniyor.'):
    t('SQL shows the same days as before.','SQL zeigt dieselben Tage wie vorher.','SQL öncekiyle aynı günleri gösteriyor.');
  const gone=[...new Set(old.map(row=>row.cohort_day))].filter(cohort=>!current.some(row=>row.cohort_day===cohort));
  if(gone.length){
    const names=every(code=>pick(list(gone.map(cohort=>day(cohort)[code])),code));
    return gone.length===1?t(`The cohort of ${names.en} disappears from SQL.`,`Die Kohorte vom ${names.de} verschwindet aus SQL.`,`${names.tr} kohortu SQL’den kayboluyor.`):
      t(`The cohorts of ${names.en} disappear from SQL.`,`Die Kohorten vom ${names.de} verschwinden aus SQL.`,`${names.tr} kohortları SQL’den kayboluyor.`);
  }
  if(older.length>1)return t(`SQL changes ${older.length} cells that it has shown before.`,`SQL ändert ${older.length} Felder, die es schon gezeigt hat.`,`SQL daha önce gösterdiği ${older.length} hücreyi değiştiriyor.`);
  const [[name,rows]]=older, [row]=rows, cohort=day(row.cohort_day), date=day(later(row.cohort_day,row.day_number)), is=left(now.get(name)||[]), was=left(rows);
  if(!now.has(name))return t(`SQL no longer shows ${date.en} in the cohort of ${cohort.en}.`,`SQL zeigt den ${date.de} in der Kohorte vom ${cohort.de} nicht mehr.`,`SQL artık ${cohort.tr} kohortunda ${date.tr} gününü göstermiyor.`);
  if(is===was)return t(`SQL changes a day that it has shown before: ${date.en} in the cohort of ${cohort.en}. The points that are left stay the same.`,
    `SQL ändert einen Tag, den es schon gezeigt hat: den ${date.de} in der Kohorte vom ${cohort.de}. Die übrigen Punkte bleiben gleich.`,
    `SQL daha önce gösterdiği bir günü değiştiriyor: ${cohort.tr} kohortunda ${date.tr}. Kalan puan aynı kalıyor.`);
  return t(`SQL changes a day that it has shown before: the cohort of ${cohort.en} has ${is} instead of ${was} points left from ${date.en}.`,
    `SQL ändert einen Tag, den es schon gezeigt hat: Der Kohorte vom ${cohort.de} bleiben vom ${date.de} noch ${is} statt ${was} Punkte.`,
    `SQL daha önce gösterdiği bir günü değiştiriyor: ${cohort.tr} kohortunun ${date.tr} gününden kalan puanı ${was} değil, ${is}.`);
}
function compared(step){
  if(!step.file.rows)return t('Nobody can read the file.','Die Datei kann niemand lesen.','Dosyayı kimse okuyamıyor.');
  const {days,cohorts}=between(step), count=days.length, sums=cohorts.length;
  return !count?sums?t(`The file has the same days, but SQL reports other totals for ${sums} ${sums===1?'cohort':'cohorts'}.`,`Die Datei hat dieselben Tage, aber SQL meldet für ${sums} ${sums===1?'Kohorte':'Kohorten'} andere Summen.`,`Dosyada günler aynı, ama SQL ${sums} kohort için başka toplam veriyor.`):
    t('The file says the same.','Die Datei sagt dasselbe.','Dosya da aynısını söylüyor.'):
    t(`The file differs from SQL in ${count} ${count===1?'cell':'cells'}.`,`Die Datei weicht in ${count} ${count===1?'Feld':'Feldern'} von SQL ab.`,`Dosya ${count} hücrede SQL’den farklı.`);
}
/** One step in a few sentences: what the build reads, what it changes in SQL, and whether the file says the same. */
export function told(all,index){
  const {build}=all[index], {build:number,first_load:a,last_load:b}=build;
  const reads=a===b?t(`Build ${number} reads load ${a}.`,`Build ${number} liest Load ${a}.`,`${number}. derleme ${a} numaralı yüklemeyi okuyor.`):
    t(`Build ${number} reads loads ${a} to ${b}.`,`Build ${number} liest die Loads ${a} bis ${b}.`,`${number}. derleme ${a}–${b} numaralı yüklemeleri okuyor.`);
  const change=index?changed(all,index):t('Both reports begin here.','Beide Berichte fangen hier an.','İki rapor da burada başlıyor.');
  return glue(reads,' ',change,' ',compared(all[index]));
}

/** Questions that a team can ask although nobody hands it the right numbers, and what they find after the last build. */
export function answers(step){
  const {build:{failed_tests:failed},file}=step, {days,cohorts}=between(step), count=days.length, sums=cohorts.length, test=(name,fine,problem)=>failed.includes(name)?{ok:false,text:problem}:{ok:true,text:fine};
  return [
    [t('Do SQL and the file say the same?','Sagen SQL und die Datei dasselbe?','SQL ile dosya aynı şeyi mi söylüyor?'),
      !file.rows?{ok:false,text:t('The file cannot be read','Die Datei ist nicht lesbar','Dosya okunamıyor')}:
        count?{ok:false,text:t(`They differ in ${count} ${count===1?'cell':'cells'}`,`Sie unterscheiden sich in ${count} ${count===1?'Feld':'Feldern'}`,`${count} hücrede farklılar`)}:
          sums?{ok:false,text:t(`The same on every day, but the totals of ${sums} ${sums===1?'cohort':'cohorts'} differ`,`An jedem Tag dasselbe, aber die Summen von ${sums} ${sums===1?'Kohorte':'Kohorten'} unterscheiden sich`,`Her gün aynı, ama ${sums} kohortun toplamı farklı`)}:
            {ok:true,text:t('The same on every day and in every total','An jedem Tag und in jeder Summe dasselbe','Her günde ve her toplamda aynı')}],
    [t('Do all awards and points add up to those of the star schema?','Ergeben alle Belohnungen und Punkte zusammen die des Sternschemas?','Bütün ödül ve puanların toplamı yıldız şemadakiyle aynı mı?'),
      test('cohorts_add_up',t('The sums are the same','Die Summen sind gleich','Toplamlar aynı'),t('The sums differ','Die Summen unterscheiden sich','Toplamlar farklı'))],
    [t('Does each cohort have as many players as started on its day?','Hat jede Kohorte so viele Spieler, wie an ihrem Tag angefangen haben?','Her kohortun oyuncu sayısı, o gün başlayanların sayısıyla aynı mı?'),
      test('cohorts_start_with_the_first_award',t('Each cohort does','Ja, jede','Evet, hepsinde aynı'),t('A cohort has another number of players','Eine Kohorte hat eine andere Zahl von Spielern','Bir kohortun oyuncu sayısı farklı'))],
    [t('Does each day lose what refunds have taken from its awards?','Verliert jeder Tag, was Erstattungen seinen Belohnungen genommen haben?','Her gün, kendi ödüllerinden iade edilen kadar mı puan kaybediyor?'),
      test('refunds_stay_on_the_day_of_their_award',t('Each day does','Ja, jeder','Evet, hepsi'),t('A day loses other points than its awards','Ein Tag verliert andere Punkte als seine Belohnungen','Bir günün kaybı, ödüllerinden iade edilenden farklı'))],
  ];
}
const ASKED=['cohorts_add_up','cohorts_start_with_the_first_award','refunds_stay_on_the_day_of_their_award'];
/** What the four answers mean together. A changed program can also fail a test that no question asks for. */
export function lesson(run){
  const last=run.steps.at(-1), found=outcome(last), noticed=answers(last).filter(([,{ok}])=>!ok).length, [compare]=answers(last)[0].slice(1);
  const others=last.build.failed_tests.filter(name=>!ASKED.includes(name)).join(', ');
  if(!noticed&&others)return glue(found==='right'?t('Both reports fit the raw rows. ','Beide Berichte passen zu den Rohdaten. ','İki rapor da ham satırlara uyuyor. '):'',
    t(`Only another test of the project finds a problem: ${others}.`,`Nur ein anderer Test des Projekts findet ein Problem: ${others}.`,`Yalnızca projenin başka bir testi sorun buluyor: ${others}.`));
  return others?glue(meaning(found,noticed,compare.ok,true),' ',t(`Another test of the project fails as well: ${others}.`,`Ein anderer Test des Projekts schlägt auch fehl: ${others}.`,`Projenin başka bir testi de başarısız: ${others}.`)):meaning(found,noticed,compare.ok,false);
}
function meaning(found,noticed,agree,others){
  if(found==='right')return noticed?t('Something is noticed although both reports are right.','Etwas fällt auf, obwohl beide Berichte stimmen.','İki rapor da doğru olduğu hâlde bir şey göze çarpıyor.'):
    t('Nothing is noticed, and nothing is wrong.','Nichts fällt auf, und nichts ist falsch.','Hiçbir şey göze çarpmıyor, yanlış olan da yok.');
  if(!noticed)return t('Nobody would have noticed.','Das hätte niemand bemerkt.','Bunu kimse fark etmezdi.');
  if(agree)return glue(found==='sql'?t('Comparing the two reports finds nothing, although SQL has a mistake that the file does not have.','Der Vergleich der beiden Berichte findet nichts, obwohl SQL einen Fehler hat, den die Datei nicht hat.','İki raporu karşılaştırmak bir şey bulmuyor, oysa SQL’de dosyada olmayan bir hata var.'):
    t('Comparing the two reports finds nothing, because both read the same definition and make the same mistake.','Der Vergleich der beiden Berichte findet nichts, denn beide lesen dieselbe Definition und machen denselben Fehler.','İki raporu karşılaştırmak bir şey bulmuyor, çünkü ikisi de aynı tanımı okuyor ve aynı hatayı yapıyor.'),' ',
  others?t('The questions about the star schema find it.','Die Fragen an das Sternschema finden ihn.','Hatayı yıldız şemaya sorulan sorular buluyor.'):
    t('Only the questions about the star schema find it.','Nur die Fragen an das Sternschema finden ihn.','Hatayı yalnızca yıldız şemaya sorulan sorular buluyor.'));
  if(found==='sql')return t('The comparison finds a difference, and this time SQL is wrong and not the file.','Der Vergleich findet einen Unterschied, und diesmal ist SQL falsch und nicht die Datei.','Karşılaştırma bir fark buluyor ve bu kez yanlış olan dosya değil, SQL.');
  return found==='file'?t('The comparison is enough here, because only the file is wrong.','Hier reicht der Vergleich, denn nur die Datei ist falsch.','Burada karşılaştırma yetiyor, çünkü yalnızca dosya yanlış.'):
    t('The comparison finds a difference. But both reports are wrong, so repairing the file would not be enough.','Der Vergleich findet einen Unterschied. Aber beide Berichte sind falsch, darum würde es nicht reichen, die Datei zu reparieren.',
      'Karşılaştırma bir fark buluyor. Ama iki rapor da yanlış, bu yüzden yalnızca dosyayı onarmak yetmezdi.');
}

/** What each decision has cost, or why its mistake does not show yet. Only for the original exercise. */
export function decisions({request:{day:zone,refunds,export:mode,clock,split_refund:split,late_refund:late}}){
  // The day of award D in the file.
  const away=clock==='istanbul', old=zone==='session'&&away?5:4;
  return [
    zone==='utc'?[t('UTC day','UTC-Tag','UTC günü'),t('The day of an award does not depend on the computer that asks. Award D from 23:59:30 belongs to 4 January.','Der Tag einer Belohnung hängt nicht vom Computer ab, der fragt. Belohnung D von 23:59:30 gehört zum 4. Januar.','Ödülün günü, soran bilgisayara bağlı değil. 23:59:30’daki D ödülü 4 Ocak’a ait.')]:
      [t('Day of the session','Tag der Session','Oturumun günü'),away?t('The expression names UTC, but the cast asks the computer for its own day. In Istanbul it is already 02:59:30 on 5 January. So as long as award D counts, the file gives it another day than SQL, and player 5 another cohort.','Der Ausdruck nennt UTC, aber der Cast fragt den Computer nach seinem eigenen Tag. In Istanbul ist es schon der 5. Januar, 02:59:30. Solange Belohnung D zählt, steht sie darum in der Datei an einem anderen Tag als in SQL, und Spieler 5 in einer anderen Kohorte.','İfadede UTC yazıyor, ama tarihe çevirme işlemi bilgisayara kendi gününü soruyor. İstanbul’da saat artık 5 Ocak 02:59:30. Bu yüzden D ödülü sayıldığı sürece dosyada SQL’dekinden başka bir günde, 5 numaralı oyuncu da başka bir kohortta.'):
        t('The expression gives the day of the computer that asks. Today this computer runs on UTC, so this mistake does not show.','Der Ausdruck liefert den Tag des Computers, der fragt. Heute läuft dieser Computer mit UTC, darum fällt dieser Fehler nicht auf.','İfade, soran bilgisayarın gününü veriyor. Bugün o bilgisayar UTC ile çalıştığı için bu hata görünmüyor.')],
    {
      award_day:[t('Refund on the day of its award','Erstattung am Tag der Belohnung','İade ödülünün gününde'),late?t('The refund of award D arrives four days late and still lowers the day of its award. An old report has to change.','Die Erstattung von Belohnung D kommt vier Tage zu spät und senkt trotzdem den Tag ihrer Belohnung. Ein alter Bericht muss sich ändern.','D ödülünün iadesi dört gün geç geliyor ve yine de ödülünün gününü düşürüyor. Eski bir raporun değişmesi gerekiyor.'):t('Every refund lowers the day on which its award was earned.','Jede Erstattung senkt den Tag, an dem ihre Belohnung verdient wurde.','Her iade, ödülünün kazanıldığı günü düşürüyor.')],
      arrival_day:[t('Refund on the day it arrives','Erstattung am Tag der Ankunft','İade geldiği günde'),late?t('In SQL the total of the cohort is still right. But 4 January keeps 4 points that nobody has any more, and 8 January loses points that it never had.','In SQL stimmt die Summe der Kohorte noch. Aber der 4. Januar behält 4 Punkte, die niemand mehr hat, und der 8. Januar verliert Punkte, die er nie hatte.','SQL’de kohortun toplamı hâlâ doğru. Ama 4 Ocak artık kimsede olmayan 4 puanı koruyor, 8 Ocak ise hiç sahip olmadığı puanları kaybediyor.'):t('Every refund has arrived on the day of its award, so this mistake does not show.','Jede Erstattung kam am Tag ihrer Belohnung an, darum fällt dieser Fehler nicht auf.','Her iade ödülüyle aynı gün geldiği için bu hata görünmüyor.')],
      join_first:[t('Join every part','Jeden Teil verknüpfen','Her parçayı bağla'),split?t('Award H meets two refunds in the join and counts twice, so its cohort shows 10 points too many. Add up the parts before the join.','Belohnung H trifft im Join auf zwei Erstattungen und zählt doppelt. Ihre Kohorte zeigt darum 10 Punkte zu viel. Zähle die Teile vor dem Join zusammen.','H ödülü birleştirmede iki iadeyle eşleşiyor ve iki kez sayılıyor. Kohortu bu yüzden 10 puan fazla gösteriyor. Parçaları birleştirmeden önce topla.'):t('Every award has one refund at most, so the join repeats nothing and this mistake does not show.','Zu jeder Belohnung gibt es höchstens eine Erstattung. Der Join wiederholt darum nichts, und dieser Fehler fällt nicht auf.','Her ödülün en fazla bir iadesi var. Birleştirme bu yüzden hiçbir şeyi tekrarlamıyor ve bu hata görünmüyor.')],
      drop_award:[t('Leave out refunded awards','Erstattete Belohnungen weglassen','İade edilen ödülü at'),late?t('Award D is gone as if it had never happened. For SQL, player 5 now starts on 6 January, and the cohort of 4 January disappears.','Belohnung D ist weg, als hätte es sie nie gegeben. Für SQL fängt Spieler 5 jetzt am 6. Januar an, und die Kohorte vom 4. Januar verschwindet.','D ödülü hiç olmamış gibi siliniyor. SQL’e göre 5 numaralı oyuncu artık 6 Ocak’ta başlıyor ve 4 Ocak kohortu kayboluyor.'):t('No award was taken back completely, so this mistake does not show.','Keine Belohnung wurde ganz erstattet, darum fällt dieser Fehler nicht auf.','Hiçbir ödül tamamen iade edilmediği için bu hata görünmüyor.')],
    }[refunds]??[every(()=>String(refunds)),NOTHING],
    mode==='replace'?[t('Write every row again','Jede Zeile neu schreiben','Her satırı yeniden yaz'),zone==='session'&&away?t('The file holds every row of this build, but with the days of its own computer.','Die Datei enthält jede Zeile dieses Builds, aber mit den Tagen ihres eigenen Computers.','Dosyada bu derlemenin bütün satırları var, ama kendi bilgisayarının günleriyle.'):
      t('No row of the file is older than this build.','Keine Zeile der Datei ist älter als dieser Build.','Dosyadaki hiçbir satır bu derlemeden eski değil.')]:
      [t('Add only new days','Nur neue Tage anhängen','Yalnızca yeni günleri ekle'),late&&refunds!=='arrival_day'?t(`${old} January is long written, so the late refund does not change it any more. The number of the build beside the row shows how old it is.`,`Der ${old}. Januar steht längst in der Datei, darum ändert ihn die späte Erstattung nicht mehr. Die Nummer des Builds neben der Zeile zeigt, wie alt sie ist.`,`${old} Ocak çoktan yazıldı, bu yüzden geç iade onu artık değiştirmiyor. Satırın yanındaki derleme numarası ne kadar eski olduğunu gösteriyor.`):
        t('No day changes after it was written, so this mistake does not show.','Kein Tag ändert sich, nachdem er geschrieben wurde, darum fällt dieser Fehler nicht auf.','Yazıldıktan sonra hiçbir gün değişmediği için bu hata görünmüyor.')],
  ];
}

/** All 16 designs with the surprises of a run. */
export function designMap({outcomes,choices},request){
  const surprises=['clock','split_refund','late_refund'], here=outcomes.filter(row=>surprises.every(name=>row[name]===request[name]));
  return Object.keys(choices.refunds).map(refunds=>({refunds,cells:Object.keys(choices.day).flatMap(day=>choices.export.map(mode=>{
    const {found}=here.find(row=>row.refunds===refunds&&row.day===day&&row.export===mode);
    return {found,day,mode,chosen:request.refunds===refunds&&request.day===day&&request.export===mode};
  }))}));
}

/* ---------- The own query ---------- */

/** The SQL of the chosen definition without dbt, so that it runs in this browser. The database of a browser knows no time zones. */
export function query(files,choices,{day,refunds,build=4}){
  const file=(target,choice)=>files[choice?.[target]??target], model='models/metrics/cohort_day.sql';
  const text=file(model,choices.refunds[refunds])??'', known=day==='utc'?file('macros/day_of.sql')??'':files['macros/day_of.sql']??'';
  const body=/%\}([^]*?)\{%-?\s*endmacro/.exec(known.replace(/\{#[^]*?#\}/g,''))?.[1].trim()??'cast({{ moment }} as date)';
  return text.replace(/\{\{\s*day_of\('([^']+)'\)\s*\}\}/g,(_,moment)=>body.replace(/\{\{\s*moment\s*\}\}/g,moment))
    .replace(/\{\{\s*ref\('(\w+)'\)\s*\}\}/g,'$1').replace(/\{\{\s*var\('build'\)\s*\}\}/g,String(build)).trim();
}
const literal=value=>value===null||value===undefined?'NULL':typeof value==='number'?String(value):"'"+String(value).replaceAll("'","''")+"'";
/** Statements that fill the tables which the query reads. */
export function tables({fct_award,refund}){
  const fill=(name,columns,rows)=>[`CREATE TABLE ${name} (${Object.entries(columns).map(([column,type])=>column+' '+type).join(', ')})`,
    ...(rows.length?[`INSERT INTO ${name} VALUES ${rows.map(row=>`(${Object.keys(columns).map(column=>literal(row[column])).join(', ')})`).join(', ')}`]:[])];
  return [...fill('fct_award',{event_id:'VARCHAR',player:'INTEGER',points:'BIGINT',event_time:'TIMESTAMP',date_key:'DATE'},fct_award.map(row=>({...row,event_time:row.event_time.replace('Z','')}))),
    ...fill('refund',{refund_id:'VARCHAR',event_id:'VARCHAR',points:'BIGINT',refunded_at:'TIMESTAMP',ingested_at:'TIMESTAMP',state:'VARCHAR'},
      refund.map(row=>({...row,refunded_at:row.refunded_at.replace('Z',''),ingested_at:row.ingested_at.replace('Z','')})))];
}
/** Compare the answer of an own query with the right rows. It needs the columns of the report, in any order. */
export function check({columns,rows},right){
  const missing=['cohort_day','day_number',...METRICS].filter(name=>!columns.includes(name));
  if(missing.length)return {ok:false,text:t(`These columns are missing: ${missing.join(', ')}.`,`Diese Spalten fehlen: ${missing.join(', ')}.`,`Şu sütunlar eksik: ${missing.join(', ')}.`)};
  // The values come as text. JavaScript would read an empty one as 0.
  const number=value=>/^-?\d+(\.\d+)?$/.test(value)?Number(value):NaN;
  const found=rows.map(row=>Object.fromEntries(columns.map((name,index)=>[name,name==='cohort_day'?String(row[index]):number(row[index])])));
  const [mine,theirs]=[found,right].map(byPlace), wrong=apart(found,right).reduce((count,name)=>count+alone(mine.get(name),theirs.get(name)),0);
  return wrong?{ok:false,text:t(`${wrong} ${wrong===1?'row is':'rows are'} not right yet.`,`${wrong} ${wrong===1?'Zeile stimmt':'Zeilen stimmen'} noch nicht.`,`${wrong} satır henüz doğru değil.`)}:
    {ok:true,text:right.length===1?t('The only row is right.','Die einzige Zeile stimmt.','Tek satır doğru.'):t(`Every one of the ${right.length} rows is right.`,`Jede der ${right.length} Zeilen stimmt.`,`${right.length} satırın hepsi doğru.`)};
}
/** The line of a log that names the error. */
export const cause=log=>log.split('\n').findLast(line=>/^[\w.]*(Error|Exception): /.test(line))||'';
