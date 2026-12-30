import {fault,reason,report,said,t,write} from './lab-words.js';
import {explained,reported} from './runner-words.js';

const el=id=>document.getElementById(id);
const tell=(id,words)=>write(el(id),words);
const storage='studio-notebook-v1';
const prompts={
  pyspark:`from pyspark.sql import functions as F
def awards(events):
    return (events.filter(F.col("points") > 0)
            .groupBy("player")
            .agg(F.sum("points").alias("total"))
            .orderBy("player"))`,
  scala:`import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.functions._
def awards(events: DataFrame): DataFrame =
  events.filter(col("points") > 0)
    .groupBy("player")
    .agg(sum("points").as("total"))
    .orderBy("player")`
};

function decode(raw){
  let doc;
  try{doc=JSON.parse(raw);}catch(error){throw fault(error.message,'Diese Datei lässt sich nicht lesen, weil sie kein gültiges JSON enthält.','Bu dosya okunamıyor, çünkü içeriği geçerli bir JSON değil.');}
  if(doc.nbformat!==4 || !Array.isArray(doc.cells)) throw fault('Expected a v4 notebook.','Das ist kein Notebook der Version 4.','Bu, 4. sürümden bir defter değil.');
  const kernel=doc.metadata?.language_info?.name || doc.metadata?.kernelspec?.language || 'python';
  const cells=doc.cells.filter(c=>c.cell_type==='code');
  if(!cells.length||cells.length>60) throw fault('Import 1–60 code cells.','Das Notebook muss 1 bis 60 Codezellen haben.','Defterde 1 ile 60 arasında kod hücresi olmalı.');
  return cells.map(c=>{
    const source=Array.isArray(c.source)?c.source.join(''):c.source;
    if(typeof source!=='string') throw fault('Invalid cell source.','Der Inhalt einer Zelle ist ungültig.','Bir hücrenin içeriği geçersiz.');
    let language=c.metadata?.studio_language || c.metadata?.language || kernel;
    const magic=source.match(/^%%?(sql|scala|python|pyspark)\s*\n/i);
    if(magic) language=magic[1];
    language=String(language).toLowerCase();
    if(language==='python'||language==='python3') language='pyspark';
    if(!['duck','sql','pyspark','scala'].includes(language)) throw fault('Unsupported cell language.','Die Sprache einer Zelle wird nicht unterstützt.','Bir hücrenin dili desteklenmiyor.');
    return {language,code:source.slice(magic?.[0].length||0)};
  });
}

