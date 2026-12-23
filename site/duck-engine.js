import {AsyncDuckDB, VoidLogger} from './vendor/duckdb.js';

let stop;
export function cancel() { stop?.(); }

// Pass the setup as a list if one of its statements returns rows. In one text, DuckDB reports only errors before those rows.
export async function execute(setup, sql, explain=false) {
  const query = sql.trim().replace(/;$/, '');
  if (!/^(select|with)\b/i.test(query) || query.includes(';'))
    throw Error('Use one SELECT or WITH statement.');
  cancel();
  const worker = new Worker(new URL('./vendor/duckdb-browser-eh.worker.js', import.meta.url));
  let timer;
  const abort = new Promise((_, reject) => {
    stop = () => reject(Error('Query cancelled.'));
    worker.onerror = () => reject(Error('DuckDB worker failed to load.'));
    timer = setTimeout(() => reject(Error('Query exceeded 30 seconds.')), 30000);
  });
  const current = stop;
  async function run() {
    const db = new AsyncDuckDB(new VoidLogger(), worker);
    await db.instantiate(new URL('./vendor/duckdb-eh.wasm', import.meta.url).href);
    const con = await db.connect();
    await con.query("SET memory_limit='192MB'; SET autoinstall_known_extensions=false; SET autoload_known_extensions=false; SET enable_external_access=false; SET lock_configuration=true");
    for (const statement of [setup].flat()) await con.query(statement);
    const start = performance.now();
    const table = await con.query(explain ? 'EXPLAIN ANALYZE '+query : 'SELECT * FROM (\n'+query+'\n) AS answer LIMIT 1001');
    const elapsedMs = performance.now()-start;
    if (table.numRows > 1000) throw Error('Over 1000 rows. Aggregate or add LIMIT.');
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
