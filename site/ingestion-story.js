/* Turn the rows of one run into steps, sentences and tables, in each language. Nothing here touches the document, so Node can test it. */
import {every,glue,t} from './languages.js';

const NOTHING=every(()=>'');
export const ORDERS={after_data:t('After the data','Nach den Daten','Veriden sonra'),with_data:t('One transaction','Eine Transaktion','Tek işlem'),before_data:t('Before the data','Vor den Daten','Veriden önce')};
export const OUTCOMES={
  exact:t('Every award exactly once','Jede Belohnung genau einmal','Her ödül tam bir kez'),
  missing:t('An award is missing','Eine Belohnung fehlt','Bir ödül eksik'),
  duplicated:t('An award counts more than once','Eine Belohnung zählt mehrfach','Bir ödül birden çok kez sayılıyor'),
  both:t('One award is missing and another counts more than once','Eine Belohnung fehlt und eine andere zählt mehrfach','Bir ödül eksik, bir başkası birden çok kez sayılıyor'),
  wrong:t('The result differs from the full pass','Das Ergebnis weicht vom vollständigen Durchgang ab','Sonuç, kaynağı baştan sona okuyunca çıkandan farklı'),
};
/** The names as a sentence has them: "A, B and C". Without a name it says the other words. */
export const list=(names,otherwise=NOTHING)=>{
  const joined=and=>names.length<2?names.join():names.slice(0,-1).join(', ')+and+names.at(-1);
  return names.length?t(joined(' and '),joined(' und '),joined(' ve ')):otherwise;
};
export const times=names=>names.reduce((seen,name)=>({...seen,[name]:(Object.hasOwn(seen,name)?seen[name]:0)+1}),{});
export const outcome=({exactly_once,missing,duplicated})=>exactly_once?'exact':missing.length?duplicated.length?'both':'missing':duplicated.length?'duplicated':'wrong';
const seconds=value=>t(value.toFixed(2)+' s',value.toFixed(2).replace('.',',')+' s',value.toFixed(2).replace('.',',')+' sn');
const place=cursor=>Number(cursor.split('-')[1]||0); // "after-2" names a place in the feed.

