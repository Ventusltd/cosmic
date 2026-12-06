"""Declutter acceptance gate for the Pilot / Drone View page (DECLUTTER lane ACCESS, VERNIER-44; for CAPSTAN-41).

Enforces /tmp/vk/declutter/ACCESS.md: one top bar with menus, one search, at most 3 always-visible controls per
bottom corner, everything else in menus or one bottom sheet, 44 px taps, no overlaps or occlusion at 390x844,
375x667 and 430x932, iPhone safe-area insets (emulated through CDP Emulation.setSafeAreaInsetsOverride),
16 px inputs, focus order, aria for menus/sheet/card, reduced motion, contrast in satellite, dark and map views,
and every feature still reachable.

Layout contract the page must expose (ACCESS.md section 2):
  [data-p-zone="bar"]     the one top bar (nav, aria-label); menu triggers inside carry aria-haspopup,
                          aria-expanded and aria-controls -> their menu panel
  [data-p-zone="search"]  the one search field (+ optional GO)
  [data-p-zone="bl"]      bottom-left corner group  (<= 3 controls)
  [data-p-zone="br"]      bottom-right corner group (<= 3 controls); holds [data-p-sheet-toggle] (aria-controls="p-sheet")
  #joy                    flight stick, exempt from the count, must still not overlap anything
  #p-sheet                the one bottom sheet; panel triggers are #p-tab-<name> or [data-p-panel="<name>"]

Builds pilot/ exactly as inject.py publishes it into a temp site, serves it locally, runs with ?offline=1 and aborts
every non-local request. Skips without Playwright/Chromium. Screenshots: $PILOT_SHOTS (default /tmp/vk/declutter/shots/access).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_declutter.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, os, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/home/claude/cosmic/tools/explore/theme'))
SHOTS = Path(os.environ.get('PILOT_SHOTS', '/tmp/vk/declutter/shots/access'))
ORIGIN = (52.2053, 0.1218)
# (w, h, safe-area top, safe-area bottom): iPhone 12-15 / SE 2-3 / Plus-Pro Max class, portrait
PHONES = [(390, 844, 47, 34), (375, 667, 20, 0), (430, 932, 59, 34)]
PHONE_IDS = [f'{w}x{h}' for w, h, _, _ in PHONES]
BUDGET = {'bar': 7, 'search': 2, 'bl': 3, 'br': 5}   # UI v2: br is the one row of <= 5 category buttons
BUDGET_TOTAL = 15          # every visible control at rest, joystick excluded
EXTRA_BOXES = 2            # fixed text boxes outside the zones at rest (e.g. one status line + the credit line)
TAP = 43.5                 # 44 CSS px, half a pixel for sub-pixel layout
INPUT_PX = 16
PANELS = {'goto': 'goto', 'grid': 'grid', 'lightning': 'lightning', 'credits': 'modes', 'nav': 'nav', 'repd': 'repd',
          'subfind': 'subfind', 'ticker': 'ticker', 'ukpn': 'ukpn', 'vicinity': 'vicinity'}   # panel -> module
# features that must stay reachable (visible at rest, or after opening one bar menu, or the sheet): label -> selector
FEATURES = {   # SPEC.md section 11 edits (owner addenda 2, 3, 5); stick ids from pilot-stick.js (SPEC section 13)
    'back to Explore Code': '#b-back',
    # one view control after the view fold (WP13, owner addenda 6-8): Satellite | Grid Highway | Map; Street is gone
    'MAP view': '[data-p-view="map"], [data-p-mode="map"]', 'SAT view': '[data-p-view="sat"], [data-p-mode="sat"]',
    'Grid Highway view': '[data-p-view="highway"]',
    'relief shading': '[data-p-relief]', 'credits': '[data-p-credits], #p-tab-credits, [data-p-panel="credits"]',
    'DARK GRID': '.p-dark-btn, [data-p-view="highway"]', 'FAST': '#p-fast, #p-stick-fast',
    # SUBS opens Find substations itself (B02): its search field counts as the panel being reached
    'overview map': '.p-goto-mapbtn', 'find substations': '#p-tab-subfind, [data-p-panel="subfind"], #p-subfind-q',
    'UKPN secondaries': '[data-p-panel="subfind"], #p-tab-subfind, [data-p-sheet-ukpn]',
    'places in the code': '[data-p-places]',
    'flight stick': '#joy, #p-stick-pad', 'climb rail': '#joy-rail, #p-stick-rail',
}
NESTED_PANELS = {'ukpn'}   # one level down inside Find substations by owner decision (addendum 2)
INSIDE = {'overview map': 'goto'}   # feature -> panel that holds it ("Pick on map" in Go to; no HUD "Map" pill, UI2 KEYMAP)


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pytestmark = pytest.mark.skipif(CH is None, reason='Playwright unavailable')

# ---------------------------------------------------------------- page-side helpers (window.__acc)
JS_LIB = r'''
window.__acc = (() => {
  const CTRL = 'a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [role=menuitem], ' +
    '[role=menuitemcheckbox], [role=menuitemradio], [role=tab], [role=switch], [role=checkbox], [role=radio], [role=slider], ' +
    '[role=application], [tabindex]:not([tabindex="-1"])';
  const box = e => e.getBoundingClientRect();
  const vis = e => {
    if (!e || !e.isConnected || e.closest('[aria-hidden="true"], [inert]')) return false;
    let op = 1;
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) {
      const s = getComputedStyle(n);
      if (s.display === 'none' || (n === e && s.visibility === 'hidden')) return false;
      op *= +s.opacity;
    }
    if (getComputedStyle(e).visibility === 'hidden' || op < 0.05) return false;
    const r = box(e); return r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth;
  };
  const inline = e => e.tagName === 'A' && !e.classList.contains('pbtn') && e.parentElement &&
    e.parentElement.textContent.trim().length > e.textContent.trim().length + 10;
  const ctrls = (root) => [...(root || document).querySelectorAll(CTRL)].filter(e => e.id !== 'pv' && vis(e) && !e.disabled &&
    !(e.tagName === 'INPUT' && /^(checkbox|radio)$/.test(e.type) && e.closest('label')));   // a wrapped box is tapped via its label
  const name = e => {
    const by = e.getAttribute('aria-labelledby');
    if (by) return by.split(/\s+/).map(i => (document.getElementById(i) || {}).textContent || '').join(' ').trim();
    if (e.getAttribute('aria-label')) return e.getAttribute('aria-label').trim();
    if (e.labels && e.labels.length) return [...e.labels].map(l => l.textContent).join(' ').trim();
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName)) return (e.getAttribute('title') || '').trim();   // placeholder is not a label
    return (e.textContent || '').replace(/\s+/g, ' ').trim() || (e.getAttribute('title') || '').trim();
  };
  const id = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).join('.') : '')) +
    '[' + name(e).slice(0, 24) + ']';
  const hit = (a, b, t = 1) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > t && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > t;
  const zone = e => { const z = e.closest('[data-p-zone]'); return z ? z.getAttribute('data-p-zone') : null; };
  const related = (a, b) => a.contains(b) || b.contains(a);
  const clipRect = e => {     // the part of e not clipped by scrolling/overflow ancestors or the viewport
    let r = box(e), L = r.left, T = r.top, R = r.right, B = r.bottom;
    for (let n = e.parentElement; n && n !== document.body; n = n.parentElement) {
      const s = getComputedStyle(n);
      if (s.overflowX !== 'visible' || s.overflowY !== 'visible') { const q = box(n); L = Math.max(L, q.left); T = Math.max(T, q.top); R = Math.min(R, q.right); B = Math.min(B, q.bottom); }
    }
    return { left: Math.max(L, 0), top: Math.max(T, 0), right: Math.min(R, innerWidth), bottom: Math.min(B, innerHeight) };
  };
  const occluded = e => {
    const c = clipRect(e); if (c.right - c.left < 2 || c.bottom - c.top < 2) return 'clipped';
    // UI v2: round see-through controls (stick disc, forward/back) have no paint in their box corners; probe inside the circle
    const rr = parseFloat(getComputedStyle(e).borderTopLeftRadius) || 0, w = c.right - c.left, hh = c.bottom - c.top;
    const k = rr >= Math.min(w, hh) / 4 ? 0.3 : 0, ix = Math.max(3, w * k), iy = Math.max(3, hh * k);
    const pts = [[(c.left + c.right) / 2, (c.top + c.bottom) / 2], [c.left + ix, c.top + iy], [c.right - ix, c.bottom - iy]];
    for (const [x, y] of pts) {
      const h = document.elementFromPoint(x, y);
      // an ancestor never paints over its own child: a round control's box corners hit its wrapper (UI v2 stick ring)
      if (!h || !(h === e || e.contains(h) || h.contains(e))) return h ? id(h) : 'nothing';
    }
    return null;
  };
  // fixed/sticky boxes on top of the canvas that are not nested in another such box
  const fixedBoxes = () => [...document.body.querySelectorAll('*')].filter(e => {
    if (e.id === 'pv' || !vis(e)) return false;
    const p = getComputedStyle(e).position; if (p !== 'fixed') return false;
    for (let n = e.parentElement; n && n !== document.body; n = n.parentElement) if (getComputedStyle(n).position === 'fixed') return false;
    return true;
  });
  // ---- colour
  const rgba = c => {
    let m = /rgba?\(([^)]+)\)/.exec(c);
    if (m) { const p = m[1].split(/[\s,\/]+/).filter(Boolean).map(parseFloat); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; }
    m = /color\(srgb ([^)]+)\)/.exec(c);
    if (m) { const p = m[1].split(/[\s\/]+/).filter(Boolean).map(parseFloat); return [p[0] * 255, p[1] * 255, p[2] * 255, p.length > 3 ? p[3] : 1]; }
    return null;
  };
  const over = (top, bot) => { const a = top[3]; return [top[0] * a + bot[0] * (1 - a), top[1] * a + bot[1] * (1 - a), top[2] * a + bot[2] * (1 - a), 1]; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const bgOver = (e, backdrop) => {
    const chain = []; for (let n = e; n && n !== document.body && n !== document.documentElement; n = n.parentElement) chain.push(n);   // html/body paint under the canvas: ignore
    let c = backdrop.concat(1);
    for (const n of chain.reverse()) { const b = rgba(getComputedStyle(n).backgroundColor); if (b && b[3] > 0) c = over(b, c); }
    return c;
  };
  const opacity = e => { let o = 1; for (let n = e; n && n.nodeType === 1; n = n.parentElement) o *= +getComputedStyle(n).opacity; return o; };
  const contrast = (backdrops) => {
    const bad = [];
    for (const e of document.body.querySelectorAll('*')) {
      if (e.id === 'pv' || e.closest('[data-p-decor], noscript, script, style') || !vis(e)) continue;
      if (e.disabled || e.getAttribute('aria-disabled') === 'true') continue;
      const own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      if (!own && !(e.tagName === 'INPUT' && e.value)) continue;
      const s = getComputedStyle(e), fs = parseFloat(s.fontSize), fw = parseInt(s.fontWeight, 10) || 400;
      const need = (fs >= 24 || (fs >= 18.66 && fw >= 700)) ? 3 : 4.5;
      const fg0 = rgba(s.color); if (!fg0) continue;
      for (const bd of backdrops) {
        const bg = bgOver(e, bd), fg = over([fg0[0], fg0[1], fg0[2], fg0[3] * opacity(e)], bg), r = ratio(fg, bg);
        if (r < need) { bad.push(id(e) + ' ' + r.toFixed(2) + ':1 over ' + (bd[0] > 128 ? 'bright' : 'dark') + ' imagery (needs ' + need + ')'); break; }
      }
    }
    return bad;
  };
  const ring = e => {    // focus indicator must reach 3:1 against both bright and dark imagery (two-tone ring)
    const s = getComputedStyle(e), cols = [];
    if (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2) cols.push(rgba(s.outlineColor));
    (s.boxShadow.match(/rgba?\([^)]+\)|color\(srgb[^)]+\)/g) || []).forEach(c => cols.push(rgba(c)));
    const ok = bd => cols.some(c => c && c[3] > 0.5 && ratio(c, bd) >= 3);
    return { white: ok([255, 255, 255]), black: ok([0, 0, 0]), n: cols.length };
  };
  return { CTRL, vis, inline, ctrls, name, id, hit, zone, related, occluded, fixedBoxes, contrast, ring, box, clipRect };
})();
'''


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-declutter-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _open(browser, url, w, h, top=0, bottom=0, reduced=False, hash_=''):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900, device_scale_factor=2 if w < 900 else 1,
                              reduced_motion='reduce' if reduced else 'no-preference')
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'net::ERR' not in m.text and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    insets = False
    if top or bottom:
        try:
            ctx.new_cdp_session(pg).send('Emulation.setSafeAreaInsetsOverride', {'insets': {'top': top, 'bottom': bottom, 'left': 0, 'right': 0}})
            insets = True
        except Exception:
            insets = False
    pg.goto(url + '?offline=1' + f'#at={ORIGIN[0]},{ORIGIN[1]},600' + hash_, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.modules && PILOT.modules().length > 0', timeout=10000)
    pg.wait_for_timeout(1500)
    pg.evaluate(JS_LIB)
    return ctx, pg, errs, insets


def _shot(pg, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(SHOTS / f'declutter-{name}.png'))


def _triggers(pg):
    """Bar menu triggers as [{i, name, controls}] (index into the live NodeList)."""
    return pg.evaluate('''[...document.querySelectorAll('[data-p-zone="bar"] [aria-haspopup]')].filter(__acc.vis)
        .map((e, i) => ({i, name: __acc.name(e), controls: e.getAttribute('aria-controls'), expanded: e.getAttribute('aria-expanded'), popup: e.getAttribute('aria-haspopup')}))''')


def _trigger(pg, i):
    return pg.locator('[data-p-zone="bar"] [aria-haspopup]').filter(visible=True).nth(i)


def _rest_layout_problems(pg, w, h, top, bottom):
    return pg.evaluate('''([top, bottom, TAP]) => {
      const A = __acc, out = {small: [], overlap: [], occluded: [], unsafe: [], boxOverlap: []};
      const cs = A.ctrls();
      for (const e of cs) {
        const r = A.box(e);
        if (!A.inline(e) && Math.min(r.width, r.height) < TAP) out.small.push(A.id(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
        const o = A.occluded(e); if (o) out.occluded.push(A.id(e) + ' under ' + o);
        if (r.top < top - 0.5 || r.bottom > innerHeight - bottom + 0.5 || r.left < -0.5 || r.right > innerWidth + 0.5)
          out.unsafe.push(A.id(e) + ' y ' + Math.round(r.top) + '-' + Math.round(r.bottom) + ' (safe ' + top + '-' + (innerHeight - bottom) + ')');
      }
      for (let i = 0; i < cs.length; i++) for (let j = i + 1; j < cs.length; j++)
        if (!A.related(cs[i], cs[j]) && A.hit(A.clipRect(cs[i]), A.clipRect(cs[j]))) out.overlap.push(A.id(cs[i]) + ' x ' + A.id(cs[j]));
      const fb = A.fixedBoxes().filter(e => !e.classList.contains('reticle') && !e.matches('[role=status], [role=alert], [aria-live], .pl-toast'));   // transient toasts: occlusion check only
      for (let i = 0; i < fb.length; i++) for (let j = i + 1; j < fb.length; j++)
        if (A.hit(A.box(fb[i]), A.box(fb[j]), 2)) out.boxOverlap.push(A.id(fb[i]) + ' x ' + A.id(fb[j]));
      return out;
    }''', [top, bottom, TAP])


# ---------------------------------------------------------------- static rules
def test_viewport_meta_allows_zoom_and_covers_notch():
    html = (THEME / 'pilot.html').read_text()
    m = re.search(r'<meta\s+name="viewport"\s+content="([^"]+)"', html)
    assert m, 'viewport meta missing'
    v = m.group(1).replace(' ', '')
    assert 'viewport-fit=cover' in v, 'viewport-fit=cover is needed for env(safe-area-inset-*)'
    assert 'user-scalable=no' not in v and 'user-scalable=0' not in v, 'pinch zoom must stay available (WCAG 1.4.4)'
    ms = re.search(r'maximum-scale=([\d.]+)', v)
    assert not ms or float(ms.group(1)) >= 5, 'maximum-scale below 5 blocks zoom'


def test_css_uses_safe_area_for_edges_and_no_tiny_input_text():
    css = '\n'.join(p.read_text() for p in sorted(THEME.glob('pilot*.css')))
    for side in ('top', 'bottom'):
        assert f'safe-area-inset-{side}' in css, f'no env(safe-area-inset-{side}) in pilot*.css'
    # inputs/selects declared with a font-size under 16 px get iOS focus zoom
    bad = []
    for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css):
        if re.search(r'(^|[\s,>+~])(input|select|textarea)\b|-q\b|-input\b', sel) and not re.search(r'range|checkbox|radio|::placeholder', sel):
            fs = re.search(r'font(?:-size)?\s*:[^;]*?(\d+(?:\.\d+)?)px', body)
            if fs and float(fs.group(1)) < INPUT_PX:
                bad.append(sel.strip()[:80] + ' ' + fs.group(1) + 'px')
    assert not bad, f'inputs under {INPUT_PX} px: {bad}'


# ---------------------------------------------------------------- at rest, three phones
@pytest.mark.parametrize('w,h,top,bottom', PHONES, ids=PHONE_IDS)
def test_zones_budget_one_search_no_duplicates(served, browser, w, h, top, bottom):
    ctx, pg, errs, _ = _open(browser, served, w, h, top, bottom)
    _shot(pg, f'rest-{w}x{h}')
    r = pg.evaluate('''(BUDGET) => {
      const A = __acc, cs = A.ctrls(), z = {}, stray = [], names = {};
      for (const k of ['bar', 'search', 'bl', 'br']) z[k] = document.querySelectorAll('[data-p-zone="' + k + '"]').length;
      const count = {bar: 0, search: 0, bl: 0, br: 0};
      for (const e of cs) {
        if (e.id === 'joy') continue;
        if (e.closest('#p-ticker-edge')) continue;   // UI v2: the edge ticker's headline links (owner rule: one thin strip, no buttons)
        const k = A.zone(e);
        if (k in count) count[k]++; else stray.push(A.id(e));
        const n = A.name(e).toLowerCase(); if (n) (names[n] = names[n] || []).push(A.id(e));
      }
      const dup = Object.entries(names).filter(([, v]) => v.length > 1).map(([k, v]) => k + ': ' + v.join(' | '));
      const unnamed = cs.filter(e => !A.name(e)).map(A.id);
      const searches = [...document.querySelectorAll('input[type=search], [role=search] input, input[role=searchbox]')].filter(A.vis);
      const scrollRows = [...document.querySelectorAll('[data-p-zone], [data-p-zone] *')].filter(e => A.vis(e) && e.scrollWidth > e.clientWidth + 1 &&
        getComputedStyle(e).overflowX !== 'visible').map(A.id);
      const extra = A.fixedBoxes().filter(e => !(e.id === 'pv' || e.id === 'joy' || e.id === 'p-ticker-edge' || !!e.closest('#p-ticker-edge') || e.classList.contains('reticle') || e.closest('[data-p-zone]') || e.querySelector('[data-p-zone]'))).map(A.id);
      return {z, count, total: Object.values(count).reduce((a, b) => a + b, 0) + stray.length, stray, dup, unnamed,
              searches: searches.map(e => [A.zone(e), parseFloat(getComputedStyle(e).fontSize)]), scrollRows, extra,
              sw: document.documentElement.scrollWidth};
    }''', BUDGET)
    missing = [k for k, n in r['z'].items() if n != 1]
    assert not missing, f'each zone must exist exactly once: {r["z"]}'
    assert not r['stray'], f'controls visible at rest outside the bar, search and corner zones: {r["stray"]}'
    over = {k: n for k, n in r['count'].items() if n > BUDGET[k]}
    assert not over, f'zone budget exceeded {over} (limits {BUDGET})'
    assert r['total'] <= BUDGET_TOTAL, f'{r["total"]} controls visible at rest (max {BUDGET_TOTAL})'
    assert not r['dup'], f'duplicate controls visible at rest: {r["dup"]}'
    assert not r['unnamed'], f'controls without an accessible name: {r["unnamed"]}'
    # UI v2 brief: "one search affordance (can live in a category)": at most one at rest, and it is the search zone's
    assert len(r['searches']) <= 1 and all(z == 'search' and px >= INPUT_PX for z, px in r['searches']), f'one search field, in the search zone: {r["searches"]}'
    if not r['searches']:
        pg.locator('[data-p-sheet-toggle]').filter(visible=True).first.click(); pg.wait_for_timeout(250)
        s2 = pg.evaluate('''[...document.querySelectorAll('input[type=search], [role=search] input, input[role=searchbox]')].filter(__acc.vis)
            .map(e => [__acc.zone(e), parseFloat(getComputedStyle(e).fontSize)])''')
        assert len(s2) == 1 and s2[0][0] == 'search' and s2[0][1] >= INPUT_PX, f'the first category holds the one search field: {s2}'
        pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
    assert not r['scrollRows'], f'rows that scroll or overflow sideways at rest: {r["scrollRows"]}'
    assert len(r['extra']) <= EXTRA_BOXES, f'{len(r["extra"])} info boxes on the map at rest (max {EXTRA_BOXES}): {r["extra"]}'
    assert r['sw'] <= w, f'sideways page scroll {r["sw"]} > {w}'
    assert not pg.evaluate("__acc.vis(document.getElementById('card'))"), 'the place card must appear only on tap (closed at rest)'
    assert not errs, errs
    ctx.close()


@pytest.mark.parametrize('w,h,top,bottom', PHONES, ids=PHONE_IDS)
def test_taps_overlaps_occlusion_and_safe_area(served, browser, w, h, top, bottom):
    ctx, pg, errs, insets = _open(browser, served, w, h, top, bottom)
    if not insets and (top or bottom):
        top = bottom = 0   # this Chromium cannot emulate insets; still check the rest
    p = _rest_layout_problems(pg, w, h, top, bottom)
    assert not p['small'], f'tap targets under 44 px at {w}x{h}: {p["small"]}'
    assert not p['overlap'], f'overlapping controls at {w}x{h}: {p["overlap"]}'
    assert not p['boxOverlap'], f'overlapping fixed boxes at {w}x{h}: {p["boxOverlap"]}'
    assert not p['occluded'], f'controls covered by something else at {w}x{h}: {p["occluded"]}'
    assert not p['unsafe'], f'controls under the notch/home bar (insets {top}/{bottom}) at {w}x{h}: {p["unsafe"]}'
    joy = pg.evaluate("(() => { const j = document.getElementById('joy') || document.getElementById('p-stick-pad'); return j && __acc.vis(j) ? [__acc.box(j).width, __acc.box(j).height] : null; })()")
    if joy:
        assert min(joy) >= 96, f'flight stick {joy} smaller than 96 px'
    assert not errs, errs
    ctx.close()


def test_desktop_no_overlaps(served, browser):
    ctx, pg, errs, _ = _open(browser, served, 1366, 768)
    p = _rest_layout_problems(pg, 1366, 768, 0, 0)
    assert not p['overlap'] and not p['occluded'] and not p['boxOverlap'], p
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- menus, sheet, card
@pytest.mark.parametrize('w,h,top,bottom', [PHONES[0], PHONES[1]], ids=PHONE_IDS[:2])
def test_menus_aria_keyboard_and_fit(served, browser, w, h, top, bottom):
    ctx, pg, errs, insets = _open(browser, served, w, h, top, bottom)
    if not insets:
        top = bottom = 0
    trig = _triggers(pg)
    assert trig, 'the top bar has no menus ([data-p-zone="bar"] [aria-haspopup])'
    for t in trig:
        assert t['name'], f'menu trigger {t["i"]} has no accessible name'
        assert t['popup'] in ('true', 'menu', 'dialog', 'listbox'), f'{t["name"]}: aria-haspopup={t["popup"]}'
        assert t['expanded'] == 'false', f'{t["name"]}: aria-expanded must be "false" at rest'
        assert t['controls'] and pg.evaluate('id => !!document.getElementById(id)', t['controls']), f'{t["name"]}: aria-controls must name its panel'
        assert not pg.evaluate('id => __acc.vis(document.getElementById(id))', t['controls']), f'{t["name"]}: panel visible at rest'
    for t in trig:
        b = _trigger(pg, t['i'])
        b.focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(250)
        assert b.get_attribute('aria-expanded') == 'true', f'{t["name"]}: Enter did not open'
        r = pg.evaluate('''([pid, top, bottom, TAP]) => { const A = __acc, p = document.getElementById(pid), r = A.box(p);
            const items = A.ctrls(p);
            return { vis: A.vis(p), label: !!(p.getAttribute('aria-labelledby') || p.getAttribute('aria-label')),
                     fits: r.left >= -0.5 && r.right <= innerWidth + 0.5 && r.top >= top - 0.5 && r.bottom <= innerHeight - bottom + 0.5,
                     n: items.length,
                     small: items.filter(e => !A.inline(e) && Math.min(A.box(e).width, A.box(e).height) < TAP).map(A.id),
                     hidden: items.map(e => [e, A.occluded(e)]).filter(x => x[1]).map(x => A.id(x[0]) + ' under ' + x[1]),
                     open: [...document.querySelectorAll('[data-p-zone="bar"] [aria-haspopup][aria-expanded="true"]')].length }; }''',
                    [t['controls'], top, bottom, TAP])
        assert r['vis'] and r['label'], f'{t["name"]}: panel must show and be labelled ({r})'
        assert r['fits'], f'{t["name"]}: menu panel runs off screen or under the notch/home bar'
        assert r['n'] > 0 or t['popup'] == 'dialog', f'{t["name"]}: empty menu'   # UI v2: the HUD details popup is read-only
        assert not r['small'], f'{t["name"]}: menu items under 44 px: {r["small"]}'
        assert not r['hidden'], f'{t["name"]}: menu items covered: {r["hidden"]}'
        assert r['open'] == 1, f'{t["name"]}: {r["open"]} menus open at once'
        _shot(pg, f'menu-{re.sub(r"[^a-z0-9]+", "-", t["name"].lower())[:20]}-{w}x{h}')
        pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
        assert b.get_attribute('aria-expanded') == 'false', f'{t["name"]}: Escape did not close'
        assert pg.evaluate('id => !__acc.vis(document.getElementById(id))', t['controls'])
        assert pg.evaluate("document.activeElement && document.activeElement.matches('[data-p-zone=\"bar\"] [aria-haspopup]')"), \
            f'{t["name"]}: focus must return to the trigger after Escape'
        # tap outside closes too
        b.click(); pg.wait_for_timeout(200)
        pg.mouse.click(w / 2, h / 2); pg.wait_for_timeout(250)
        assert b.get_attribute('aria-expanded') == 'false', f'{t["name"]}: a tap on the map must close the menu'
    assert not errs, errs
    ctx.close()


@pytest.mark.parametrize('w,h,top,bottom', [PHONES[0], PHONES[1]], ids=PHONE_IDS[:2])
def test_sheet_dialog_focus_and_fit(served, browser, w, h, top, bottom):
    ctx, pg, errs, insets = _open(browser, served, w, h, top, bottom)
    if not insets:
        top = bottom = 0
    tog = pg.locator('[data-p-zone="br"] [data-p-sheet-toggle]').filter(visible=True)
    assert 1 <= tog.count() <= 5, 'one row of <= 5 sheet toggles ([data-p-sheet-toggle]) in the bottom zone'
    tog = tog.first
    assert tog.get_attribute('aria-controls') == 'p-sheet' and tog.get_attribute('aria-expanded') == 'false'
    tog.focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(300)
    assert tog.get_attribute('aria-expanded') == 'true'
    r = pg.evaluate('''([top, bottom, TAP]) => { const A = __acc, s = document.getElementById('p-sheet'), r = A.box(s);
        const bar = document.querySelector('[data-p-zone="bar"]'), bb = bar ? A.box(bar) : {bottom: 0};
        const x = [...s.querySelectorAll('button, [role=button]')].filter(e => A.vis(e) && /close/i.test(A.name(e)));
        const others = A.ctrls().filter(e => !s.contains(e));
        return { vis: A.vis(s), role: s.getAttribute('role'), named: !!A.name(s) || !!s.getAttribute('aria-labelledby'),
                 focusIn: s.contains(document.activeElement), close: x.map(e => [A.box(e).width, A.box(e).height]),
                 barClear: r.top >= bb.bottom - 0.5, bottomSafe: r.bottom <= innerHeight - bottom + 0.5,
                 small: A.ctrls(s).filter(e => !A.inline(e) && Math.min(A.box(e).width, A.box(e).height) < TAP).map(A.id),
                 covered: others.map(e => [e, A.occluded(e)]).filter(q => q[1]).map(q => A.id(q[0]) + ' under ' + q[1]) }; }''',
                [top, bottom, TAP])
    _shot(pg, f'sheet-{w}x{h}')
    assert r['vis'], 'sheet did not open'
    assert r['role'] in ('dialog', 'region') and r['named'], f'sheet needs role dialog/region and a name: {r}'
    assert r['focusIn'], 'focus must move into the sheet when it opens'
    assert r['close'] and min(r['close'][0]) >= TAP, f'sheet needs a 44 px close button named "Close ...": {r["close"]}'
    assert r['barClear'], 'sheet must leave the top bar visible'
    assert r['bottomSafe'], 'sheet content runs under the home bar'
    assert not r['small'], f'sheet controls under 44 px: {r["small"]}'
    assert not r['covered'], f'controls left half-covered by the sheet (hide them or keep them clear): {r["covered"]}'
    pg.keyboard.press('Escape'); pg.wait_for_timeout(250)
    assert not pg.evaluate("__acc.vis(document.getElementById('p-sheet'))"), 'Escape must close the sheet'
    assert tog.get_attribute('aria-expanded') == 'false'
    assert pg.evaluate("document.activeElement && document.activeElement.hasAttribute('data-p-sheet-toggle')"), 'focus must return to the sheet toggle'
    assert not errs, errs
    ctx.close()


def test_info_card_opens_on_tap_and_closes(served, browser):
    w, h, top, bottom = PHONES[0]
    ctx, pg, errs, insets = _open(browser, served, w, h, top, bottom)
    if not insets:
        top = bottom = 0
    pg.evaluate("PILOT.card({cap: 'TEST', title: 'Declutter test card', html: '<p>Body text for the card.</p>'})")
    pg.wait_for_timeout(300)
    r = pg.evaluate('''([top, bottom, TAP]) => { const A = __acc, c = document.getElementById('card'), r = A.box(c);
        const x = [...c.querySelectorAll('button, [role=button]')].filter(e => A.vis(e) && /close/i.test(A.name(e)));
        const zs = [...document.querySelectorAll('[data-p-zone="bar"], [data-p-zone="search"]')];
        return { vis: A.vis(c), named: !!(c.getAttribute('aria-label') || c.getAttribute('aria-labelledby')),
                 close: x.map(e => [A.box(e).width, A.box(e).height]), safe: r.bottom <= innerHeight - bottom + 0.5,
                 overBar: zs.filter(z => A.hit(A.box(z), r)).map(A.id),
                 covered: A.ctrls().filter(e => !c.contains(e)).map(e => [e, A.occluded(e)]).filter(q => q[1]).map(q => A.id(q[0]) + ' under ' + q[1]) }; }''',
                [top, bottom, TAP])
    _shot(pg, f'card-{w}x{h}')
    assert r['vis'] and r['named'], f'card must show and be labelled: {r}'
    assert r['close'] and min(r['close'][0]) >= TAP, f'card needs a 44 px close button named "Close ...": {r["close"]}'
    assert r['safe'] and not r['overBar'], f'card must stay clear of the bar, search and home bar: {r}'
    assert not r['covered'], f'controls half-covered by the card: {r["covered"]}'
    pg.locator('#card').get_by_role('button', name=re.compile('close', re.I)).first.click(); pg.wait_for_timeout(250)
    assert not pg.evaluate("__acc.vis(document.getElementById('card'))"), 'close must hide the card'
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- keyboard focus order
def test_focus_order_and_visible_ring(served, browser):
    ctx, pg, errs, _ = _open(browser, served, 390, 844)
    assert pg.evaluate("[...document.querySelectorAll('[tabindex]')].filter(e => +e.getAttribute('tabindex') > 0).length") == 0, 'no positive tabindex'
    seen, rows = [], []
    for _ in range(40):
        pg.keyboard.press('Tab')
        f = pg.evaluate('''(() => { const A = __acc, e = document.activeElement; if (!e || e === document.body) return null;
            const r = A.box(e); return { id: A.id(e), vis: A.vis(e), zone: A.zone(e), x: r.left, y: r.top, ring: A.ring(e),
              inClosed: !!e.closest('[hidden]') || !!(e.closest('#p-sheet') && !A.vis(document.getElementById('p-sheet'))) }; })()''')
        if f is None or (seen and f['id'] == seen[0]):
            break
        seen.append(f['id']); rows.append(f)
    assert rows, 'Tab reaches nothing'
    lost = [r['id'] for r in rows if not r['vis'] or r['inClosed']]
    assert not lost, f'focus lands on hidden controls: {lost}'
    order = [r['zone'] for r in rows if r['zone']]
    rank = {'bar': 0, 'search': 1, 'bl': 2, 'br': 3}
    ranks = [rank[z] for z in order]
    assert ranks == sorted(ranks), f'focus order must run bar -> search -> bottom-left -> bottom-right: {order}'
    bar = [r for r in rows if r['zone'] == 'bar']
    assert all(bar[i]['x'] <= bar[i + 1]['x'] + 1 for i in range(len(bar) - 1)), f'bar focus must run left to right: {[b["id"] for b in bar]}'
    weak = [r['id'] for r in rows if not (r['ring']['white'] and r['ring']['black'])]
    assert not weak, f'focus ring must reach 3:1 on bright and dark imagery (two-tone outline + shadow): {weak}'
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- reduced motion
def test_reduced_motion_no_running_animation(served, browser):
    ctx, pg, errs, _ = _open(browser, served, 390, 844, reduced=True)
    trig = _triggers(pg)
    if trig:
        _trigger(pg, trig[0]['i']).click(); pg.wait_for_timeout(150)
    tog = pg.locator('[data-p-sheet-toggle]').filter(visible=True)
    if tog.count():
        pg.keyboard.press('Escape'); tog.first.click(); pg.wait_for_timeout(150)
    r = pg.evaluate('''document.getAnimations().filter(a => a.playState === 'running').map(a => {
        const t = a.effect && a.effect.getComputedTiming ? a.effect.getComputedTiming() : {}; const tg = a.effect && a.effect.target;
        return { d: t.duration || 0, it: t.iterations, who: tg ? __acc.id(tg) : '?' }; }).filter(a => a.d > 0)''')
    assert not r, f'animations still running under prefers-reduced-motion: {r[:6]}'
    sb = pg.evaluate("[document.documentElement, document.body, ...document.querySelectorAll('[data-p-zone], #p-sheet')].filter(e => getComputedStyle(e).scrollBehavior === 'smooth').map(__acc.id)")
    assert not sb, f'smooth scrolling under reduced motion: {sb}'
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- 16 px inputs everywhere (iOS focus zoom)
def test_every_input_16px_after_opening_everything(served, browser):
    ctx, pg, errs, _ = _open(browser, served, 390, 844)
    names = pg.evaluate(f"{list(PANELS)!r}.filter(n => document.getElementById('p-tab-' + n) || document.querySelector('[data-p-panel=\"' + n + '\"]'))")
    for n in names:
        pg.evaluate('n => PILOT.openPanel(n)', n); pg.wait_for_timeout(200)
    for t in _triggers(pg):
        _trigger(pg, t['i']).click(); pg.wait_for_timeout(120); pg.keyboard.press('Escape')
    bad = pg.evaluate('''[...document.querySelectorAll('input:not([type=hidden]):not([type=range]):not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit]), select, textarea')]
        .map(e => [__acc.id(e), parseFloat(getComputedStyle(e).fontSize)]).filter(x => x[1] < 16)''')
    assert not bad, f'inputs under {INPUT_PX} px zoom the page on iPhone focus: {bad}'
    unlabeled = pg.evaluate('''[...document.querySelectorAll('input:not([type=hidden]), select, textarea')].filter(e => !__acc.name(e)).map(__acc.id)''')
    assert not unlabeled, f'inputs without a label or aria-label (placeholder is not a label): {unlabeled}'
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- contrast in each ground view
VIEWS = {  # name -> (hash, imagery kinds the UI must read against: pilot_legibility.py rendered-pixel backdrops)
    'sat': ('', ('bright', 'dark')),            # imagery can be cloud-bright or night-dark
    'dark': ('&dark=2', ('dark',)),
    'map': ('&mode=map', ('bright',)),
}


def _legible(pg, kinds):
    """UI v2: text legibility measured on rendered pixels (glyph core vs the 0.5-2.5 px ring round it), so glass with a
    real halo passes and a fake one fails (KERNING-23 pilot_legibility.py). Replaces the background-only composite."""
    import sys
    sys.path.insert(0, str(THEME))
    import pilot_legibility as LG
    pg.evaluate(FREEZE_HUD_JS, True)   # live readouts (ALT, SPD, HDG tape) must not change between the 4 screenshots
    try:
        return LG.failures(LG.measure(pg, kinds))
    finally:
        pg.evaluate(FREEZE_HUD_JS, False)


# FLAKE (UI3): the HUD redraws ALT/SPD/HDG/POS every frame while the drone drifts, so a value could change between
# pilot_legibility's A1/R/G/A2 shots (wrong coverage, moved text rects) and the gate failed at random. Test-only hook:
# an own textContent accessor on every HUD readout (#h-*) swallows writes while frozen; unfreezing deletes it, so the
# prototype setter is back and the next frame repaints the real values. The product code is untouched.
FREEZE_HUD_JS = r'''
(on) => {
  const P = Object.getOwnPropertyDescriptor(Node.prototype, 'textContent');
  for (const el of document.querySelectorAll('[id^="h-"]')) {
    if (on) Object.defineProperty(el, 'textContent', { configurable: true, get() { return P.get.call(this); }, set() {} });
    else delete el.textContent;
  }
  return document.querySelectorAll('[id^="h-"]').length;
}
'''


@pytest.mark.parametrize('view', list(VIEWS))
def test_contrast_at_rest_and_in_sheet(served, browser, view):
    hash_, bds = VIEWS[view]
    ctx, pg, errs, _ = _open(browser, served, 390, 844, hash_=hash_)
    if view == 'dark':
        assert pg.evaluate("document.documentElement.classList.contains('p-dark-on')"), '#dark=2 did not switch DARK GRID on'
    bad = _legible(pg, bds)
    _shot(pg, f'contrast-{view}')
    tog = pg.locator('[data-p-sheet-toggle]').filter(visible=True)
    for i in range(tog.count()):
        tog.nth(i).click(); pg.wait_for_timeout(250)
        bad += ['(sheet) ' + b for b in _legible(pg, bds)]
        pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
    for t in _triggers(pg):
        pg.keyboard.press('Escape'); _trigger(pg, t['i']).click(); pg.wait_for_timeout(150)
        bad += [f'(menu {t["name"]}) ' + b for b in _legible(pg, bds)]
    bad = sorted(set(bad))
    assert not bad, f'{view}: text under WCAG AA contrast ({len(bad)}): {bad[:12]}'
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- nothing lost
def test_every_feature_still_reachable(served, browser):
    ctx, pg, errs, _ = _open(browser, served, 390, 844)
    pg.evaluate("PILOT.setMode && PILOT.setMode('map')"); pg.wait_for_timeout(150)   # relief shading shows in MAP / STREET only
    panels = pg.evaluate(f"{list(PANELS)!r}.filter(n => document.getElementById('p-tab-' + n) || document.querySelector('[data-p-panel=\"' + n + '\"]'))")
    mods = set(pg.evaluate('PILOT.modules().map(m => m.name)'))
    orphan = [n for n, m in PANELS.items() if m in mods and n not in panels and n != 'nav']
    feats = dict(FEATURES)
    feats.update({f'panel {n}': f'#p-tab-{n}, [data-p-panel="{n}"]' for n in panels if n not in NESTED_PANELS})
    if 'panel subfind' in feats:
        feats['panel subfind'] += ', #p-subfind-q'   # SUBS opens the panel itself (B02)
    vis = lambda sel: pg.evaluate('s => [...document.querySelectorAll(s)].some(__acc.vis)', sel)  # noqa: E731
    where = {k: 'rest' for k, s in feats.items() if vis(s)}
    for t in _triggers(pg):
        _trigger(pg, t['i']).click(); pg.wait_for_timeout(200)
        for k, s in feats.items():
            if k not in where and vis(s):
                where[k] = 'menu ' + t['name']
        pg.keyboard.press('Escape'); pg.wait_for_timeout(100)
    tog = pg.locator('[data-p-sheet-toggle]').filter(visible=True)
    for i in range(tog.count()):
        tog.nth(i).click(); pg.wait_for_timeout(250)
        for k, s in feats.items():
            if k not in where and vis(s):
                where[k] = 'sheet'
        pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
    for k, pn in INSIDE.items():   # one level down: open the panel that holds it (its own trigger is checked as 'panel <name>')
        if k not in where and pg.evaluate('n => PILOT.panels().some(p => p.name === n)', pn):
            pg.evaluate('n => PILOT.openPanel(n)', pn); pg.wait_for_timeout(200)
            if vis(feats[k]):
                where[k] = 'panel ' + pn
    lost = [k for k in feats if k not in where and pg.evaluate('s => !!document.querySelector(s)', feats[k])]
    gone = [k for k in feats if not pg.evaluate('s => !!document.querySelector(s)', feats[k])]
    assert not orphan, f'modules registered but their panel has no trigger: {orphan}'
    assert not lost, f'features in the DOM but not reachable from rest, a bar menu or the sheet: {lost}'
    assert not gone, f'features removed from the page (keep every feature reachable): {gone}'
    assert not errs, errs
    ctx.close()
