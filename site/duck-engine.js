import {fault, glue, reason, t} from './lab-words.js';
import {AsyncDuckDB, VoidLogger} from './vendor/duckdb.js';

let stop;
export function cancel() { stop?.(); }

// Pass the setup as a list if one of its statements returns rows. In one text, DuckDB reports only errors before those rows.
export async function execute(setup, sql, explain=false, most=1000) {
  const query = sql.trim().replace(/;$/, '');
  // A semicolon inside a quoted text ends nothing.
  if (!/^(select|with)\b/i.test(query) || query.replace(/\b[eE]'(?:[^'\\]|''|\\[^])*'|'(?:[^']|'')*'|"(?:[^"]|"")*"|\$(|[A-Za-z_]\w*)\$[^]*?\$\1\$/g, '').includes(';'))
    throw fault('Use one SELECT or WITH statement.', 'Schreib genau eine Anweisung mit SELECT oder WITH.', 'Tek bir SELECT ya da WITH deyimi yaz.');
  cancel();
  const worker = new Worker(new URL('./vendor/duckdb-browser-eh.worker.js', import.meta.url));
  let timer, wait, ready = false;
  const unavailable = words => Object.assign(fault(glue(t('DuckDB failed to load. ', 'DuckDB wurde nicht geladen. ', 'DuckDB yüklenemedi. '), words)), {unavailable: true});
  const abort = new Promise((_, reject) => {
    stop = () => reject(fault('Query cancelled.', 'Abfrage abgebrochen.', 'Sorgu iptal edildi.'));
    worker.onerror = () => reject(ready ? fault('DuckDB stopped unexpectedly.', 'DuckDB wurde unerwartet beendet.', 'DuckDB beklenmedik biçimde durdu.') : unavailable(t('Its worker did not start.', 'Sein Worker ist nicht gestartet.', 'Arka plandaki programı başlamadı.')));
    // The worker reports nothing if it cannot fetch its WebAssembly file. Each part of a slow download starts the wait again.
    wait = () => {
      clearTimeout(timer);
      timer = setTimeout(() => reject(ready ? fault('Query exceeded 30 seconds.', 'Die Abfrage lief länger als 30 Sekunden.', 'Sorgu 30 saniyeyi aştı.') : unavailable(t('Nothing arrived for 30 seconds.', '30 Sekunden lang kam nichts an.', '30 saniye boyunca hiçbir şey gelmedi.'))), 30000);
    };
  });
  wait();
  const current = stop;
  async function run() {
    const db = new AsyncDuckDB(new VoidLogger(), worker);
    await db.instantiate(new URL('./vendor/duckdb-eh.wasm', import.meta.url).href, null, wait).catch(error => { throw unavailable(reason(error)); });
    ready = true;
    wait();
    const con = await db.connect();
    await con.query("SET memory_limit='192MB'; SET autoinstall_known_extensions=false; SET autoload_known_extensions=false; SET enable_external_access=false; SET lock_configuration=true");
    for (const statement of [setup].flat()) await con.query(statement);
    const start = performance.now();
    const table = await con.query(explain ? 'EXPLAIN ANALYZE '+query : 'SELECT * FROM ('+query+'\n) AS answer LIMIT '+(most+1));
    const elapsedMs = performance.now()-start;
    if (table.numRows > most) throw fault(`Over ${most} rows. Aggregate or add LIMIT.`, `Mehr als ${most} Zeilen. Fasse sie zusammen oder ergänze ein LIMIT.`, `${most} satırdan fazla. Satırları gruplayıp özetle ya da LIMIT ekle.`);
    const columns = table.schema.fields.map(f => f.name);
    const rows = table.toArray().map(row => columns.map((k,i) => {
      const v = row[k];
      // Arrow carries SUM(INTEGER) as a signed, little-endian 128-bit decimal.
      const type = table.schema.fields[i].type;
      if (v instanceof Uint32Array && type.scale !== undefined) {
        const bits = v.reduceRight((n, word) => (n << 32n) + BigInt(word), 0n);
        const signed = BigInt.asIntN(v.length*32, bits);
        const digits = String(signed < 0n ? -signed : signed).padStart(type.scale+1, '0');
        const value = (signed < 0n ? '-' : '') + (type.scale
          ? digits.slice(0,-type.scale)+'.'+digits.slice(-type.scale) : digits);
        return Number.isSafeInteger(Number(signed)) ? Number(value) : value;
      }
      if (typeof v === 'bigint') return Number.isSafeInteger(Number(v)) ? Number(v) : String(v);
      return v;
    }));
    return {columns, rows, elapsedMs};
  }
  try { return await Promise.race([run(), abort]); }
  finally {
    clearTimeout(timer);
    worker.terminate();
    if (current === stop) stop = undefined;
  }
}
