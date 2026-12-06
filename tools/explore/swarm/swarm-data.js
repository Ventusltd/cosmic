// swarm-data.js: a swarm ledger (runs/index.json, schema swarm-runs.v1) in the Kuiper engine's own shape.
// Pure functions, no DOM, no placement: POSITIONS ARE THE ENGINE'S. repokuiper.js (cosmic tools/explore/repokuiper/,
// loaded unchanged) computes every position from the ordinals given here, by the law in its lines 46-49 and 107-116.
//
// Shape (cosmic tools/explore/repokuiper/build.py:231-242, the index universe after kuiper_galaxy.py cluster_index,
// lines 199-214): folders [[name, parent, key]] with the swarm at the root; each cluster a ring keyed
// sha256('group:' + label)[:32 bits]; each run a body [name, folder, key, size, role, flags, section, title, synopsis,
// blob, reached, moons, lang, status] keyed by its `k` (sha256(run key)[:32 bits], build.py:84-86); band [0.08, 0.86];
// `uses` / `used_by` as edges [a, b, kind]; the run's turns (notes, by their permanent number n) as moons.
// `seq` is the run's issued key: shown on the card, never fed to the engine as k (it would put every body on the
// ring's inner edge, KUIPER-STUDY section E (a)). Nothing here places by rank.
(function (root) {
'use strict';

const RAW = 'https://raw.githubusercontent.com/Ventusltd/neural-link-between-agents/main/';
const DEFAULT_SWARM = 'SESSIONS/2026-12-05-EXPLORE-CODE-20/SWARM-20261206';
const BAND = [0.08, 0.86];   // kuiper_galaxy.py cluster_index (line 211): a member's band inside its group ring

// colour by role (GridAtlas palette on black: cyan, sky, yellow, green, muted); status is never colour alone
const ROLES = [
  ['coordinator', 'Coordinator', '#00ffff'],
  ['builder', 'Builder', '#66ccff'],
  ['integrator', 'Integrator', '#33ff99'],
  ['flyer', 'Flyer', '#ffff00'],
  ['scope', 'Scope', '#c8ccd4'],
  ['designer', 'Designer', '#ff99cc'],
  ['reviewer', 'Reviewer', '#ffaa44'],
  ['study', 'Study', '#bb99ff'],
  ['tester', 'Tester', '#99ddcc'],
  ['other', 'Other', '#7d8a96'],
];
const ROLE_IX = {}; ROLES.forEach((r, i) => { ROLE_IX[r[0]] = i; });
const FINISHED = { done: 1, ready: 1 };
const MARKED = { blocked: 1, stopped: 1, failed: 1 };

// ?swarm=<folder>: a repository folder path, nothing else (no host, no dot segments)
function swarmFolder(search) {
  let s = null;
  try { s = new URLSearchParams(search || '').get('swarm'); } catch (e) { s = null; }
  if (!s) return DEFAULT_SWARM;
  s = s.replace(/^\/+|\/+$/g, '');
  if (!/^[A-Za-z0-9._-]+(\/[A-Za-z0-9._-]+)*$/.test(s) || s.split('/').some((p) => p === '..' || p === '.')) return DEFAULT_SWARM;
  return s;
}
const indexUrl = (folder) => RAW + folder + '/runs/index.json';
// a repository path (order, report, patch) as its raw URL; the #fragment is kept apart for the reader
function rawUrl(path) {
  if (!path || typeof path !== 'string' || /^[a-z]+:/i.test(path) || path.split('/').includes('..')) return null;
  const j = path.indexOf('#');
  return { url: RAW + (j < 0 ? path : path.slice(0, j)).replace(/^\/+/, ''), frag: j < 0 ? '' : path.slice(j + 1) };
}
// the run's record path in the repository: the key minus its repository name prefix
function recordPath(key) { return String(key || '').replace(/^neural-link-between-agents\//, ''); }

const ms = (t) => { const v = t ? Date.parse(t) : NaN; return isNaN(v) ? null : v; };
// recorded minutes: started to ended, or to the last update while it has no end (never assumed finished)
function minutes(r) {
  const a = ms(r.started), b = ms(r.ended) || ms(r.updated);
  return a != null && b != null && b >= a ? Math.round((b - a) / 60000) : null;
}
function notesOf(r) {
  return (Array.isArray(r.notes) ? r.notes.slice() : []).filter((n) => n && typeof n.n === 'number').sort((a, b) => a.n - b.n);
}
function clusterLabels(ix) {
  const c = ix.clusters;
  const labels = Array.isArray(c) ? c.map((x) => (typeof x === 'string' ? x : x && x.label)) : Object.keys(c || {});
  for (const r of ix.runs || []) if (r.cluster && !labels.includes(r.cluster)) labels.push(r.cluster);
  return labels.filter(Boolean);
}

// ix: the parsed runs/index.json; keyOf(label) -> sha256('group:' + label)[:32 bits] (computed by the caller:
// crypto.subtle in the page, node:crypto in the tests).
function toUniverse(ix, keyOf, folder) {
  const labels = clusterLabels(ix);
  const folders = [['', -1, 0]], where = {};
  for (const l of labels) { where[l] = folders.length; folders.push([l, 0, keyOf(l)]); }
  const runs = (ix.runs || []).filter((r) => r && r.id && Number.isInteger(r.k));
  const at = {}; runs.forEach((r, i) => { at[r.id] = i; });
  const files = runs.map((r) => {
    const st = String(r.status || 'unknown');
    const moons = notesOf(r).map((n) => 'turn ' + n.n);
    const m = minutes(r);
    return [r.id, where[r.cluster] || 0, r.k, Math.max(1, m || 1), ROLE_IX[r.role] != null ? ROLE_IX[r.role] : ROLE_IX.other,
      st === 'queued' ? 0 : 1, '', r.title || r.id, r.summary || '', '', 0, moons, r.model || '', st];
  });
  const seen = new Set(), edges = [], missing = [];
  const add = (a, b) => {
    if (at[a] == null || at[b] == null) { missing.push(a + ' -> ' + b); return; }
    const key = at[a] + ',' + at[b];
    if (a === b || seen.has(key)) return;
    seen.add(key); edges.push([at[a], at[b], 0]);
  };
  for (const r of runs) {
    for (const u of r.uses || []) add(r.id, u);         // r uses u
    for (const u of r.used_by || []) add(u, r.id);      // u uses r
  }
  edges.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
  const name = String(folder || ix.swarm || '').split('/').pop() || 'swarm';
  return {
    schema: 'repokuiper-v1', repo: name, commit: '', cut: ix.generated || '', base: '', gh: '', repo_page: '',
    law: 'run k = sha256(run key)[:32 bits] (as in runs/index.json); cluster k = sha256(\'group:\' + label)[:32 bits]; '
       + 'u = k/2^32; theta = frac(k*0.6180339887498949)*2pi; cluster d = R0*(0.44+0.40*sqrt(u)), R = 0.24*R0; '
       + 'run d = R*(0.08+0.86*sqrt(u)); R0 = 1000',
    fields: ['name', 'folder', 'key', 'minutes', 'role', 'flags(1 started)', 'section', 'title', 'summary', 'blob',
      'reached', 'turns', 'model', 'status'],
    band: BAND, folders, files, edges, roles: ROLES, kinds: ['uses'],
    counts: { runs: files.length, clusters: labels.length, edges: edges.length, edges_unresolved: missing.length },
    unresolved: missing,
  };
}

// counts for the bars: from the runs themselves (the index's own counts are shown beside them when they differ)
function tally(ix) {
  const c = { active: 0, finished: 0, queued: 0, marked: 0, other: 0 };
  for (const r of ix.runs || []) {
    const s = r.status;
    if (s === 'active') c.active++; else if (FINISHED[s]) c.finished++; else if (s === 'queued') c.queued++;
    else if (MARKED[s]) c.marked++; else c.other++;
  }
  return c;
}
function activeRuns(ix) {
  return (ix.runs || []).filter((r) => r.status === 'active').sort((a, b) => (a.seq - b.seq));
}
function elapsed(msNum) {
  if (msNum == null || msNum < 0) return null;
  const s = Math.floor(msNum / 1000), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
  const p = (n) => String(n).padStart(2, '0');
  return (h ? h + ':' + p(m) : String(m)) + ':' + p(x);
}
// the order path may name an entry of a JSON file (PACKAGES.json#WP01): find it, else the whole text
function pick(text, frag) {
  if (!frag) return text;
  let d = null; try { d = JSON.parse(text); } catch (e) { return text; }
  const hit = (o) => o && typeof o === 'object' && ['id', 'wp', 'WP', 'key', 'name'].some((k) => o[k] === frag);
  const walk = (o, depth) => {
    if (!o || typeof o !== 'object' || depth > 4) return null;
    if (!Array.isArray(o) && Object.prototype.hasOwnProperty.call(o, frag)) return o[frag];
    for (const v of Array.isArray(o) ? o : Object.values(o)) { if (hit(v)) return v; const w = walk(v, depth + 1); if (w) return w; }
    return null;
  };
  const f = walk(d, 0);
  if (!f) return text;
  return typeof f === 'object' && typeof f.prompt === 'string' ? f.prompt + '\n\n' + JSON.stringify(Object.assign({}, f, { prompt: undefined }), null, 1) : JSON.stringify(f, null, 1);
}

const api = { RAW, DEFAULT_SWARM, BAND, ROLES, swarmFolder, indexUrl, rawUrl, recordPath, minutes, notesOf, clusterLabels,
  toUniverse, tally, activeRuns, elapsed, pick };
if (typeof module !== 'undefined' && module.exports) module.exports = api;
root.SwarmData = api;
})(typeof window !== 'undefined' ? window : globalThis);
