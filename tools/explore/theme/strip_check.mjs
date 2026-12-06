// Drone View (B14): proof that the served copy of a script is the same program as its source.
//   node tools/explore/theme/strip_check.mjs <source.js> <served.js> [<source.js> <served.js> ...]
// Each pair is read by acorn, an independent JavaScript parser (not pilot_strip.py's tokenizer), as a list of tokens
// with the comments left out. The two lists must be equal token for token, type and value (a regular expression by
// its pattern and flags, a template by its raw text), and the served copy must have the same number of lines.
// Prints one line per pair and "N passed, M failed". Exit 0 only when all pass; 2 when acorn cannot be found
// (ACORN=<path to acorn's package folder>, or /opt/npm-tools or /opt/node-tools, where the deploy installs it).
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
function findAcorn() {
  const tries = [process.env.ACORN, '/opt/npm-tools/node_modules/acorn', '/opt/node-tools/node_modules/acorn', 'acorn'].filter(Boolean);
  for (const t of tries) { try { return require(t); } catch (e) { /* next */ } }
  return null;
}
const acorn = findAcorn();
if (!acorn) { console.log('strip_check: acorn not found (set ACORN)'); process.exit(2); }

function tokens(text) {
  const out = [];
  for (const t of acorn.tokenizer(text, { ecmaVersion: 'latest', sourceType: 'script', allowHashBang: true })) {
    const v = t.type.label === 'regexp' ? t.value.pattern + '/' + t.value.flags
      : t.type.label === 'template' ? JSON.stringify(text.slice(t.start, t.end)) : String(t.value);
    out.push(t.type.label + ' ' + v);
  }
  return out;
}

const args = process.argv.slice(2);
let ok = 0, bad = 0;
for (let i = 0; i + 1 < args.length; i += 2) {
  const a = fs.readFileSync(args[i], 'utf8'), b = fs.readFileSync(args[i + 1], 'utf8'), name = path.basename(args[i]);
  try {
    const ta = tokens(a), tb = tokens(b);
    let k = 0; while (k < ta.length && k < tb.length && ta[k] === tb[k]) k++;
    const la = a.split('\n').length, lb = b.split('\n').length;
    if (k !== ta.length || k !== tb.length) { bad++; console.log(`FAIL ${name}: token ${k} differs: ${ta[k]} | ${tb[k]}`); }
    else if (la !== lb) { bad++; console.log(`FAIL ${name}: ${la} lines in the source, ${lb} served`); }
    else { ok++; console.log(`ok   ${name}: ${ta.length} tokens equal, ${la} lines, ${a.length} -> ${b.length} bytes`); }
  } catch (e) { bad++; console.log(`FAIL ${name}: ${e.message}`); }
}
console.log(`${ok} passed, ${bad} failed`);
process.exit(bad ? 1 : 0);
