/* Digests exactly as release/project/release.py computes them. Nothing here touches the document, so Node can test it.
   Files are texts, because every file of an artifact is ASCII. Damaged files can be given as bytes. */
export const TABLES=['dim_player','dim_date','fct_award','quarantine','team_points'];
export const MANIFEST='manifest.json';
const utf8=new TextEncoder(), bytes=body=>typeof body==='string'?utf8.encode(body):body;
const text=body=>typeof body==='string'?body:new TextDecoder('utf-8',{fatal:true}).decode(body);

/* Python compares names by code points. JavaScript compares the halves of a character outside the basic plane. */
function byCodePoint(a,b){
  const left=[...a], right=[...b];
  for(let index=0;index<Math.min(left.length,right.length);index++)
    if(left[index]!==right[index])return left[index].codePointAt(0)-right[index].codePointAt(0);
  return left.length-right.length;
}
/* json.dumps(value, sort_keys=True, separators=(",", ":")). Python writes 1.0 where JavaScript writes 1, so only whole
   numbers that both write alike are accepted. */
export function canonical(value){
  if(value===null||typeof value==='boolean')return String(value);
  if(typeof value==='number'){
    if(!Number.isSafeInteger(value))throw Error(`Python may write the number ${value} in another way.`);
    return String(value);
  }
  if(typeof value==='string')return JSON.stringify(value).replace(/[^ -~]/g,unit=>'\\u'+unit.charCodeAt(0).toString(16).padStart(4,'0'));
  if(Array.isArray(value))return `[${value.map(canonical).join()}]`;
  if(typeof value==='object')return `{${Object.keys(value).sort(byCodePoint).map(name=>canonical(name)+':'+canonical(value[name])).join()}}`;
  throw Error(`JSON has no ${typeof value}.`);
}
export async function digest(body){
  const found=await crypto.subtle.digest('SHA-256',bytes(body));
  return [...new Uint8Array(found)].map(byte=>byte.toString(16).padStart(2,'0')).join('');
}
/* len(body.splitlines()): a line ends with LF, CR or both, and the end of the file adds none. */
function lines(body){
  const read=bytes(body);
  let count=0;
  for(let at=0;at<read.length;at++)if(read[at]===10&&read[at-1]!==13||read[at]===13)count++;
  return count+Number(read.length>0&&![10,13].includes(read.at(-1)));
}
export async function describe(window,files){
  const found=await Promise.all(Object.entries(files).map(async([name,body])=>[name,{sha256:await digest(body),rows:lines(body)}]));
  return {window,files:Object.fromEntries(found)};
}
/* What package() writes: the files, their manifest, and the name of the artifact, which is the digest of the manifest. */
export async function artifact(window,tables){
  const files=Object.fromEntries(TABLES.map(name=>[`${name}.jsonl`,tables[name].map(row=>canonical(row)+'\n').sort().join('')]));
  const manifest=await describe(window,files), body=canonical(manifest);
  return {name:await digest(body),manifest,files:{...files,[MANIFEST]:body}};
}

const short=name=>name.slice(0,12), own=(value,name)=>Object.hasOwn(value,name)?value[name]:undefined;
const refused=(reason,changed=[])=>({accepted:false,changed,reason});
const isManifest=value=>value!==null&&typeof value==='object'&&'window' in value&&value.files!==null&&typeof value.files==='object';
/* Undefined stands for a file that is not there, and an error for one that cannot be read. */
const parse=body=>body===undefined||body===null?null:JSON.parse(text(body));
const same=(a,b)=>a!==undefined&&b!==undefined&&canonical(a)===canonical(b);
async function compare(name,files,accepted,alsoManifest){
  if(!accepted)return refused(`Nobody has approved the artifact ${short(name)}.`);
  const {[MANIFEST]:beside='',...rest}=files, found=(await describe(accepted.window,rest)).files, wanted=accepted.files;
  const changed=[...new Set([...Object.keys(found),...Object.keys(wanted)])].filter(file=>!same(own(found,file),own(wanted,file)));
  if(alsoManifest&&await digest(beside)!==name)changed.push(MANIFEST);
  const names=[...new Set(changed)].sort(byCodePoint);
  return names.length?refused(`The artifact ${short(name)} of window ${accepted.window} has changed: ${names.join(', ')}.`,names):
    {accepted:true,changed:[],reason:null};
}
/* Believe the manifest beside the files, as the choice own_manifest does. */
export async function ownManifest({name,files}){
  let accepted;
  try{accepted=parse(files[MANIFEST]);}catch{accepted='damaged';}
  if(accepted&&!isManifest(accepted))return refused(`The file ${MANIFEST} in ${short(name)} cannot be read.`,[MANIFEST]);
  return compare(name,files,accepted,false);
}
/* Compare the files with the ledger, as the choice approved_digest does. The ledger is the text of its file, or null. */
export async function approvedDigest({name,files,ledger}){
  let accepted, fits=false;
  try{
    accepted=parse(ledger);
    fits=accepted===null||await digest(canonical(accepted))===name;
  }catch{/* A damaged ledger fits no name. */}
  if(!fits)return refused(`The ledger of the artifact ${short(name)} has changed.`,['ledger']);
  return compare(name,files,accepted,true);
}