export function story({request:{save_cursor:order},datasets},feed){
  // Show the points that the database published. An award that it withdrew again came from the first version of its event.
  const points=Object.fromEntries([...[...feed].reverse(),...(datasets.awards||[])].map(row=>[row.event_id,row.points]));
  const conflicts=new Set((datasets.quarantine||[]).map(row=>row.event_id)), versions=new Map(); // of each event on saved pages
  let number=0, saved=[], cursor='', service=t('Waiting','Wartet','Bekliyor'), worker=NOTHING, held=[], page=[], killed=false, between=false, status=0, refused=null;
  const quarantined=id=>conflicts.has(id)&&!saved.includes(id)&&versions.get(id)?.size>1;
  const stateOf=(row,index)=>{
    const id=row.event_id, kept=versions.get(id);
    // A killed worker may have saved a page that it could not report any more. Then only the database knows the event.
    return saved.includes(id)&&(!kept||kept.has(payload(row)))?'stored':quarantined(id)&&kept.has(payload(row))?'quarantined':index<place(cursor)?'missing':'';
  };
  const still=()=>cursor?t(`The cursor still says ${cursor}.`,`Der Cursor steht immer noch auf ${cursor}.`,`Yer imi hâlâ ${cursor} diyor.`):t('There is still no cursor.','Es gibt immer noch keinen Cursor.','Hâlâ yer imi yok.');
  const steps=[];
  for(const row of datasets.timeline){
    // In Turkish the verb belongs to the place: a cursor lets somebody go on, and without one they begin.
    const from=cursor?t(cursor,`ab ${cursor}`,`${cursor} noktasından devam ediyor`):t('the start of the feed','von vorn','kaynağın başından başlıyor');
    let lane=row.actor, state='active', told;
    if(row.event==='start'){
      worker=t(`Worker ${++number} continues at ${from.en}`,`Worker ${number} liest den Feed ${from.de}`,`${number}. işçi ${from.tr}`);
      told=number===1?t('Worker 1 starts. The database holds no cursor, so it begins at the start of the feed.','Worker 1 startet. In der Datenbank steht kein Cursor, also liest er den Feed von vorn.','1. işçi başlıyor. Veritabanında yer imi yok, bu yüzden kaynağı en baştan okuyor.'):
        killed?t(`Worker ${number} takes over. It knows only what the database holds, so it continues at ${from.en}.`,`Worker ${number} übernimmt. Er kennt nur, was in der Datenbank steht, also liest er den Feed ${from.de}.`,`${number}. işçi devralıyor. Yalnızca veritabanında yazanı biliyor, bu yüzden ${from.tr}.`):
        t(`The next scheduled sync starts as worker ${number} and continues at ${from.en}.`,`Der nächste geplante Sync startet als Worker ${number} und liest den Feed ${from.de}.`,`Zamanlanmış sıradaki eşitlemeyi ${number}. işçi yapıyor ve ${from.tr}.`);
      killed=false;
    }else if(row.event==='answer'&&row.status===200&&row.fault!=='cut_off'){
      const ids=list(row.deliveries), events=`${ids.tr} ${row.deliveries.length>1?'olaylarını':'olayını'}`, again=['repeated_page','older_page'].includes(row.fault);
      const pause=refused===null?null:seconds((row.at_ms-refused)/1000), late=pause?t(` This request came ${pause.en} after the refusal.`,` Diese Anfrage kam ${pause.de} nach der Ablehnung.`,` Bu istek ret yanıtından ${pause.tr} sonra geldi.`):NOTHING;
      refused=null;
      held=row.deliveries;
      page=feed.slice(place(row.next_cursor)-held.length,place(row.next_cursor));
      service=t(`Request ${row.request}: ${ids.en||'an empty page'}${again?' again':''}`,`Anfrage ${row.request}: ${again?'noch einmal ':''}${ids.de||'eine leere Seite'}`,`${row.request}. istek: ${again?'yine ':''}${ids.tr||'boş sayfa'}`);
      worker=held.length?t(`Worker ${number} holds ${ids.en} in memory`,`Worker ${number} hält ${ids.de} im Arbeitsspeicher`,`${number}. işçi ${events} bellekte tutuyor`):t(`Worker ${number} has nothing to save`,`Worker ${number} hat nichts zu speichern`,`${number}. işçinin kaydedeceği bir şey yok`);
      told=!held.length?t(`Request ${row.request} continues at ${from.en} and gets an empty page.`,`Anfrage ${row.request} liest den Feed ${from.de} und bekommt eine leere Seite.`,`${row.request}. istek ${from.tr} ve boş bir sayfa alıyor.`):
        again?t(`Request ${row.request} continues at ${from.en}, but the service sends ${ids.en} again.`,`Anfrage ${row.request} liest den Feed ${from.de}, aber der Dienst schickt noch einmal ${ids.de}.`,`${row.request}. istek ${from.tr}, ama servis ${events} yeniden gönderiyor.`):
        t(`Request ${row.request} returns ${ids.en}. The next cursor is ${row.next_cursor}.${late.en}`,`Anfrage ${row.request} liefert ${ids.de}. Der nächste Cursor ist ${row.next_cursor}.${late.de}`,`${row.request}. istek ${events} getiriyor. Sıradaki yer imi ${row.next_cursor}.${late.tr}`);
    }else if(row.event==='answer'){
      const cut=row.fault==='cut_off';
      refused=row.at_ms;
      state='stopped';
      service=t(`Request ${row.request}: ${cut?'broken off':'HTTP '+row.status}`,`Anfrage ${row.request}: ${cut?'abgebrochen':'HTTP '+row.status}`,`${row.request}. istek: ${cut?'yarıda kesildi':'HTTP '+row.status}`);
      told=cut?t(`The service breaks off its answer to request ${row.request}.`,`Der Dienst bricht seine Antwort auf Anfrage ${row.request} mittendrin ab.`,`Servis ${row.request}. isteğin yanıtını yarıda kesiyor.`):
        t(`The service refuses request ${row.request} with HTTP ${row.status}${row.retry_after?` and asks the worker to wait ${row.retry_after} s`:''}.`,
          `Der Dienst lehnt Anfrage ${row.request} mit HTTP ${row.status} ab${row.retry_after?` und bittet den Worker, ${row.retry_after} s zu warten`:''}.`,
          `Servis ${row.request}. isteği HTTP ${row.status} ile reddediyor${row.retry_after?` ve işçiden ${row.retry_after} sn beklemesini istiyor`:''}.`);
    }else if(row.event==='wait'){
      const pause=seconds(row.seconds);
      worker=t(`Worker ${number} waits ${pause.en}`,`Worker ${number} wartet ${pause.de}`,`${number}. işçi ${pause.tr} bekliyor`);
      told=t(`The worker waits ${pause.en}: ${row.retry_after?`the ${row.retry_after} s it was asked for and `:''}a random extra, so that many clients do not return together.`,
        `Der Worker wartet ${pause.de}: ${row.retry_after?`die verlangten ${row.retry_after} s und `:''}einen zufälligen Zuschlag, damit nicht viele Clients gleichzeitig wiederkommen.`,
        `İşçi ${pause.tr} bekliyor: ${row.retry_after?`istenen ${row.retry_after} sn ve `:''}rastgele bir ek süre. Böylece çok sayıda istemci aynı anda geri dönmüyor.`);
    }else if(row.event==='saved'){
      const moved='cursor' in row, stays=row.cursor===cursor;
      let change=NOTHING;
      lane='database';
      if(row.received){
        saved=saved.filter(id=>!row.withdrawn.includes(id)).concat(row.added);
        for(const delivery of page)versions.set(delivery.event_id,(versions.get(delivery.event_id)||new Set()).add(payload(delivery)));
        const aside=[...new Set(row.received)].filter(quarantined);
        const known=row.received.filter(id=>!row.added.includes(id)&&!aside.includes(id));
        const [adds,repeats,apart]=[row.added,known,aside].map(names=>list(names));
        change=t(` It adds ${adds.en||'nothing'}${known.length?` and recognizes ${repeats.en} as ${known.length>1?'repeats':'a repeat'}`:''}.${aside.length?` It keeps ${apart.en} in quarantine, because the deliveries contradict each other.`:''}`,
          ` Der Merge fügt ${adds.de||'nichts'} hinzu${known.length?` und erkennt ${repeats.de} als ${known.length>1?'Wiederholungen':'Wiederholung'}`:''}.${aside.length?` Er hält ${apart.de} in Quarantäne, weil sich die Zustellungen widersprechen.`:''}`,
          ` ${adds.tr?`${adds.tr} eklendi`:'Yeni bir şey eklenmedi'}${known.length?`, ${repeats.tr} tekrar olarak tanındı`:''}.${aside.length?` ${apart.tr} karantinada tutuluyor, çünkü teslimatlar birbiriyle çelişiyor.`:''}`);
      }
      if(moved)cursor=row.cursor;
      const move=stays?t(`The cursor stays at ${cursor}.`,`Der Cursor bleibt auf ${cursor}.`,`Yer imi ${cursor} noktasında kalıyor.`):t(`The cursor moves to ${cursor}.`,`Der Cursor rückt auf ${cursor} vor.`,`Yer imi ${cursor} noktasına ilerliyor.`);
      worker=t(`Worker ${number} has saved ${row.received?moved?'both':'the page':'the cursor'}`,`Worker ${number} hat ${row.received?moved?'beides':'die Seite':'den Cursor'} gespeichert`,`${number}. işçi ${row.received?moved?'ikisini de':'sayfayı':'yer imini'} kaydetti`);
      told=!row.received?t(move.en+(order==='before_data'?' The page is not saved yet.':''),move.de+(order==='before_data'?' Die Seite ist noch nicht gespeichert.':''),move.tr+(order==='before_data'?' Sayfa henüz kaydedilmedi.':'')):
        moved?t(`One transaction saves the page and the cursor.${change.en} ${move.en}`,`Eine Transaktion speichert die Seite und den Cursor.${change.de} ${move.de}`,`Tek işlem hem sayfayı hem yer imini kaydediyor.${change.tr} ${move.tr}`):
        t(`The page is saved.${change.en}${order==='after_data'?' '+still().en:''}`,`Die Seite ist gespeichert.${change.de}${order==='after_data'?' '+still().de:''}`,`Sayfa kaydedildi.${change.tr}${order==='after_data'?' '+still().tr:''}`);
    }else if(row.event==='ended'){
      status=row.status; // Nothing to tell. If the worker died, the next row shows what it left.
      continue;
    }else if(row.event==='next'){
      lane='worker';
      between=true;
      worker=t(`Worker ${number} is between its two writes`,`Worker ${number} steht zwischen seinen zwei Schreibvorgängen`,`${number}. işçi iki yazmanın arasında`);
      const content=list(held,t('The empty page','Die leere Seite','Boş sayfa')), are=held.length>1?'are':'is', now={
        after_data:t(`${content.en} ${are} saved. ${still().en}`,`${content.de} ${are==='are'?'sind':'ist'} gespeichert. ${still().de}`,`${content.tr} kaydedildi. ${still().tr}`),
        with_data:t(`${content.en} ${are} written, but the transaction is still open. The cursor is its next write.`,`${content.de} ${are==='are'?'sind':'ist'} geschrieben, aber die Transaktion ist noch offen. Als Nächstes schreibt sie den Cursor.`,`${content.tr} yazıldı, ama işlem (transaction) hâlâ açık. Sırada yer imini yazmak var.`),
        before_data:t(`The cursor already says ${cursor}. ${content.en} ${are} only in memory.`,`Der Cursor steht schon auf ${cursor}. ${content.de} ${are==='are'?'sind':'ist'} nur im Arbeitsspeicher.`,`Yer imi şimdiden ${cursor} diyor. ${content.tr} ise yalnızca bellekte.`)}[order];
      told=glue(now,t(' What if the worker dies now?',' Was passiert, wenn der Worker jetzt abstürzt?',' İşçi tam şimdi ölürse ne olur?'));
    }else if(row.event==='found'){
      // The supervisor read this from the database after the worker had died.
      const quit=status===1;
      lane='worker';
      state='stopped';
      killed=true;
      saved=row.awards.map(([id])=>id);
      cursor=row.cursor;
      worker=t(`Worker ${number} ${quit?'gave up':'was killed (SIGKILL)'}`,`Worker ${number} ${quit?'hat aufgegeben':'wurde hart gestoppt (SIGKILL)'}`,`${number}. işçi ${quit?'pes etti':'durduruldu (SIGKILL)'}`);
      told=!between?t(`${quit?'The worker gives up':'The worker is killed'}. ${still().en}`,`${quit?'Der Worker gibt auf':'Der Worker wird hart gestoppt'}. ${still().de}`,`${quit?'İşçi pes ediyor':'İşçi durduruluyor'}. ${still().tr}`):{
        after_data:t(`The worker is killed. The page stays saved. ${still().en}`,`Der Worker wird hart gestoppt. Die Seite bleibt gespeichert. ${still().de}`,`İşçi durduruluyor. Sayfa kayıtlı kalıyor. ${still().tr}`),
        with_data:t('The worker is killed. The database rolls the open transaction back, so neither the page nor the new cursor was saved.','Der Worker wird hart gestoppt. Die Datenbank rollt die offene Transaktion zurück, darum ist weder die Seite noch der neue Cursor gespeichert.','İşçi durduruluyor. Veritabanı açık işlemi geri alıyor, bu yüzden ne sayfa ne de yeni yer imi kaydedildi.'),
        before_data:t(`The worker is killed. The cursor stays at ${cursor}, and the page is gone.`,`Der Worker wird hart gestoppt. Der Cursor bleibt auf ${cursor}, und die Seite ist weg.`,`İşçi durduruluyor. Yer imi ${cursor} noktasında kalıyor, sayfa ise yok oldu.`)}[order];
      between=false;
    }else if(row.event==='finish'){
      state='done';
      worker=t(`Worker ${number} is finished`,`Worker ${number} ist fertig`,`${number}. işçi bitirdi`);
      told=t(`Worker ${number} has reached the end of the feed.`,`Worker ${number} hat das Ende des Feeds erreicht.`,`${number}. işçi kaynağın sonuna ulaştı.`);
    }else continue; // The other rows are there for the checks.
    const sum=saved.reduce((total,id)=>total+points[id],0);
    steps.push({lane,state,told,service,worker,saved:[...saved].sort(),states:feed.map(stateOf),place:place(cursor),
      database:t(`${sum} points · ${cursor?'cursor '+cursor:'no cursor'}`,`${sum} Punkte · ${cursor?'Cursor '+cursor:'kein Cursor'}`,`${sum} puan · ${cursor?'yer imi '+cursor:'yer imi yok'}`)});
  }
  return steps;
}

