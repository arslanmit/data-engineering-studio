import {AsyncDuckDB, VoidLogger} from './vendor/duckdb.js';

let stop;
export function cancel() { stop?.(); }

// Pass the setup as a list if one of its statements returns rows. In one text, DuckDB reports only errors before those rows.
export async function execute(setup, sql, explain=false, most=1000) {
  const query = sql.trim().replace(/;$/, '');
  // A semicolon inside a quoted text ends nothing.
  if (!/^(select|with)\b/i.test(query) || query.replace(/\b[eE]'(?:[^'\\]|''|\\[^])*'|'(?:[^']|'')*'|"(?:[^"]|"")*"|\$(|[A-Za-z_]\w*)\$[^]*?\$\1\$/g, '').includes(';'))
    throw Error('Use one SELECT or WITH statement.');
  cancel();
  const worker = new Worker(new URL('./vendor/duckdb-browser-eh.worker.js', import.meta.url));
  let timer, wait, ready = false;
  const unavailable = reason => Object.assign(Error('DuckDB failed to load. '+reason), {unavailable: true});
  const abort = new Promise((_, reject) => {
    stop = () => reject(Error('Query cancelled.'));
    worker.onerror = () => reject(ready ? Error('DuckDB stopped unexpectedly.') : unavailable('Its worker did not start.'));
    // The worker reports nothing if it cannot fetch its WebAssembly file. Each part of a slow download starts the wait again.
    wait = () => {
      clearTimeout(timer);
      timer = setTimeout(() => reject(ready ? Error('Query exceeded 30 seconds.') : unavailable('Nothing arrived for 30 seconds.')), 30000);
    };
  });
  wait();
  const current = stop;
  async function run() {
    const db = new AsyncDuckDB(new VoidLogger(), worker);
    await db.instantiate(new URL('./vendor/duckdb-eh.wasm', import.meta.url).href, null, wait).catch(error => { throw unavailable(error.message); });
    ready = true;
    wait();
    const con = await db.connect();
    await con.query("SET memory_limit='192MB'; SET autoinstall_known_extensions=false; SET autoload_known_extensions=false; SET enable_external_access=false; SET lock_configuration=true");
    for (const statement of [setup].flat()) await con.query(statement);
    const start = performance.now();
    const table = await con.query(explain ? 'EXPLAIN ANALYZE '+query : 'SELECT * FROM ('+query+'\n) AS answer LIMIT '+(most+1));
    const elapsedMs = performance.now()-start;
    if (table.numRows > most) throw Error(`Over ${most} rows. Aggregate or add LIMIT.`);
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