export function studio(local,add,post){
  const list=()=>[...el('cells').children];
  const value=c=>({language:c.querySelector('select').value,code:c.querySelector('textarea').value});
  const notice=words=>tell('notice',words);
  function append({language,code},checked=false){
    add(language);
    const cell=el('cells').lastElementChild;
    const editor=cell.querySelector('textarea');
    editor.value=code;
    editor.oninput();
    cell.querySelector('.include').checked=checked;
  }
  function serialize(){
    const cells=list().map((cell,i)=>{
      const {language,code}=value(cell);
      return {cell_type:'code',id:'studio-'+i,execution_count:null,metadata:{studio_language:language},outputs:[],source:code};
    });
    const raw=JSON.stringify({nbformat:4,nbformat_minor:5,metadata:{},cells},null,2);
    if(cells.length>60||new Blob([raw]).size>1048576) throw fault('Save up to 60 cells and 1 MiB.','Du kannst höchstens 60 Zellen und 1 MiB speichern.','En çok 60 hücre ve 1 MiB kaydedebilirsin.');
    return raw;
  }
  function restore(raw){
    if(!raw) throw fault('No local save found.','In diesem Browser ist kein Notebook gespeichert.','Bu tarayıcıda kayıtlı bir defter yok.');
    const cells=decode(raw);
    if(!confirm(said(t('Replace current cells? Unsaved edits will be lost.','Die aktuellen Zellen ersetzen? Nicht gespeicherte Änderungen gehen verloren.','Hücreler değiştirilsin mi? Kaydetmediğin değişiklikler kaybolur.')))) return;
    el('cells').replaceChildren();
    cells.forEach(c=>append(c));
    el('batch').hidden=true;
    notice(t('Opened '+cells.length+' code cells. Markdown and output were skipped. Nothing executed.',cells.length+(cells.length===1?' Codezelle':' Codezellen')+' geöffnet. Markdown und Ausgaben wurden übersprungen. Es wurde nichts ausgeführt.',cells.length+' kod hücresi açıldı. Markdown ve çıktılar atlandı. Hiçbir şey çalıştırılmadı.'));
  }
  function handle(fn){
    return async()=>{try{await fn();}catch(e){notice(reason(e));}};
  }
  el('save').onclick=handle(()=>{
    localStorage.setItem(storage,serialize());
    notice(t('Saved this notebook in this browser. The next save replaces this copy.','Das Notebook ist in diesem Browser gespeichert. Das nächste Speichern ersetzt diese Kopie.','Defter bu tarayıcıya kaydedildi. Sonraki kayıt bu kopyanın yerine geçer.'));
  });
  el('open').onclick=handle(()=>restore(localStorage.getItem(storage)));
  el('export').onclick=handle(()=>{
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([serialize()],{type:'application/x-ipynb+json'}));
    a.download='spark-studio.ipynb';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  });
  el('load').onclick=()=>el('file').click();
  el('file').onchange=handle(async()=>{
    const file=el('file').files[0];
    el('file').value='';
    if(!file)return;
    if(file.size>1048576)throw fault('Import up to 1 MiB.','Die Datei darf höchstens 1 MiB groß sein.','Dosya en çok 1 MiB olabilir.');
    restore(await file.text());
  });
  el('demo').onclick=()=>{
    list().forEach(c=>c.querySelector('.include').checked=false);
    append({language:'pyspark',code:'limit = 6\nplayers = spark.range(limit)'},true);
    append({language:'pyspark',code:'players.createOrReplaceTempView("players")\nprint(limit)'},true);
    append({language:'sql',code:'SELECT sum(id) AS total FROM players'},true);
  };
  el('shared').disabled=!local;
  el('shared').onclick=async()=>{
    const cells=list().filter(c=>c.querySelector('.include').checked).map(value);
    const out=el('batch');
    out.hidden=false;
    if(!cells.length||cells.length>6||cells.some(c=>c.language==='duck')||
      (cells.some(c=>c.language==='scala')&&!cells.every(c=>c.language==='scala'))){
      report(out,t('Choose 1–6 PySpark / Spark SQL cells, or only Scala cells.','Wähle 1 bis 6 Zellen mit PySpark / Spark SQL oder nur Scala-Zellen.','1 ile 6 arasında PySpark / Spark SQL hücresi ya da yalnızca Scala hücreleri seç.'));return;
    }
    const controls=['cells','session','io-tools','all','add'];
    controls.forEach(id=>el(id).inert=true);
    report(out,t('Starting a disposable SparkSession…','Eine SparkSession nur für diesen Lauf startet …','Geçici bir SparkSession başlatılıyor…'));
    try {
      const {output}=await post('session',{cells});
      report(out,t('Shared batch completed','Die ausgewählten Zellen sind zusammen gelaufen','Seçilen hücreler birlikte çalıştı'),output);
    } catch(e){report(out,reason(e),e.printed);}
    finally{controls.forEach(id=>el(id).inert=false);}
  };

  let timer,until,token=0;
  const drafts={};
  let lang='pyspark';
  function choose(){
    token++;
    clearInterval(timer);
    lang=el('language').value;
    el('correct').textContent=prompts[lang];
    el('fix').value=drafts[lang]??prompts[lang].replace('events.filter','events.distinct().filter').replace('> 0','>= 0');
    tell('remaining',t('5 min','5 min','5 dk'));
    el('check').disabled=true;
    tell('verdict',local?t('Start to enable hidden checks.','Starte die Zeit, dann sind die verdeckten Prüfungen verfügbar.','Gizli kontrolleri açmak için süreyi başlat.'):t('Practice here. Private tests need the local Spark runner.','Hier kannst du üben. Die verdeckten Tests brauchen den lokalen Runner mit Spark.','Burada alıştırma yapabilirsin. Gizli testler yerel Spark ortamı ister.'));
    el('reveal').open=false;
    until=0;
  }
  el('language').onchange=choose;
  choose();
  el('begin').onclick=()=>{
    token++;
    clearInterval(timer);
    until=Date.now()+300000;
    el('check').disabled=!local;
    el('reveal').open=false;
    tell('verdict',local?t('Fix both defects and submit.','Behebe beide Fehler und starte die Tests.','İki hatayı da düzelt ve gönder.'):t('Practice only · use the local runner to grade.','Nur zum Üben · für die Bewertung brauchst du den lokalen Runner.','Yalnızca alıştırma · değerlendirme için yerel ortamı kullan.'));
    function tick(){
      const s=Math.ceil((until-Date.now())/1000);
      tell('remaining',s>0?t(s+' s',s+' s',s+' sn'):t('Time up','Zeit ist um','Süre doldu'));
      if(s<=0){clearInterval(timer);el('check').disabled=true;}
    }
    tick();
    timer=setInterval(tick,500);
  };
  el('fix').oninput=()=>{
    token++;
    drafts[lang]=el('fix').value;
    tell('verdict',t('Edited · ungraded','Geändert · noch nicht bewertet','Değişti · henüz değerlendirilmedi'));
    el('check').disabled=!local||Date.now()>=until;
  };
  el('check').onclick=async()=>{
    if(Date.now()>=until)return;
    const id=++token;
    el('check').disabled=true;
    tell('verdict',t('Evaluating in Spark…','Spark wertet aus …','Spark’ta değerlendiriliyor…'));
    try{
      const r=await post('grade',{language:lang,code:el('fix').value});
      if(id!==token)return;
      tell('verdict',reported(r.output));
      if(r.passed){clearInterval(timer);until=0;tell('remaining',t('Passed','Bestanden','Geçti'));}
    }catch(e){if(id===token)tell('verdict',explained(e));}
    finally{if(id===token)el('check').disabled=Date.now()>=until;}
  };
}
