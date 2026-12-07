// Journey TF15 (orders/TESTFIX-20.md): GridAtlas to 3D and back, addresses and Back. A2's headless harness.
// GridAtlas's own cartridge (atlas/modules/202612061920-drone-view-handoff.js, read from a GridAtlas checkout, not copied)
// writes the address a card's "3D" opens; Drone View opens that address at 360x800, 390x844, 430x932 and 844x390, at 60 and
// 20 pictures a second, at Thorpe Marsh 400 kV, Cleve Hill (REPD 6502) and Abham. Checks:
//   land    the card's point is on the crosshair within 2 m, heading north, in a hover (no flight after landing), at the
//           range GridAtlas's zoom gives across this screen (within 5 %);
//   out     the way back (PILOT.handoff.gridatlasURL) names the same place to 5 decimals, the same zoom within 0.02, REPD 6502
//           for Cleve Hill, source_app=pilot; GridAtlas's own reader would accept it (its deep-link keys);
//   back    no history entry at load; after a touch and the GO sheet, Back closes the sheet and the address is unchanged;
//           after Fly here elsewhere, Back flies back to the landing place; then Back leaves the page (to GridAtlas).
// Run: PILOT_THEME=<tree>/tools/explore/theme GRIDATLAS=<gridatlas checkout> node gridatlas_round_trip.mjs
// Lane TF15. Apache-2.0. Points: OpenStreetMap contributors (ODbL) via GridAtlas atlas-v9; REPD 6502 via GridAtlas's registry.
import fs from 'node:fs';
import path from 'node:path';
import vm from "node:vm";
import { execSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = [process.env.PILOT_HEADLESS, path.resolve(HERE, '..'), '/tmp/vk/build/A2/headless']
  .filter(Boolean).map(d => path.resolve(d)).find(d => fs.existsSync(path.join(d, 'pilot-headless.mjs')));
if (!HL) { console.log('gridatlas round trip: skipped, no harness'); process.exit(0); }
const { openPage } = await import(pathToFileURL(path.join(HL, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HL, 'check.mjs')).href);
const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '../..');
const GA = process.env.GRIDATLAS || '/home/claude/gridatlas';
const RATES = (process.env.TRIP_RATES || '60,20').split(',').map(Number);
const SIZES = (process.env.TRIP_SIZES || '390x844,360x800,430x932,844x390').split(',').map(s => s.split('x').map(Number));
const PLACES = [
  { name: 'Thorpe Marsh Substation', lat: 53.5755438, lon: -1.0894264, zoom: 14.2 },
  { name: 'Cleve Hill Solar Project', lat: 51.338767, lon: 0.913885, zoom: 13, repd: '6502',
    page: '?repd_ref=6502&latitude=51.338767&longitude=0.913885&zoom=13&technology=solar&project=Cleve%20Hill%20Solar%20Project',
    text: 'Cleve Hill Solar Project REPD 6502' },
  { name: 'Abham Substation', lat: 50.4716794, lon: -3.7303549, zoom: 12.6 },
];

// ---------------------------------------------------------------- GridAtlas's cartridge, run as written
function gaCartridge() {   // GRIDATLAS=<checkout> reads its working tree; by default the clone's origin/main (what is live)
  const file = 'atlas/modules/202612061920-drone-view-handoff.js';
  if (process.env.GRIDATLAS) { try { return fs.readFileSync(path.join(GA, file), 'utf8'); } catch (e) { return null; } }
  try { return execSync(`git -C ${GA} show origin/main:${file}`, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }); } catch (e) { return null; }
}
const GA_SRC = gaCartridge();
// The address a card's "3D" carries: the cartridge's own arm() on a stand-in card, as a tap would refresh it
function gaCardAddress(place) {
  const search = place.page || '';
  const links = [];
  const el = (tag) => ({ tag, attrs: {}, children: [], style: {}, listeners: {}, textContent: '', parentNode: null,
    setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
    removeAttribute(k) { delete this.attrs[k]; }, addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); },
    appendChild(c) { c.parentNode = this; this.children.push(c); if (c.tag === 'a') links.push(c); return c; },
    insertBefore(c) { return this.appendChild(c); }, querySelector() { return null; }, querySelectorAll() { return []; }, isConnected: true });
  const content = el('div'); content.textContent = place.text || place.name;
  const box = { querySelector: s => (s === '.maplibregl-popup-content' ? content : null) };
  function Popup() {} Popup.prototype.addTo = function () { return this; };
  Popup.prototype.getElement = function () { return box; };
  Popup.prototype.getLngLat = function () { return { lat: place.lat, lng: place.lon }; };
  const map = { getCenter: () => ({ lat: place.lat, lng: place.lon }), getZoom: () => place.zoom };
  const win = { location: { search }, __GRIDATLAS_V9_MAP__: map, maplibregl: { Popup }, setInterval: () => 0, clearInterval() {} };
  const doc = { createElement: el, getElementById: () => null };
  win.window = win;
  vm.runInNewContext(GA_SRC, { window: win, document: doc, URLSearchParams, WeakSet, Object, Math, Number, String, RegExp, Array, encodeURIComponent });
  new Popup().addTo();
  const link = links[0];
  if (!link) return null;
  (link.listeners.pointerdown || []).forEach(f => f({ stopPropagation() {} }));
  return { href: link.getAttribute('href'), api: win.__GRIDATLAS_MODULES__ && win.__GRIDATLAS_MODULES__.droneViewHandoff };
}

