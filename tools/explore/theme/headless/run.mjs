// Run the headless tests: every test_*.mjs in this folder, each in its own node process, with a wall-time table.
//   node tools/explore/theme/headless/run.mjs [--strict] [--no-skip] [name ...]        another tree: PILOT_THEME=<its theme folder>
// --strict sets HEADLESS_STRICT=1: a check of a feature this tree does not have yet fails instead of xfail.
// --no-skip sets HEADLESS_NOSKIP=1: a test that had to skip (no GridAtlas clone) fails instead of passing empty.
// Exit 0 when every file exits 0. No browser, no slot, no network.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';

const HERE = path.dirname(fileURLToPath(import.meta.url)), args = process.argv.slice(2), strict = args.includes('--strict'), noskip = args.includes('--no-skip'), want = args.filter(a => !a.startsWith('--'));
const files = fs.readdirSync(HERE).filter(f => /^test_.*\.mjs$/.test(f)).sort().filter(f => !want.length || want.some(w => f.includes(w)));
const env = { ...process.env, HEADLESS_QUIET: process.env.HEADLESS_QUIET || '1', ...(strict ? { HEADLESS_STRICT: '1' } : {}), ...(noskip ? { HEADLESS_NOSKIP: '1' } : {}) }, rows = [], t0 = performance.now();
let bad = 0;
for (const f of files) {
  const s = performance.now(), r = spawnSync(process.execPath, [path.join(HERE, f)], { env, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  const secs = (performance.now() - s) / 1000, out = (r.stdout || '').trimEnd().split('\n'), last = out[out.length - 1] || '';
  for (const line of out) if (/^\s+(xfail|skip|FAIL)/.test(line)) console.log(`${f}:${line.slice(0, 300)}`);
  if (r.status !== 0) { bad++; console.log((r.stderr || '').split('\n').slice(0, 30).join('\n')); }
  rows.push([f, r.status === 0 ? 'ok' : 'FAILED', secs.toFixed(2) + ' s', last.replace(/^headless /, '')]);
}
const w = [0, 1, 2].map(i => Math.max(...rows.map(r => r[i].length)));
for (const r of rows) console.log(`${r[0].padEnd(w[0])}  ${r[1].padEnd(w[1])}  ${r[2].padStart(w[2])}  ${r[3]}`);
console.log(`${files.length} files, ${bad} failed, ${((performance.now() - t0) / 1000).toFixed(1)} s in all (theme ${process.env.PILOT_THEME || path.resolve(HERE, '..')}${strict ? ', strict' : ''})`);
process.exit(bad ? 1 : 0);
