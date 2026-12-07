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

// Views and layers (owner addendum 62: views are added as layers, never swapped; TF15's panel, learned from GridAtlas's).
// Each ground view's row names what its ground is made of; each layer row says its state, and a layer that is not loaded
// says so (GridAtlas's rule unloaded-layer-reported-as-unloaded): never an empty count, never 0.
export const VIEW_WORDS = {
  satellite: 'Satellite: photographs (picture date not recorded) on the terrain model (not LiDAR)',
  dark: 'Dark view navigator: stylised grid on procedural ground, no imagery; the offline default',
  slate: 'Slate ground: procedural surface with horizon haze, on the terrain model (not LiDAR)',
  lidar: 'LiDAR ground: measured (EA LiDAR 1 m, survey year not stated) where surveyed; terrain model (not LiDAR) elsewhere, marked',
  map: 'Map: flat map tiles (CARTO), no heights'
};
const VIEW_GROUND = /terrain model \(not LiDAR\)|procedural|measured \((EA|Environment Agency) LiDAR|no heights/;
export const LAYER_STATES = { on: /\bon\b|drawn|shown/i, loading: /\bloading\b/i, off: /\boff\b|switched off/i,
  notLoaded: /\bnot loaded\b/i, failed: /could not load|failed to load|unavailable/i, notBuilt: /not built|not in this release/i };
// the ground attribute a ground row carries, and the words its row must then hold
export const GROUND_ATTR = { 'terrain-model': /terrain model \(not LiDAR\)/, procedural: /\bprocedural\b/, measured: /\bmeasured \((EA|Environment Agency) LiDAR/, flat: /\bno heights\b/ };

/** The problems with one ground view's row: it must say what the ground is made of (and a LiDAR word its survey year). */
export function checkGroundView(text) {
  const t = String(text == null ? '' : text), out = [];
  if (!t.trim()) return ['empty row'];
  if (!VIEW_GROUND.test(t)) out.push('does not say what the ground is: terrain model (not LiDAR), procedural, measured (EA LiDAR ...), or no heights');
  if (/\bmeasured\b/.test(t) && /LiDAR/.test(t) && !/\b(19|20)\d\d\b|survey year not stated/.test(t)) out.push('a LiDAR value without its survey year (or "survey year not stated")');
  return out;
}
// A model layer's row also says how its things are placed and drawn, where a phone shows it: TF20's browser run 2 measured
// 4c's pylon label at x 3,927 px of a 390 px credit line (one clipped line), so the row is where it can be read.
export const MODEL_LAYERS = ['pylons', 'substations', 'subs', 'fences', 'massing', 'meshes', 'ground', 'towers'];   // ids as ENGINE-1's catalogue names them, 'grid:' prefix ignored
export const LAYER_WORDS = { pylons: 'Pylons: estimated positions (mapped points of the line); shape and sag procedural (by voltage class)',
  substations: 'Substations: mapped points and outlines (OpenStreetMap); columns by voltage class (procedural)' };
/** The problems with one layer row. state: 'on' | 'loading' | 'off' | 'notLoaded' | 'failed' | 'notBuilt' (what the layer really is);
    id: the layer's id; a model layer's row must carry a provenance word as well. */
export function checkLayerRow(text, state, id) {
  const t = String(text == null ? '' : text), out = [];
  if (!t.trim()) return ['empty row'];
  if (id && state !== 'notBuilt' && MODEL_LAYERS.includes(String(id).replace(/^grid:/, '')) && checkLabel(t).length) out.push('a model layer whose row does not say how its things are placed or drawn (estimated, mapped, procedural, measured, LiDAR-derived)');
  if (state && state !== 'on' && !LAYER_STATES[state].test(t)) out.push(`the layer is ${state} but its row does not say so`);
  if (state && state !== 'on' && /(^|[^\d.,])0 (sections?|sites?|lines?|projects?|pylons?|towers?|items?)\b/i.test(t)) out.push('a count of 0 for a layer that is not drawn: say not loaded, off or could not load');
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
  const views = Object.values(VIEW_WORDS).filter(v => checkGroundView(v).length).map(v => 'view words should pass: ' + v);
  const badViews = ['Satellite (default): imagery near the camera, dark wireframe out to the horizon.', 'LiDAR ground: measured (EA LiDAR 1 m)']
    .filter(v => !checkGroundView(v).length).map(v => 'view should fail: ' + v);
  const rows = [['132 kV lines · not loaded (2.8 MB)', 'notLoaded'], ['Not loaded yet. The register (about 1.7 MB) loads when you switch the layer on or search.', 'notLoaded'],
    ['UKPN secondaries unavailable: Failed to fetch', 'failed'], ['Lightning OFF', 'off'], ['400 kV lines 4,106 sections', 'on']]
    .filter(([r, st]) => checkLayerRow(r, st).length).map(([r]) => 'row should pass: ' + r);
  const badRows = [['132 kV lines 0 sections', 'notLoaded'], ['REPD projects', 'notLoaded'], ['Pylons 0 pylons', 'off']]
    .filter(([r, st]) => !checkLayerRow(r, st).length).map(([r]) => 'row should fail: ' + r);
  const modelRows = Object.entries(LAYER_WORDS).filter(([id, r]) => checkLayerRow(r, 'on', id).length).map(([, r]) => 'model row should pass: ' + r)
    .concat(checkLayerRow('Pylons', 'on', 'pylons').length ? [] : ['model row should fail: Pylons'])
    .concat(checkLayerRow('Substations', 'on', 'grid:subs').length ? [] : ['model row should fail: Substations (grid:subs)'])
    .concat(checkLayerRow('LiDAR substation meshes', 'on', 'meshes').length ? [] : ['model row should fail: LiDAR substation meshes'])
    .concat(checkLayerRow('LiDAR substation meshes, not in this release', 'notBuilt', 'meshes').length ? ['not-built row should pass: LiDAR substation meshes, not in this release'] : []);
  return [...views, ...badViews, ...rows, ...badRows, ...modelRows,
    ...good.filter(([s, k]) => checkLabel(s, { kind: k }).length).map(([s]) => 'should pass: ' + s),
          ...bad.filter(([s, k]) => !checkLabel(s, { kind: k }).length).map(([s]) => 'should fail: ' + s)];
}
