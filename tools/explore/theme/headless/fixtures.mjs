// Synthetic fixtures shared by the headless tests and their browser twins. Invented names and geometry: test data only.
import { lineFeature as line, subFeature as sub, fixtures } from './pilot-headless.mjs';

// The fixture of test_pilot_lines3d.py (FX): made-up lines and substations round Cambridge.
const LA = 52.2053, LO = 0.1218;
export const CAMBRIDGE = { lat: LA, lon: LO };
export const CAMBRIDGE_FX = fixtures({
  'grid_400kv.geojson': [line('Fixture 400 East', 400, [[LA - 0.02, LO + 0.004], [LA, LO + 0.004], [LA + 0.02, LO + 0.004]])],
  'grid_275kv.geojson': [line('Fixture 275 cable', 275, [[LA - 0.02, LO - 0.004], [LA + 0.02, LO - 0.004]], { location: 'underground' })],
  'grid_132kv.geojson': [line('Fixture 132 overhead', 132, [[LA + 0.002, LO - 0.03], [LA + 0.002, LO + 0.03]], { power: 'line' })],
  'grid_66kv.geojson': [line('Fixture 66 cable', 66, [[LA - 0.004, LO - 0.02], [LA - 0.004, LO + 0.02]], { power: 'cable' })],
  'grid_substations.geojson': [sub('Fixture 400 Sub', 400, LA + 0.006, LO + 0.004), sub('Fixture 132 Sub', 132, LA + 0.002, LO + 0.01),
                               sub('Fixture 33 Sub', 33, LA - 0.004, LO), sub('Fixture voltage-unknown Sub', 0, LA - 0.001, LO + 0.002)]
});
export const GRID_ALL_OFF = { 400: false, 275: false, 132: false, 66: false, subs: false };
export const GRID_ALL_ON = { 400: true, 275: true, 132: true, 66: true, subs: true };