function q(href) { const i = href.indexOf('?'); return Object.fromEntries(new URLSearchParams(i < 0 ? '' : href.slice(i + 1).split('#')[0])); }
const RAD = Math.PI / 180;
function metres(a, b) { const x = (b.lon - a.lon) * RAD * Math.cos((a.lat + b.lat) / 2 * RAD), y = (b.lat - a.lat) * RAD; return Math.hypot(x, y) * 6371008.8; }

const t = suite('TF15 GridAtlas to 3D and back');
const FAILS = [];
function ok(what, fn, opts) { if (process.env.TRIP_KEEPGOING !== '1') return t.ok(what, fn, opts); try { return t.ok(what, fn, opts); } catch (e) { FAILS.push(what + ': ' + String(e.message).split('\n')[0]); } }
if (!GA_SRC) { t.ok('GridAtlas cartridge readable', () => assert.fail('no ' + GA)); await t.done(); process.exit(1); }
const hasFuse = fs.existsSync(path.join(THEME, 'pilot-fuse.js'));

for (const place of PLACES) {
  const card = gaCardAddress(place);
  ok(`${place.name}: GridAtlas card writes a Drone View address`, () => {
    assert.ok(card && card.href, 'no address');
    const a = q(card.href);
    assert.equal(+a.latitude, Math.round(place.lat * 1e6) / 1e6); assert.equal(+a.longitude, Math.round(place.lon * 1e6) / 1e6);
    assert.equal(+a.zoom, place.zoom); assert.equal(a.source_app, 'gridatlas');
    assert.equal(a.node, place.repd ? 'repd:' + place.repd : undefined);
  });
  if (!card || !card.href) continue;
  const query = card.href.slice(card.href.indexOf('?'));
  for (const [w, h] of SIZES) for (const fps of RATES) {
    const tag = `${place.name} ${w}x${h} ${fps}fps`;
    const page = openPage({ theme: THEME, width: w, height: h, url: query, referrer: 'https://gridatlas.globalgrid2050.com/',
      storage: { 'p-grid-on': { 400: false, 275: false, 132: false, 66: false, subs: false } } });
    const step = 1000 / fps;
    page.until(() => window.PILOT && PILOT.debug().ready && !PILOT.debug().flight, { what: 'the page and its landing', step });
    page.run(1500, { step });
    const st = page.eval(() => {
      const c0 = PILOT.camLL();
      const c = PILOT.camLL(), H = PILOT.handoff;
      return { land: { lat: c0.lat, lon: c0.lon }, cam: c, aim: H && H.aim ? H.aim() : null, flight: PILOT.debug().flight, hist: history.length, href: location.href,
        out: H && H.gridatlasURL ? H.gridatlasURL() : null, fuse: !!PILOT.fuse, landed: H && H.landed ? H.landed() : null,
        range: H && H.rangeForZoom ? H.rangeForZoom(+new URLSearchParams(location.search).get('zoom'), c.lat, innerWidth, innerHeight) : null,
        rangeTo: H && H.rangeTo && H.aim && H.aim() ? H.rangeTo(H.aim().lat, H.aim().lon) : null };
    });
    ok(`${tag}: lands with the card's point on the crosshair (2 m), heading north`, () => {
      assert.ok(st.aim, 'no crosshair place (no PILOT.handoff.aim): the core cannot say where it looks');
      const d = metres(place, st.aim); assert.ok(d <= 2, `crosshair is ${d.toFixed(1)} m from the card's point (${st.aim.by})`);
      const hd = ((st.cam.hdg % 360) + 360) % 360; assert.ok(Math.min(hd, 360 - hd) < 1, `heading ${hd.toFixed(1)}`);
    }, hasFuse ? {} : { unless: 'no pilot-fuse.js in this tree: the core swoops to the point (live 7fde555)' });
    ok(`${tag}: in a hover at the range GridAtlas's zoom gives (5 %)`, () => {
      assert.ok(!st.flight, 'still flying');
      assert.ok(st.range > 0 && st.rangeTo > 0, `range ${st.range} rangeTo ${st.rangeTo}`);
      const k = st.rangeTo / st.range; assert.ok(Math.abs(k - 1) < 0.05, `range ${Math.round(st.rangeTo)} m, zoom says ${Math.round(st.range)} m (x${k.toFixed(3)})`);
    }, hasFuse ? {} : { unless: 'no pilot-fuse.js in this tree' });
    ok(`${tag}: the way out names the same place, zoom and reference`, () => {
      assert.ok(st.out, 'no way out address');
      const o = q(st.out);
      assert.equal(o.latitude, place.lat.toFixed(5)); assert.equal(o.longitude, place.lon.toFixed(5));
      // GridAtlas's reader frames a link's zoom by its width: shown = zoom + log2(max(width, 320) / 393) (sld-without-layout.js)
      const shown = +o.zoom + Math.log2(Math.max(w, 320) / 393);
      assert.ok(Math.abs(shown - place.zoom) <= 0.02, `GridAtlas would show zoom ${shown.toFixed(2)} for ${place.zoom} (link zoom ${o.zoom})`);
      assert.equal(o.repd_ref, place.repd);
      assert.equal(o.source_app, 'pilot');
      assert.ok(/^https:\/\/gridatlas\.globalgrid2050\.com\/\?/.test(st.out), st.out.split('?')[0]);
    }, hasFuse ? {} : { unless: 'no pilot-fuse.js in this tree: no way out but Back' });
    ok(`${tag}: no history entry at load`, () => assert.equal(st.hist, 1));
    // Back with the GO sheet open, then after a Fly here elsewhere, then leave
    page.tap(Math.round(w / 2), Math.round(h / 3)); page.run(400, { step });
    page.eval(() => PILOT.closePanel && PILOT.closePanel()); page.run(200, { step });
    page.eval(() => PILOT.openPanel('menu')); page.run(300, { step });
    const s1 = page.eval(() => ({ open: PILOT.openPanelName(), hist: history.length, href: location.href.split('#')[0] }));
    page.eval(() => history.back()); page.run(500, { step });
    const s2 = page.eval(() => ({ open: PILOT.openPanelName(), href: location.href.split('#')[0], nav: 0 }));
    ok(`${tag}: Back closes the GO sheet and keeps the address`, () => {
      assert.equal(s1.open, 'menu'); assert.equal(s1.hist, 2, 'one entry of ours while the sheet is open');
      assert.ok(!s2.open, 'sheet still open: ' + s2.open); assert.equal(s2.href, s1.href);
      assert.equal(page.navigations().length, 0, 'left the page: ' + JSON.stringify(page.navigations()));
    });
    const away = { lat: place.lat + 0.03, lon: place.lon + 0.03 };
    page.eval((a) => { PILOT.flyTo(a.lat, a.lon, { instant: true, source: 'test' }); return 1; }, away);
    page.until(() => !PILOT.debug().flight, { what: 'the flight away', step }); page.run(800, { step });
    page.eval(() => history.back()); page.run(300, { step });
    page.until(() => !PILOT.debug().flight, { what: 'the flight back', step }); page.run(500, { step });
    const s3 = page.eval(() => ({ cam: PILOT.camLL(), aim: PILOT.handoff && PILOT.handoff.aim ? PILOT.handoff.aim() : null }));
    ok(`${tag}: Back after Fly here returns to the landing place`, () => {
      const d = s3.aim ? metres(place, s3.aim) : metres(st.land, s3.cam);   // no crosshair API (live): the landing camera
      assert.ok(d < 300, `${Math.round(d)} m from the landing place`);
      assert.equal(page.navigations().length, 0, 'left the page: ' + JSON.stringify(page.navigations()));
    });
    page.eval(() => history.back()); page.run(500, { step });
    const nav = page.navigations();
    ok(`${tag}: then Back leaves Drone View for GridAtlas`, () => {
      assert.ok(nav.some(n => /leaves the page/.test(n.how)), 'did not leave: ' + JSON.stringify(nav) + ' ' + JSON.stringify(page.eval(() => PILOT.posHistory && PILOT.posHistory._state())));
    });
    { const bad = await page.done(); if (bad.length) FAILS.push(tag + ': page problems ' + JSON.stringify(bad.map(b => b.kind + ': ' + b.message)).slice(0, 400)); }
  }
}
if (FAILS.length) { console.log('FAILED ' + FAILS.length + ':\n  ' + FAILS.join('\n  ')); process.exit(1); }
await t.done();
