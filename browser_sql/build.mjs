import { build } from 'esbuild';
import { mkdir, copyFile } from 'node:fs/promises';

const target = '../site/vendor';
await mkdir(target, {recursive:true});
await build({
  stdin:{contents:"export {AsyncDuckDB,VoidLogger} from '@duckdb/duckdb-wasm'",resolveDir:process.cwd()},
  bundle:true,format:'esm',minify:true,outfile:target+'/duckdb.js'
});
for (const file of ['duckdb-browser-mvp.worker.js','duckdb-mvp.wasm']) {
  await copyFile('node_modules/@duckdb/duckdb-wasm/dist/'+file,target+'/'+file);
}