/* One [choice, consequence] pair for each decision. A sentence may only claim what this run observed. */
export function decisions({request:{save_cursor:order,dedupe_key:key,crash,rate_limit,repeated_page},datasets,verdict}){
  const {missing,duplicated,exactly_once}=verdict, twice=list(duplicated), calm=words=>glue(t('No worker died, so the order had no effect. ','Kein Worker ist abgestürzt, darum hatte die Reihenfolge keine Wirkung. ','Hiçbir işçi ölmedi, bu yüzden sıranın etkisi olmadı. '),words);
  const said=[[t('Cursor: '+ORDERS[order].en.toLowerCase(),'Cursor: '+ORDERS[order].de,'Yer imi: '+ORDERS[order].tr.toLocaleLowerCase('tr')),(crash?{
    after_data:t('The page was saved and the cursor was not, so the next worker read A and C a second time. A crash can repeat a page but never skip one. Choose this order when the merge recognizes repeats.',
      'Die Seite war gespeichert, der Cursor nicht. Darum hat der nächste Worker A und C ein zweites Mal gelesen. Ein Absturz kann eine Seite wiederholen, aber nie eine überspringen. Nimm diese Reihenfolge, wenn der Merge Wiederholungen erkennt.',
      'Sayfa kaydedildi ama yer imi kaydedilmedi, bu yüzden sıradaki işçi A ve C’yi ikinci kez okudu. Bir çökme yüzünden sayfa iki kez okunabilir, ama hiçbir sayfa atlanmaz. Birleştirme tekrarları tanıyorsa bu sırayı seç.'),
    with_data:t('The kill undid the page and the cursor together, so the next worker read A and C as if for the first time. Choose this when the cursor can live in the same database as the data.',
      'Der harte Stopp hat die Seite und den Cursor zusammen rückgängig gemacht. Darum hat der nächste Worker A und C gelesen, als wäre es das erste Mal. Nimm diese Lösung, wenn der Cursor in derselben Datenbank liegen kann wie die Daten.',
      'Durdurma sayfayı da yer imini de geri aldı, bu yüzden sıradaki işçi A ve C’yi ilk kez görüyormuş gibi okudu. Yer imi veriyle aynı veritabanında durabiliyorsa bunu seç.'),
    before_data:t('The cursor had already passed A and C when the worker died. No later sync asks for them, nothing reported an error, and C is not even in the raw pages, so no replay can repair this. Never save progress before the work it stands for.',
      'Der Cursor war schon an A und C vorbei, als der Worker abstürzte. Kein späterer Sync fragt nach ihnen, nichts hat einen Fehler gemeldet, und C steht nicht einmal in den Rohseiten. Auch erneutes Verarbeiten kann das nicht reparieren. Speichere den Fortschritt nie vor der Arbeit, für die er steht.',
      'İşçi öldüğünde yer imi A ve C’yi çoktan geçmişti. Sonraki eşitlemeler onları istemez, kimse hata bildirmedi ve C ham sayfalarda bile yok. Bu yüzden yeniden işlemek de bunu onaramaz. İlerlemeyi, temsil ettiği işten önce asla kaydetme.'),
  }:{
    after_data:calm(t('A crash would repeat a page.','Ein Absturz würde eine Seite wiederholen.','Bir çökme sayfayı tekrar ettirirdi.')),
    with_data:calm(t('A crash would undo both writes.','Ein Absturz würde beide Schreibvorgänge rückgängig machen.','Bir çökme iki yazmayı da geri alırdı.')),
    before_data:t(`No worker died, so this run cannot show the fault of this order.${exactly_once?' The correct total proves nothing.':''} Kill the worker and run again.`,
      `Kein Worker ist abgestürzt, darum kann dieser Lauf den Fehler dieser Reihenfolge nicht zeigen.${exactly_once?' Die richtige Summe beweist nichts.':''} Stoppe den Worker und starte den Lauf noch einmal.`,
      `Hiçbir işçi ölmedi, bu yüzden bu koşu sıranın kusurunu gösteremez.${exactly_once?' Doğru toplam hiçbir şey kanıtlamaz.':''} İşçiyi durdur ve yeniden çalıştır.`),
  })[order]],{
    event_id:[t('Key: event ID','Schlüssel: Event-ID','Anahtar: olay kimliği'),missing.length?t('The ID recognizes repeats. It cannot bring back an event that was never saved.','Die ID erkennt Wiederholungen. Ein Event, das nie gespeichert wurde, kann sie nicht zurückholen.','Kimlik tekrarları tanır. Hiç kaydedilmemiş bir olayı geri getiremez.'):
      t('A repeated delivery meets its own award and changes nothing, while A and B stay two awards. The producer must assign the ID once and keep it when it sends again.',
        'Eine wiederholte Zustellung trifft auf ihre eigene Belohnung und ändert nichts, während A und B zwei Belohnungen bleiben. Der Producer muss die ID einmal vergeben und beim erneuten Senden beibehalten.',
        'Tekrar gelen teslimat kendi ödülünü bulur ve hiçbir şeyi değiştirmez. A ile B ise iki ayrı ödül olarak kalır. Üretici, olaya kimliğini bir kez vermeli ve yeniden gönderirken aynı kimliği kullanmalı.')],
    player_points:[t('Key: player and points','Schlüssel: Spieler und Punkte','Anahtar: oyuncu ve puan'),t('A and B are two real awards with the same player and amount, so the merge dropped B as a repeat. Business values cannot identify an event. B is still in the raw pages, so a replay with the event ID brings it back.',
      'A und B sind zwei echte Belohnungen mit demselben Spieler und denselben Punkten. Darum hat der Merge B als Wiederholung verworfen. Fachliche Werte können ein Event nicht identifizieren. B steht noch in den Rohseiten. Verarbeitest du sie mit der Event-ID erneut, ist B wieder da.',
      'A ve B, aynı oyuncuya aynı puanı veren iki gerçek ödül. Birleştirme bu yüzden B’yi tekrar sanıp attı. Oyuncu ve puan gibi iş verileri bir olayın kimliği olamaz. B hâlâ ham sayfalarda duruyor, olay kimliğiyle yeniden işlemek onu geri getirir.')],
    none:[t('Key: none','Schlüssel: keiner','Anahtar: yok'),duplicated.length?t(`Every saved delivery became an award, so ${twice.en} ${duplicated.length>1?'count':'counts'} more than once. The producer repeats A even without a fault (33 points), so no cursor order can replace a key.`,
      `Aus jeder gespeicherten Zustellung wurde eine Belohnung, darum ${duplicated.length>1?'zählen':'zählt'} ${twice.de} mehrfach. Der Producer wiederholt A auch ohne Fehler (33 Punkte). Egal, wann du den Cursor speicherst: Den Schlüssel ersetzt das nicht.`,
      `Kaydedilen her teslimat bir ödül oldu, bu yüzden ${twice.tr} birden çok kez sayılıyor. Üretici A’yı hata olmasa da tekrar gönderiyor (33 puan). Yani yer imini ne zaman kaydedersen kaydet, anahtarın yerini tutmaz.`):
      t('The repeat of A was on the lost page, so this run hides what the missing key costs.','Die Wiederholung von A stand auf der verlorenen Seite. Darum verbirgt dieser Lauf, was der fehlende Schlüssel kostet.','A’nın tekrarı kaybolan sayfadaydı. Bu yüzden bu koşu, eksik anahtarın bedelini gizliyor.')],
  }[key]];
  const {timeline}=datasets, at=timeline.findIndex(row=>row.status===429), next=timeline.slice(at+1).find(row=>row.event==='answer'), costs=[];
  if(rate_limit){
    const pause=seconds((next.at_ms-timeline[at].at_ms)/1000);
    costs.push(t(`the 429 cost ${pause.en}`,`die Ablehnung (429) ${pause.de}`,`429 yanıtı ${pause.tr} kaybettirdi`));
  }
  if(repeated_page)costs.push(t('the repeated page cost one more request','die wiederholte Seite eine weitere Anfrage','tekrar gelen sayfa bir istek daha harcadı'));
  if(costs.length)said.push([t('Service faults','Fehler des Dienstes','Servis hataları'),t(`Here ${costs.map(cost=>cost.en).join(' and ')}. Reading twice is harmless, so the worker may always ask again. Only writing twice needs a key.`,
    `Hier kostete ${costs.map(cost=>cost.de).join(' und ')}. Zweimal lesen schadet nicht, der Worker darf also jederzeit noch einmal fragen. Nur zweimal schreiben braucht einen Schlüssel.`,
    `Burada ${costs.map(cost=>cost.tr).join(', ')}. İki kez okumak zararsızdır, işçi her zaman yeniden sorabilir. Yalnızca iki kez yazmak anahtar ister.`)]);
  return said;
}

