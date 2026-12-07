// The words for the model (VR-1 lane B; TF20 owns them: school/LIDAR-1-PROCEDURAL-SPEC.md section 5; the table is in
// Neural context/honesty-and-tone.md). Every number or shape the model draws carries one provenance word, with its source
// or its rule in brackets; a LiDAR word always carries its survey year or says it is not stated; unknown is never 0.
// checkLabel(text, { kind }) returns the problems with one label (an empty list when it is fine). Used by
// test_model_labels.mjs; ENGINE-1's lookups (towerHeight, siteMassing, ground) and Grid Explorer's walk can use it as is.
// No dependency, no DOM. Lane TF20. Apache-2.0.

export const WORDS = ['measured', 'LiDAR-derived', 'procedural', 'mapped', 'estimated', 'terrain model', 'unknown', 'not stated'];

// the five states of the ground, as the readout and the walk line say them
export const GROUND = {
  measured: /\bmeasured \((EA|Environment Agency) LiDAR[^)]*?(\b(19|20)\d\d\b|survey year not stated)[^)]*\)/,
  blended: /\bLiDAR and terrain model blended \(edge of the survey\)/,
  model: /\bterrain model \(not LiDAR\)/,
  flat: /\bflat \(no terrain here\)/,
  unknown: /\bunknown \(terrain not loaded[^)]*\)/
};

const WORD_RX = /\b(measured|LiDAR-derived|procedural|mapped|estimated|terrain model|unknown|not stated)\b|drawn by voltage class|by voltage class/i;
const LIDAR_WORD = /\b(measured|LiDAR-derived)\b/;
const YEAR = /\b(19|20)\d\d\b|survey year not stated/;
const ZERO_M = /(^|[^\d.])0(\.0+)? ?m\b/;

/** The problems with one label. opts.kind: 'ground' asks for one of the five ground states. */
export function checkLabel(text, opts = {}) {
  const t = String(text == null ? '' : text), out = [];
  if (!t.trim()) return ['empty label'];
  if (!WORD_RX.test(t)) out.push('no provenance word (measured, LiDAR-derived, procedural, mapped, estimated, terrain model, unknown)');
  if (LIDAR_WORD.test(t) && /\b(LiDAR|EA|Environment Agency)\b/.test(t) && !YEAR.test(t)) out.push('a LiDAR value without its survey year (or "survey year not stated")');
  if (/\b(unknown|not stated|not loaded)\b/i.test(t) && ZERO_M.test(t)) out.push('"0 m" beside an unknown');
  if (opts.kind === 'ground' && !Object.values(GROUND).some(rx => rx.test(t))) out.push('not one of the five ground states');
  return out;
}

/** Self-check: good labels pass, bad ones fail. Returns the list of examples that came out wrong. */
export function selfCheck() {
  const good = [
    ['Ground 12.4 m, measured (EA LiDAR 1 m, 2019)', 'ground'], ['Ground 12 m, terrain model (not LiDAR)', 'ground'],
    ['Ground unknown (terrain not loaded)', 'ground'], ['Ground 30 m, LiDAR and terrain model blended (edge of the survey)', 'ground'],
    ['Ground 12 m, measured (EA LiDAR 1 m, survey year not stated)', 'ground'],
    ['Height 48 m, LiDAR-derived (EA, 2019)'], ['Height 50 m, procedural (typical 400 kV)'], ['outline mapped (OpenStreetMap)'],
    ['Pylons stand at the mapped points of the line: estimated positions. Shape and sag drawn by voltage class, not surveyed.']];
  const bad = [
    ['Ground 0 m (terrain not loaded): unknown'], ['Height 48 m, LiDAR-derived (EA)'], ['Ground 12 m AMSL', 'ground'],
    ['Height 50 m'], [''], ['Ground 12 m, measured (EA LiDAR 1 m)', 'ground']];
  return [...good.filter(([s, k]) => checkLabel(s, { kind: k }).length).map(([s]) => 'should pass: ' + s),
          ...bad.filter(([s, k]) => !checkLabel(s, { kind: k }).length).map(([s]) => 'should fail: ' + s)];
}
