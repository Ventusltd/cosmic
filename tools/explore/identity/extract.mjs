// identity/extract.mjs — run the estate's OWN extraction code over the Explore Code files.
//
// Nothing here re-implements a hash. Two estate modules are executed unchanged:
//   * stars/modular-star/lib.mjs  (Modular Star: tablet = git blob id, element = sha256 of body lines,
//     family = sha256('js\0' + acorn token key) or functions.py's ast.dump key for Python).
//     lib.mjs imports bare 'acorn', 'acorn-walk', 'acorn-loose' and 'node:sqlite', so genome.py stages a
//     byte-identical copy of lib.mjs + functions.py in a scratch dir next to a node_modules that links the
//     installed acorn/acorn-walk; acorn-loose is not installed on this machine, so the stage holds a shim
//     that throws, and lib.mjs's own catch records "Parse failed" for the (rare) files that need it.
//   * spiders/species/genome-spider/lib/markers.mjs  (genome-spider function hashes, constants and the
//     earth-radius family), imported straight from the read-only source tree (it needs only node:crypto).
//
// Usage: node extract.mjs <staged-lib.mjs> <markers.mjs> <jobs.json> <out.jsonl>
//   jobs.json = [{id, abs, path}], one output line per job.
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';

const [libPath, markersPath, jobsPath, outPath] = process.argv.slice(2);
const lib = await import(pathToFileURL(libPath).href);
const markers = await import(pathToFileURL(markersPath).href);
const jobs = JSON.parse(fs.readFileSync(jobsPath, 'utf8'));
const out = fs.openSync(outPath, 'w');

for (const job of jobs) {
  const bytes = fs.readFileSync(job.abs);
  const rec = { id: job.id, blob: lib.gitBlobId(bytes), sha256: lib.sha256(bytes).toString('hex') };
  const lang = lib.langOf(job.path);
  rec.ms_lang = lang;
  if (lang) {
    const lines = lib.splitLines(bytes);
    const { issue, functions } = lib.extractAny(lang, bytes);
    rec.ms_issue = issue;
    rec.ms_functions = [];
    for (const f of functions) {
      if (f.last > lines.length) continue; // same guard as lib.ingestFile
      const body = Buffer.concat(lines.slice(f.first - 1, f.last));
      rec.ms_functions.push({
        first: f.first, last: f.last, name: f.name, kind: f.kind,
        family_sha: Buffer.from(f.family).toString('hex'),
        element_sha: lib.sha256(body).toString('hex'),
        needs: f.needs ?? null, standalone: !!f.standalone,
      });
    }
  }
  // genome-spider reads files as utf8 text and only scans .js/.mjs/.cjs/.py for markers (spider.mjs:307).
  if (/\.(js|mjs|cjs|py)$/.test(job.path)) {
    const text = bytes.toString('utf8');
    rec.gs_functions = markers.extractFunctions(text);
    rec.gs_constants = markers.extractNamedConstants(text);
    rec.gs_family_hits = markers.extractKnownFamilyHits(text);
  }
  fs.writeSync(out, JSON.stringify(rec) + '\n');
}
fs.closeSync(out);