/* The explanations fit the original program, feed and settings. Compare a run with a recorded one. */
export function original({attempt:{manifest:run}},{attempt:{manifest:recorded}}){
  const settings=({rate_limit,repeated_page,crash,save_cursor,dedupe_key,...rest})=>JSON.stringify(Object.entries(rest).sort());
  return run.code.digest===recorded.code.digest&&run.input.digest===recorded.input.digest&&settings(run.parameters)===settings(recorded.parameters);
}

/* What a delivery says without its arrival time. The worker ignores the order of the names as well. */
export const payload=({ingested_at,...row})=>JSON.stringify(Object.entries(row).sort());
/* Judge a merge by its rows, because two mistakes can still add up to the right total. */
export function compare({awards,totals,quarantine},feed){
  const versions=new Map(), players=new Map(), text=row=>JSON.stringify(Object.entries(row).sort());
  for(const row of feed)versions.set(row.event_id,(versions.get(row.event_id)||new Map()).set(payload(row),row));
  const wanted=[...versions.keys()].filter(id=>versions.get(id).size===1).sort(), got=awards.map(row=>row.event_id).sort();
  const names=list(Object.entries(times(got)).map(([id,count])=>count>1?`${id} ×${count}`:id),t('nothing','nichts','hiçbir şey')), due=list(wanted,t('no award','keine Belohnung','ödül'));
  const wrong=words=>({right:false,told:glue(names,words)});
  if(JSON.stringify(got)!==JSON.stringify(wanted))return wrong(t(`. The feed holds ${due.en}.`,`. Der Feed enthält ${due.de}.`,`. Kaynakta ${due.tr} ${wanted.length?'var':'yok'}.`));
  const changed=awards.filter(row=>!versions.get(row.event_id).has(payload(row))).map(row=>row.event_id).sort();
  if(changed.length)return wrong(t(`, but with other values for ${list(changed).en} than the feed.`,`, aber mit anderen Werten für ${list(changed).de} als im Feed.`,`, ama ${list(changed).tr} için kaynaktakinden başka değerlerle.`));
  for(const {player,points} of awards){
    const {awards:count=0,points:sum=0}=players.get(player)||{};
    players.set(player,{player,awards:count+1,points:sum+points});
  }
  if([...players.values()].map(text).sort().join()!==totals.map(text).sort().join())return wrong(t(', each once, but the player totals do not fit.',', je einmal, aber die Summen je Spieler passen nicht.',', birer kez, ama oyuncu toplamları tutmuyor.'));
  const contradicted=[...versions.values()].filter(found=>found.size>1).flatMap(found=>[...found.keys()]).sort();
  if(quarantine.map(payload).sort().join()!==contradicted.join())return wrong(t(', each once, but the quarantine does not fit.',', je einmal, aber die Quarantäne passt nicht.',', birer kez, ama karantina tutmuyor.'));
  return {right:true,told:got.length?glue(names,t(', each once.',', je einmal.',', birer kez.')):t('no award, and the feed holds none.','keine Belohnung, und auch im Feed steht keine.','hiç ödül yok, kaynakta da yok.')};
}
/* Split a script at each semicolon outside of comments and quotes. Drop parts that hold only comments. */
export const statements=sql=>(sql.match(/(?:--.*|\/\*[\s\S]*?\*\/|'(?:''|[^'])*'|"(?:""|[^"])*"|[^;])+/g)||[]).filter(part=>part.replace(/--.*|\/\*[\s\S]*?\*\//g,'').trim());
/* The first error in a log names the cause. The supervisor's own error follows it. */
export const cause=log=>log.split('\n').find(line=>/^[\w.]+(Error|Exception): /.test(line))||'';

/* Kill the worker before each of its statements. Group the kills by what they left behind. */
export function crashMap({matrix,maps},{save_cursor:chosen,dedupe_key:key,crash},feed){
  const orders=Object.keys(ORDERS), points=Object.fromEntries(feed.map(row=>[row.event_id,row.points]));
  const cell=(ids,base)=>{
    const seen=times(ids), total=ids.reduce((sum,id)=>sum+points[id],0), lost=Object.keys(points).filter(id=>!seen[id]);
    const gone=list(lost), wrong=[...(lost.length?[t('no '+gone.en,gone.de+(gone.de.includes(' und ')?' fehlen':' fehlt'),gone.tr+' yok')]:[]),...Object.keys(seen).filter(id=>seen[id]>1).map(id=>every(()=>`${id} ×${seen[id]}`))];
    const text=language=>total+(wrong.length?': '+wrong.map(words=>words[language]??words.en).join(', '):' ✓');
    return {ids:ids.join(),text:every(text),state:!wrong.length?'exact':base&&base.ids!==ids.join()?'changed':''};
  };
  const never=orders.map(order=>cell(matrix.find(({request:r})=>r.save_cursor===order&&r.dedupe_key===key&&!r.crash&&!r.repeated_page&&!r.rate_limit).datasets.awards.map(row=>row.event_id)));
  const kills=orders.map(order=>maps.find(({request:r})=>r.save_cursor===order&&r.dedupe_key===key&&!r.repeated_page).points);
  const count=(order,changed)=>kills[order].filter(({end})=>!changed||cell(end.awards.map(([id])=>id),never[order]).state==='changed').reduce((sum,{numbers})=>sum+numbers.length,0);
  const rows=[[t('Nothing is saved yet','Noch nichts gespeichert','Henüz hiçbir şey kayıtlı değilken'),0,false],[t('Between the two writes of page 1','Zwischen den zwei Schreibvorgängen von Seite 1','1. sayfada iki yazmanın arasında'),0,true],
    [t('Page 1 and its cursor are saved','Seite 1 und ihr Cursor gespeichert','1. sayfa ve yer imi kayıtlıyken'),1,false],[t('Between the two writes of page 2','Zwischen den zwei Schreibvorgängen von Seite 2','2. sayfada iki yazmanın arasında'),1,true]];
  // The story kills between two writes. In one open transaction, that leaves only page 1.
  const now=([,done,gap])=>crash&&done===1&&gap===(chosen!=='with_data');
  return {total:orders.map((_,order)=>count(order)),changed:orders.map((_,order)=>count(order,true)),
    rows:[{label:t('Never','Nie','Hiç ölmüyor'),cells:never},...rows.map(row=>({label:row[0],cells:orders.map((name,order)=>{
      const here=kills[order].filter(({left})=>{
        const steps=[left.pages,place(left.cursor)/2];
        return Math.min(...steps)===row[1]&&(steps[0]!==steps[1])===row[2];
      });
      if(!here.length)return {text:t('Cannot happen','Nicht möglich','Böyle bir an yok'),state:'exact'};
      const all=here.reduce((sum,{numbers})=>sum+numbers.length,0);
      return {...cell(here[0].end.awards.map(([id])=>id),never[order]),kills:all,now:now(row)&&name===chosen};
    })}))]};
}
export function lesson({total,changed},key){
  const [after,,before]=total;
  return {
    event_id:t(`The check killed a worker before each of its SQL statements. Both safe orders always ended with the correct result. Cursor first lost a page after ${changed[2]} of ${before} kills. One transaction has no gap between its writes.`,
      `Die Prüfung hat vor jeder SQL-Anweisung einmal einen Worker hart gestoppt. Beide sicheren Reihenfolgen endeten immer mit dem richtigen Ergebnis. Mit dem Cursor zuerst ging nach ${changed[2]} von ${before} Stopps eine Seite verloren. Bei einer einzigen Transaktion gibt es keine Lücke zwischen den Schreibvorgängen.`,
      `Kontrol, işçiyi her SQL deyiminden önce bir kez durdurdu. İki güvenli sıra her seferinde doğru sonuçla bitti. Yer imini önce kaydetmek ise ${before} durdurmanın ${changed[2]} tanesinde bir sayfa kaybettirdi. Tek işlemde iki yazmanın arasında boşluk yoktur.`),
    player_points:t('B is missing even without a kill, so no cursor order can repair a wrong key.','B fehlt auch ohne harten Stopp. Egal, wann du den Cursor speicherst: Einen falschen Schlüssel repariert das nicht.','Durdurma hiç olmasa bile B eksik. Yani yer imini ne zaman kaydedersen kaydet, yanlış anahtarı telafi etmez.'),
    none:t(`Without a key, reading a page twice becomes visible: cursor after the data counted it twice after ${changed[0]} of ${after} kills. One transaction always ended like the run without a kill, but the repeat that the producer sent still counts.`,
      `Ohne Schlüssel sieht man, wenn eine Seite zweimal gelesen wird: Mit dem Cursor nach den Daten zählte sie nach ${changed[0]} von ${after} Stopps doppelt. Eine einzige Transaktion endete immer wie der Lauf ohne Stopp. Die Wiederholung, die der Producer geschickt hat, zählt aber trotzdem.`,
      `Anahtar yoksa bir sayfayı iki kez okumanın etkisi görünür: yer imini veriden sonra kaydetmek, ${after} durdurmanın ${changed[0]} tanesinde sayfayı iki kez saydırdı. Tek işlem her seferinde durdurmasız koşu gibi bitti, ama üreticinin gönderdiği tekrar yine de sayılıyor.`),
  }[key];
}
