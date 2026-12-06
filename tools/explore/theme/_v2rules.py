"""Helper module for test_highway_rules.py (WP10, QA-1): a frozen copy of the Drone View UI v2 owner-rule test.

test_highway_rules.py imports CENSUS, View, bottom_row, label, is_flight, is_buttonlike, is_close and norm from here.
The name starts with an underscore so pytest does not collect it; its own test_v* functions only run when this file
is run directly by name. Owner addenda 2 to 4 (Grid Highway) do not change the v2 layout rules: the see-through HUD
and stick and the bottom row GO | VIEW | SUBS | GRID | MORE stay. In the theme, THEME defaults to this file's own
folder; COSMIC=<tree> still points it at another checkout.

Original header follows.

Drone View UI v2: the owner's binding rules as Playwright checks (WITNESS-71, UI2 QA lane).

Source: /tmp/vk/ui2/BRIEF.md (owner request 2026-12-06 11:07, binding, supersedes conflicting parts of
/tmp/vk/declutter/SPEC.md) plus the earlier binding addenda in /tmp/vk/declutter/BRIEF.md.
Adapted from /tmp/vk/declutter/qa/test_owner_rules.py (TELLTALE-19) and /tmp/vk/declutter/test_pilot_declutter.py.

Rules checked at 375x667, 390x844, 430x932 (touch, mobile) and 1366x768 (desktop):
  V1  at rest ONLY: the HUD strip at the top, the see-through stick (+ optional forward/back, FAST toggle),
      the bottom category row, the edge ticker and the attribution. Nothing else (no place card, no legend,
      no button rows, no floating chips) and nothing in the middle of the view.
  V2  HUD near-transparent: every HUD surface (the strip and any plate inside it >= 1500 px2) has an effective
      background alpha <= 0.25 (backgrounds, gradients, opacity all counted).
  V3  stick see-through: stick base fill alpha <= 0.15, knob <= 0.35, ring border <= 2 px; forward/back/FAST
      fills <= 0.25. Nothing opaque in the flight controls. (Phones; desktop flies by keys if no stick shown.)
  V4  no floating "Find substations" button at rest (allowed only as a bottom-row category).
  V5  edge ticker: one thin (<= 32 px) full-width strip at the bottom edge; no pause/close buttons, no label chips,
      no "PARTIAL 12h" / "14 h ago" / "LIVE" / "OFFLINE" label words; no pause control anywhere at rest.
  V6  full screen: viewport-fit=cover + standalone meta, the canvas fills the viewport, no page scroll.
  V7  bottom category row: one row, <= 5 buttons, each >= 44x44 px, at the bottom (desktop: bottom row or
      top bar), each opens a sheet.
  V8  one sheet at a time: opening category B after A leaves exactly one sheet open; each sheet closes
      (close control, same category again, or Escape) back to the rest state.
  V9  no duplicate control names: no two visible controls with the same accessible name in any one state
      (rest, each sheet open), and no command listed under two categories (two "Go to", MAP vs Map, ...).
  V10 every feature reachable within 2 taps (category -> item), Find substations holds a search and the UKPN
      secondaries switch.
  V11 movement covered: the stick (+ forward/back if present) changes speed, heading and altitude; desktop keys
      W/S, A/D, E/Q still fly; M cycles MAP/SAT/STREET and does not open the overview (M key bug).
  V12 hygiene (supporting, not an owner rule): no overlapping, covered or clipped controls at rest.

The page is built read-only from a cosmic checkout (COSMIC env, default /home/claude/cosmic) with the same
inject.copy_assets/sync_pilot path as test_pilot_browser.py, served from a temp dir with ?offline=1.
PILOT_URL tests a deployed page instead. Results JSON -> $QA_OUT (default ./owner_rules_v2_results.json),
screenshots of rest and each open sheet -> $QA_SHOTS (default ./shots_v2).

Run:  COSMIC=/path/to/cosmic python3 -m pytest -q test_owner_rules_v2.py
"""
import functools, http.server, importlib.util, json, os, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

try:
    from playwright.sync_api import sync_playwright
except Exception:   # pragma: no cover
    sync_playwright = None

pytestmark = pytest.mark.skipif(sync_playwright is None, reason='Playwright unavailable')

_HERE = Path(__file__).resolve().parent
COSMIC = Path(os.environ.get('COSMIC', '/home/claude/cosmic'))
THEME = COSMIC / 'tools/explore/theme' if (os.environ.get('COSMIC') or not (_HERE / 'inject.py').exists()) else _HERE
LIVE = os.environ.get('PILOT_URL')
SIZES = [(375, 667), (390, 844), (430, 932), (1366, 768)]
IDS = [f'{w}x{h}' for w, h in SIZES]
SETTLE = 6000 if LIVE else 2500
SHOTS = Path(os.environ.get('QA_SHOTS', 'shots_v2'))
RESULTS = {}

HUD_ALPHA_MAX = 0.25
STICK_FILL_MAX, KNOB_FILL_MAX, FLIGHT_BTN_MAX, RING_MAX_PX = 0.15, 0.35, 0.25, 2.0
CAT_MAX, TAP = 5, 43.5
TICKER_MAX_H = 32

# ---- feature vocabulary (matched against "visible text | aria-label | title | placeholder", case-insensitive) ----
FEATURES = {
    'Grid':              r'^grid\b|\bgrid lines\b|\bgrid layer\b|^grid$',
    'Vicinity':          r'vicinity|nearby|what.?s near',
    'Go to / search':    r'\bgo ?to\b|fly to|search|postcode',
    'Find substations':  r'find substations?',
    'UKPN secondaries':  r'ukpn|secondar',
    'REPD sites':        r'\brepd\b|renewable',
    'Lightning':         r'lightning',
    'SatNav':            r'sat ?nav|navigat|\broute\b',
    'Pipeline News':     r'pipeline news|\bnews\b|ticker|headlines',
    'Map view':          r'^map$|map mode|map view|\bmap\b(?! pill)',
    'Satellite view':    r'^sat$|satellite',
    'Street view':       r'street',
    'Credits':           r'©|credit|attribution|licen[cs]e',
    'Dark grid':         r'\bdark\b',
    'Previous place':    r'previous place|prev(ious)?\b|‹ ?place',
    'Next place':        r'next place|place ?›',
    'Places in the code': r'places? (named )?in the code|place card|place details|\bplaces\b',
    'FAST':              r'\bfast\b',
    'Back to Code':      r'back to explore code|‹ ?code|^code$|explore code',
}
FWD_BACK = re.compile(r'^(forward|back(ward)?)\b(?! to)|stick-(fwd|back)|^(forward|fwd|ahead|back(ward)?s?|reverse|rev|thrust|go|stop|brake|▲|▼|△|▽|↑|↓|⇧|⇩|\+|−|-)$'
                      r'|move (forward|back)|fly (forward|back)|(speed|throttle) (up|down)|^thr\s*[+−\-]$', re.I)
MOVE_EXTRA = re.compile(r'^(climb|descend|ascend|up|down|lift|sink|rise|lower|alt(itude)?\s*[+−\-]|turn (left|right)|left|right|◀|▶|←|→)$', re.I)
GENERIC = {'', 'x', '×', 'close', 'ok', 'done', 'back', 'on', 'off', 'clear', 'go', 'all', 'none', 'more', 'less',
           'cancel', 'search', 'show', 'hide', 'open'}
SHEET_SEL = ('[role=dialog], [aria-modal=true], #p-sheet, .p-sheet, [data-p-sheet], [data-sheet], .sheet, '
             '.p-panel, .p-tab-panel, [role=tabpanel], [role=menu]')

CENSUS = r"""
() => {
  const vw = innerWidth, vh = innerHeight;
  const Q = 'button,a[href],input:not([type=hidden]),select,textarea,summary,[role=button],[role=switch],[role=tab],[role=menuitem],' +
            '[role=menuitemcheckbox],[role=menuitemradio],[role=slider],[role=application],[role=checkbox],[role=radio],[role=searchbox]';
  const sel = e => e.id ? '#' + e.id : e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).slice(0,2).join('.') : '');
  const shown = el => { const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e);
      if (c.display === 'none' || c.visibility === 'hidden' || +c.opacity < 0.05 || e.hidden) return false; }
    return r.right > 0 && r.bottom > 0 && r.left < vw && r.top < vh; };
  const R = e => { const r = e.getBoundingClientRect(); return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) }; };
  const txt = e => (e.innerText || e.value || '').replace(/\s+/g, ' ').trim();
  const name = e => {
    const by = e.getAttribute('aria-labelledby');
    if (by) return by.split(/\s+/).map(i => (document.getElementById(i) || {}).textContent || '').join(' ').replace(/\s+/g, ' ').trim();
    if (e.getAttribute('aria-label')) return e.getAttribute('aria-label').trim();
    if (e.labels && e.labels.length) return [...e.labels].map(l => l.textContent).join(' ').replace(/\s+/g, ' ').trim();
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName)) return (e.getAttribute('title') || e.placeholder || '').trim();
    return txt(e) || (e.getAttribute('title') || '').trim(); };
  // colour alpha of a CSS colour or the max alpha of any colour inside a gradient
  const alphaOf = s => { if (!s || s === 'none' || s === 'transparent') return 0; let m = 0, any = false;
    for (const c of s.matchAll(/rgba?\(([^)]+)\)/g)) { any = true; const p = c[1].split(/[ ,\/]+/).filter(Boolean);
      let a = p.length >= 4 ? p[3] : '1'; a = a.endsWith('%') ? parseFloat(a) / 100 : parseFloat(a); m = Math.max(m, isNaN(a) ? 1 : a); }
    if (/url\(/.test(s)) { any = true; m = Math.max(m, 1); }
    return any ? m : 0; };
  const opac = e => { let o = 1; for (let n = e; n && n.nodeType === 1; n = n.parentElement) o *= +getComputedStyle(n).opacity; return o; };
  const fill = e => { const c = getComputedStyle(e); return +(Math.max(alphaOf(c.backgroundColor), alphaOf(c.backgroundImage)) * opac(e)).toFixed(3); };
  const ring = e => { const c = getComputedStyle(e); return Math.max(parseFloat(c.borderTopWidth) || 0, parseFloat(c.borderLeftWidth) || 0, parseFloat(c.outlineWidth) * (c.outlineStyle !== 'none') || 0); };

  const ctl = [...document.querySelectorAll(Q)].filter(shown).filter(e => !e.closest('[inert],[aria-hidden=true]'))
     .filter(e => !e.parentElement.closest(Q.replace(/,?input[^,]*|,?select|,?textarea|,?\[role=searchbox\]/g, '')) || e.matches('input,select,textarea'));
  const cssPath = el => { const a = []; for (let x = el; x && x !== document.body; x = x.parentElement) {
      if (x.id) { a.unshift('#' + CSS.escape(x.id)); break; }
      let i = 1; for (let s = x.previousElementSibling; s; s = s.previousElementSibling) if (s.tagName === x.tagName) i++;
      a.unshift(x.tagName.toLowerCase() + ':nth-of-type(' + i + ')'); }
    return (a[0] && a[0][0] === '#' ? '' : 'body > ') + a.join(' > '); };

  // ---- landmarks
  const pick = (sels) => { for (const s of sels) { const e = [...document.querySelectorAll(s)].find(shown); if (e) return e; } return null; };
  let hud = pick(['[data-p-zone="hud"]', '#hud', '#hud-main', '.p-hud-strip', '[aria-label*="HUD" i]']);
  if (hud) for (let p = hud.parentElement; p && p !== document.body; p = p.parentElement) if (getComputedStyle(p).position === 'fixed') hud = p;   // the whole fixed strip
  if (!hud) { const t = [...document.querySelectorAll('body *')].find(e => shown(e) && !e.children.length && /\bHDG\b/.test(e.textContent));
    if (t) { hud = t; for (let p = t; p && p !== document.body; p = p.parentElement) if (getComputedStyle(p).position === 'fixed') hud = p; } }
  const stick = pick(['#joy', '[data-p-stick]', '[role=application][aria-label*="stick" i]', '[aria-label*="joystick" i]', '[role=slider][aria-label*="stick" i]']);
  const knob = stick && (stick.querySelector('#knob, .knob, [data-knob], [class*=knob]'));
  const tk = [...document.querySelectorAll('.p-ticker-host, .p-ticker, [class*=ticker], [role=marquee], [data-ticker]')]
     .filter(e => e !== document.body && e !== document.documentElement && e.tagName !== 'CANVAS').filter(shown)
     .filter(e => { const r = e.getBoundingClientRect(); return r.height < vh * 0.3; });   // the strip itself, not body.p-ticker-on
  const ticker = tk.find(e => !tk.some(o => o !== e && o.contains(e))) || null;
  const credit = pick(['#credit', '[data-p-zone="credit"]', '.p-credit', '.p-attrib', '[class*=attrib]']);
  const hb = hud ? hud.getBoundingClientRect() : null;
  const sb = stick ? stick.getBoundingClientRect() : null;

  const controls = ctl.map(e => { const r = e.getBoundingClientRect();
    e.dataset.qa = cssPath(e);
    const t = document.elementFromPoint(Math.min(vw-1, Math.max(0, r.left + r.width/2)), Math.min(vh-1, Math.max(0, r.top + r.height/2)));
    const nearStick = sb && r.left < sb.right + 120 && r.right > sb.left - 120 && r.top < sb.bottom + 120 && r.bottom > sb.top - 140;
    return { qa: e.dataset.qa, sel: sel(e), tag: e.tagName.toLowerCase(), type: e.type || '', role: e.getAttribute('role') || '',
      name: name(e), text: txt(e).slice(0, 60), aria: e.getAttribute('aria-label') || '', title: e.title || '', placeholder: e.placeholder || '',
      expanded: e.getAttribute('aria-expanded'), controls: e.getAttribute('aria-controls'), href: e.getAttribute('href'),
      x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height), fill: fill(e),
      inHud: !!(hud && (hud.contains(e))), inStick: !!(stick && (stick === e || stick.contains(e))), nearStick: !!nearStick,
      inTicker: !!(ticker && ticker.contains(e)), inCredit: !!(credit && credit.contains(e)),
      inSheet: !!e.closest(""" + json.dumps(SHEET_SEL) + r"""),
      covered: t && !(t === e || e.contains(t) || t.contains(e)) ? sel(t) : null }; });
  const overlaps = [];
  for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) {
    const a = ctl[i], b = ctl[j]; if (a.contains(b) || b.contains(a)) continue;
    const A = a.getBoundingClientRect(), B = b.getBoundingClientRect();
    const ox = Math.min(A.right, B.right) - Math.max(A.left, B.left), oy = Math.min(A.bottom, B.bottom) - Math.max(A.top, B.top);
    if (ox >= 4 && oy >= 4) overlaps.push(sel(a) + ' x ' + sel(b));
  }
  const clipped = controls.filter(c => c.x < -1 || c.y < -1 || c.x + c.w > vw + 1 || c.y + c.h > vh + 1).map(c => c.sel + ' "' + c.name + '"');
  // outermost fixed/absolute non-canvas boxes with paint or text (what the eye sees floating over the map)
  const chrome = [...document.querySelectorAll('body *')].filter(e => { const c = getComputedStyle(e);
      if (!(c.position === 'fixed' || c.position === 'absolute' || c.position === 'sticky') || e.tagName === 'CANVAS' || !shown(e) || e.closest('[aria-hidden=true]')) return false;
      const r = e.getBoundingClientRect(); if (r.width * r.height < 300) return false;
      if (!txt(e) && fill(e) < 0.02 && ring(e) === 0 && !e.querySelector('svg,img,canvas,button')) return false;
      for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) { const q = getComputedStyle(p).position; if (q === 'fixed' || q === 'absolute' || q === 'sticky') return false; }
      return true; })
    .map(e => ({ ...R(e), sel: sel(e), cls: String(e.className || ''), text: txt(e).slice(0, 60), role: e.getAttribute('role') || '',
      live: !!(e.getAttribute('aria-live') || /^(status|alert|log)$/.test(e.getAttribute('role') || '')),
      isHud: !!(hud && (hud === e || hud.contains(e) || e.contains(hud))), isStick: !!(stick && (stick === e || e.contains(stick) || stick.contains(e))),
      isTicker: !!(ticker && (ticker === e || ticker.contains(e) || e.contains(ticker))), isCredit: !!(credit && (credit === e || credit.contains(e) || e.contains(credit))),
      isSheet: e.matches(""" + json.dumps(SHEET_SEL) + r""") || !!e.querySelector(""" + json.dumps(SHEET_SEL) + r""") }));
  // HUD surfaces: the strip and every plate inside it
  const hudPlates = hud ? [hud, ...hud.querySelectorAll('*')].filter(e => shown(e)).filter(e => { const r = e.getBoundingClientRect(); return e === hud || r.width * r.height >= 1500; })
      .map(e => ({ sel: sel(e), fill: fill(e), ...R(e) })) : [];
  const sheets = [...document.querySelectorAll(""" + json.dumps(SHEET_SEL) + r""")].filter(shown)
      .filter(e => { const r = e.getBoundingClientRect(); return r.width * r.height >= 6000; })
      .filter((e, i, a) => !a.some(o => o !== e && o.contains(e)))
      .map(e => ({ sel: sel(e), ...R(e), label: (e.getAttribute('aria-label') || (e.querySelector('h1,h2,h3,[class*=title]') || {}).textContent || '').trim().slice(0, 40) }));
  const tkInfo = ticker ? (() => { const r = ticker.getBoundingClientRect(); const inner = [...ticker.querySelectorAll('*')].filter(shown);
      return { sel: sel(ticker), ...R(ticker), fill: fill(ticker), text: txt(ticker).slice(0, 160),
        buttons: inner.filter(e => e.matches(Q) && !(e.tagName === 'A' && e.getAttribute('href'))).map(e => sel(e) + ' "' + name(e) + '"'),   // headline links are content, not controls
        labels: inner.filter(e => /chip|label|badge|status|age|stamp|pause|btn|close/i.test(String(e.className || '')) && !e.matches(Q))
                     .map(e => sel(e) + ' "' + txt(e).slice(0, 30) + '"') }; })() : null;
  const cv = document.querySelector('canvas#pv') || document.querySelector('canvas'); const cr = cv ? cv.getBoundingClientRect() : null;
  const meta = n => { const m = document.querySelector('meta[name="' + n + '"]'); return m ? m.content : null; };
  const man = document.querySelector('link[rel=manifest]');
  return { vw, vh, controls, overlaps, clipped, chrome, sheets, ticker: tkInfo,
    hud: hud && { sel: sel(hud), ...R(hud), fill: fill(hud), plates: hudPlates },
    stick: stick && { sel: sel(stick), ...R(stick), fill: fill(stick), ring: ring(stick), knob: knob && { sel: sel(knob), fill: fill(knob), ...R(knob) } },
    credit: credit && { sel: sel(credit), ...R(credit), text: txt(credit).slice(0, 80) },
    canvas: cr && { x: Math.round(cr.left), y: Math.round(cr.top), w: Math.round(cr.width), h: Math.round(cr.height) },
    meta: { viewport: meta('viewport'), apple: meta('apple-mobile-web-app-capable'), mobile: meta('mobile-web-app-capable'), manifest: man ? man.href : null },
    mode: window.PILOT && PILOT.mode ? PILOT.mode() : null,
    scrollW: document.documentElement.scrollWidth, scrollH: document.documentElement.scrollHeight };
}
"""


def label(c):
    return ' | '.join(x for x in dict.fromkeys((c['name'], c['text'], c['aria'], c['title'], c['placeholder'])) if x)


def features_of(c):
    s = label(c)
    return [f for f, rx in FEATURES.items() if re.search(rx, s, re.I)]


def is_buttonlike(c):
    return c['tag'] in ('button', 'a', 'summary') or c['role'] in ('button', 'switch', 'tab', 'menuitem', 'menuitemcheckbox',
                                                                    'menuitemradio', 'checkbox', 'radio') \
        or c['type'] in ('checkbox', 'radio', 'button', 'submit')


def is_stick(c):
    return c['inStick'] or c['sel'] == '#joy' or (c['role'] in ('application', 'slider') and re.search(r'stick|joystick|flight', label(c), re.I))


def is_rail(c):
    if is_stick(c): return False
    return bool(re.search(r'stick-rail|height rail|altitude rail|climb.*descend', c['sel'] + ' ' + label(c), re.I))


def is_flight(c, vw):
    """forward/back, height rail or FAST beside the stick"""
    if is_stick(c) or is_rail(c): return True
    s = (c['name'] or c['text']).strip()
    if 'FAST' in features_of(c): return True
    if c['inHud'] or c['href']: return False
    if re.search(r'stick-(fwd|back)', c['sel']): return True
    return bool(FWD_BACK.search(s) or MOVE_EXTRA.match(s)) and (c['nearStick'] or (c['x'] < vw * 0.6 and c['inHud'] is False and c['y'] > 0))


def is_close(c):
    return bool(re.match(r'^(×|x|✕|close.*|done|hide.*)$', (c['name'] or c['text']).strip(), re.I))


def norm(s):
    s = s.lower().replace('satellite', 'sat').replace('&', 'and')
    s = re.sub(r'\(.*?\)|\[.*?\]', '', s)          # "(M)" key hints
    s = re.sub(r'\b[a-z]\b$', '', s.strip())        # trailing single key letter
    return re.sub(r'[^a-z0-9]+', '', s)


def bottom_row(controls, vw, vh, desktop):
    """the category row: the lowest horizontal run of >= 2 button-like controls in the bottom 30 % (desktop also the
    top bar), excluding stick, flight, ticker, attribution and HUD"""
    pool = [c for c in controls if is_buttonlike(c) and not is_flight(c, vw) and not c['inTicker'] and not c['inCredit']
            and not c['href'] and c['h'] <= 90 and not c['inSheet']]
    def runs(cs):
        out, cur = [], []
        for c in sorted(cs, key=lambda c: (c['y'], c['x'])):
            if cur and abs((c['y'] + c['h'] / 2) - (cur[0]['y'] + cur[0]['h'] / 2)) > 10:
                out.append(cur); cur = []
            cur.append(c)
        if cur: out.append(cur)
        return [r for r in out if len(r) >= 2]
    low = runs([c for c in pool if c['y'] > vh * 0.7 and not c['inHud']])
    if low: return sorted(low[-1], key=lambda c: c['x']), 'bottom'
    if desktop:
        top = runs([c for c in pool if c['y'] < vh * 0.15])
        if top: return sorted(max(top, key=len), key=lambda c: c['x']), 'top bar'
    return [], None


# ---------------------------------------------------------------- build + browser
@pytest.fixture(scope='session')
def base_url():
    if LIVE:
        yield LIVE; return
    spec = importlib.util.spec_from_file_location('inject', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='owner-rules-v2-'))
    vers = inj.copy_assets(tmp); inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')

    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(H, directory=str(tmp)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html?offline=1'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='session')
def browser():
    with sync_playwright() as p:
        ch = sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome'))
        kw = {'executable_path': str(ch[0])} if ch else {}
        if LIVE and os.environ.get('HTTPS_PROXY'):
            kw['proxy'] = {'server': os.environ['HTTPS_PROXY'], 'bypass': '127.0.0.1,localhost'}
        b = p.chromium.launch(**kw)
        yield b
        b.close()
    out = Path(os.environ.get('QA_OUT', 'owner_rules_v2_results.json'))
    out.write_text(json.dumps(RESULTS, indent=1))


class View:
    def __init__(self, browser, url, w, h):
        self.w, self.h, self.url = w, h, url
        mob = w < 900
        self.ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=mob, is_mobile=mob,
                                       device_scale_factor=2 if mob else 1, ignore_https_errors=True,
                                       reduced_motion='no-preference')
        self.pg = None

    def fresh(self):
        if self.pg: self.pg.close()
        self.pg = self.ctx.new_page()
        self.pg.goto(self.url, wait_until='load')
        try:
            self.pg.wait_for_function("window.PILOT && PILOT.modules && PILOT.modules().length >= 3", timeout=SETTLE * 3)
        except Exception:
            pass
        self.pg.wait_for_timeout(SETTLE // 3)
        return self.census()

    def census(self):
        return self.pg.evaluate(CENSUS)

    def click(self, qa, wait=600):
        loc = self.pg.locator(qa).first
        try:
            loc.click(timeout=2000)
        except Exception:
            try:
                loc.dispatch_event('click', timeout=1500)
            except Exception:
                pass
        self.pg.wait_for_timeout(wait)
        return self.census()

    def shot(self, name):
        try:
            SHOTS.mkdir(parents=True, exist_ok=True)
            self.pg.screenshot(path=str(SHOTS / f'{self.w}x{self.h}-{name}.png'))
        except Exception:
            pass


EXPLORED = {}


def explore(browser, url, w, h):
    """rest census (twice, 5 s apart, to drop transient toasts), each category's sheet, A->B sheet switching,
    close behaviour, and one level below each sheet for features not yet found (always for Find substations)."""
    key = (w, h)
    if key in EXPLORED: return EXPLORED[key]
    v = View(browser, url, w, h)
    rest0 = v.fresh(); v.pg.wait_for_timeout(5000); rest = v.census(); v.shot('rest')
    persistent = {c['sel'] for c in rest0['chrome']}      # by element, not text (HUD numbers change)
    rest['transient'] = [c for c in rest0['chrome'] if c['sel'] not in {d['sel'] for d in rest['chrome']}]
    rest['chrome'] = [c for c in rest['chrome'] if c['sel'] in persistent or not c['live']]
    vw, vh = rest['vw'], rest['vh']
    rest_q = {c['qa'] for c in rest['controls']}
    cats, where = bottom_row(rest['controls'], vw, vh, w >= 900)
    sheets = {}
    for i, c in enumerate(cats[:8]):
        v.fresh()
        after = v.click(c['qa'], 800)
        new = [x for x in after['controls'] if x['qa'] not in rest_q]
        v.shot(f'sheet-{i}-{norm(c["name"] or c["text"])[:12]}')
        # close: a close control in the new set, else the same category again, else Escape
        how, closed = None, None
        cl = next((x for x in new if is_close(x)), None)
        if cl:
            closed = v.click(cl['qa']); how = 'close control "' + (cl['name'] or cl['text']) + '"'
        if not closed or len(closed['sheets']) > len(rest['sheets']):
            closed = v.click(c['qa']); how = 'tap category again'
        if len(closed['sheets']) > len(rest['sheets']):
            v.pg.keyboard.press('Escape'); v.pg.wait_for_timeout(500); closed = v.census(); how = 'Escape'
        sheets[c['name'] or c['text']] = {'cat': c, 'census': after, 'new': new, 'close_how': how,
                                          'closed_sheets': closed['sheets'], 'closed_new': [x['name'] for x in closed['controls'] if x['qa'] not in rest_q][:10]}
    # one sheet at a time: open A then B (every adjacent pair, plus first->last)
    pairs = [(cats[i], cats[i + 1]) for i in range(len(cats) - 1)]
    if len(cats) > 2: pairs.append((cats[0], cats[-1]))
    switching = []
    for a, b in pairs[:6]:
        v.fresh(); v.click(a['qa'], 700); s = v.click(b['qa'], 800)
        switching.append({'a': a['name'] or a['text'], 'b': b['name'] or b['text'], 'sheets': s['sheets']})
    # depth 2
    found = {f for x in rest['controls'] for f in features_of(x)}
    for d in sheets.values():
        for x in d['new']: found |= set(features_of(x))
    depth2 = {}
    for cname, d in sheets.items():
        for item in d['new'][:30]:
            fs = features_of(item)
            if not is_buttonlike(item) or item['href'] or is_close(item): continue
            missing = set(FEATURES) - found
            if not (missing or 'Find substations' in fs): continue
            v.fresh(); v.click(d['cat']['qa'], 700)
            after = v.click(item['qa'], 800)
            known = rest_q | {y['qa'] for y in d['new']}
            new2 = [x for x in after['controls'] if x['qa'] not in known]
            depth2[f'{cname} > {label(item)[:30]}'] = {'feats': fs, 'new': new2}
            for x in new2: found |= set(features_of(x))
    v.ctx.close()
    EXPLORED[key] = dict(rest=rest, cats=cats, cats_where=where, sheets=sheets, switching=switching, depth2=depth2)
    return EXPLORED[key]


@pytest.fixture(params=SIZES, ids=IDS)
def ex(request, browser, base_url):
    w, h = request.param
    return explore(browser, base_url, w, h)


def record(rule, size, ok, detail):
    RESULTS.setdefault(rule, {})[size] = {'pass': bool(ok), 'detail': detail}
    assert ok, f'{rule} @ {size}: {json.dumps(detail)[:1500]}'


def sz(ex):
    return f"{ex['rest']['vw']}x{ex['rest']['vh']}"


def cat_ids(ex):
    return {c['qa'] for c in ex['cats']}


# ---------------------------------------------------------------- V1 only the allowed set at rest
def test_v1_only_allowed_at_rest(ex):
    r = ex['rest']; vw, vh = r['vw'], r['vh']; desk = vw >= 900
    hud_bottom = (r['hud']['y'] + r['hud']['h']) if r['hud'] else 0
    cats = cat_ids(ex)
    row_top = min([c['y'] for c in ex['cats']] or [vh])
    extra_ctl = []
    for c in r['controls']:
        if c['qa'] in cats or is_flight(c, vw) or c['inTicker'] or c['inCredit']: continue
        if c['inHud'] or (c['y'] + c['h'] <= hud_bottom + 4): continue      # HUD strip incl. its tap target / search / back
        if desk and c['y'] + c['h'] <= 72: continue                        # desktop GridAtlas-like top bar
        extra_ctl.append(f'{c["sel"]} "{label(c)[:40]}" at {c["x"]},{c["y"]}')
    extra_box = []
    for b in r['chrome']:
        if b['isHud'] or b['isStick'] or b['isTicker'] or b['isCredit']: continue
        if b['y'] + b['h'] <= hud_bottom + 4 or (desk and b['y'] + b['h'] <= 72): continue
        if ex['cats'] and b['y'] >= row_top - 12 and b['h'] <= vh * 0.2: continue      # category row container (bottom band)
        if any(x['qa'] in cats for x in r['controls'] if b['x'] <= x['x'] and x['x'] + x['w'] <= b['x'] + b['w'] + 1
               and b['y'] <= x['y'] and x['y'] + x['h'] <= b['y'] + b['h'] + 1) and b['h'] <= 120: continue   # row wrapper (top bar)
        sb = r['stick']
        if sb and b['x'] < sb['x'] + sb['w'] + 140 and b['y'] + b['h'] > sb['y'] - 140 and b['y'] < sb['y'] + sb['h'] + 140 \
                and all(is_flight(x, vw) for x in r['controls'] if b['x'] <= x['x'] < b['x'] + b['w'] and b['y'] <= x['y'] < b['y'] + b['h']) \
                and not b['text'].strip('▲▼FASTfast +−-↑↓'):
            continue                                                       # stick / forward-back group
        extra_box.append(f'{b["sel"]} "{b["text"][:40]}" {b["w"]}x{b["h"]} at {b["x"]},{b["y"]}')
    fl = [c for c in r['controls'] if is_flight(c, vw) and not is_stick(c) and not is_rail(c) and 'FAST' not in features_of(c)]
    extra_flight = [f'{c["sel"]} "{label(c)[:30]}"' for c in fl if not FWD_BACK.search(c['sel'] + ' ' + (c['name'] or c['text']).strip())]
    if len(fl) <= 2: extra_flight = []        # owner: 'maybe even a button to go forward and back' -> at most two
    ok = not extra_ctl and not extra_box and not extra_flight and r['hud'] is not None and bool(ex['cats'])
    record('V1 at rest only HUD + stick (+fwd/back) + category row + ticker + attribution', sz(ex), ok, {
        'hud': r['hud'] and f'{r["hud"]["sel"]} h{r["hud"]["h"]} ({round(100 * r["hud"]["h"] / vh)}% of height)',
        'category_row': [c['name'] or c['text'] for c in ex['cats']], 'row_at': ex['cats_where'],
        'extra_controls': extra_ctl, 'extra_boxes': extra_box, 'extra_flight_buttons_beyond_forward_back': extra_flight,
        'transient_toasts_ignored': [f'{c["sel"]} "{c["text"][:40]}"' for c in r.get('transient', [])],
        'controls_at_rest': len(r['controls'])})


# ---------------------------------------------------------------- V2 HUD near-transparent
def test_v2_hud_transparent(ex):
    r = ex['rest']; h = r['hud']
    if not h:
        record('V2 HUD background alpha <= 0.25', sz(ex), False, 'no HUD found (#hud / [data-p-zone=hud] / HDG text)'); return
    worst = sorted(h['plates'], key=lambda p: -p['fill'])[:6]
    mx = max([p['fill'] for p in h['plates']] or [h['fill']])
    record('V2 HUD background alpha <= 0.25', sz(ex), mx <= HUD_ALPHA_MAX + 1e-6, {
        'hud': h['sel'], 'hud_fill': h['fill'], 'max_plate_alpha': mx,
        'most_opaque_plates': [f'{p["sel"]} a={p["fill"]} {p["w"]}x{p["h"]}' for p in worst]})


# ---------------------------------------------------------------- V3 stick see-through
def test_v3_stick_see_through(ex):
    r = ex['rest']; vw = r['vw']; s = r['stick']
    flight = [c for c in r['controls'] if is_flight(c, vw) and not is_stick(c)]
    if not s:
        ok = vw >= 900 and all(c['fill'] <= FLIGHT_BTN_MAX for c in flight)
        record('V3 stick fill transparent, flight controls see-through', sz(ex), ok,
               {'stick': None, 'note': 'desktop flies by keys' if vw >= 900 else 'no stick on a touch phone',
                'flight_buttons': [f'{c["sel"]} "{c["name"]}" a={c["fill"]}' for c in flight]}); return
    knob = s['knob']
    bad_btn = [f'{c["sel"]} "{c["name"]}" a={c["fill"]}' for c in flight if c['fill'] > FLIGHT_BTN_MAX]
    ok = s['fill'] <= STICK_FILL_MAX and (not knob or knob['fill'] <= KNOB_FILL_MAX) and s['ring'] <= RING_MAX_PX and not bad_btn
    record('V3 stick fill transparent, flight controls see-through', sz(ex), ok, {
        'stick': f'{s["sel"]} {s["w"]}x{s["h"]} at {s["x"]},{s["y"]}', 'stick_fill_alpha': s['fill'], 'ring_px': s['ring'],
        'knob_fill_alpha': knob and knob['fill'], 'limits': [STICK_FILL_MAX, KNOB_FILL_MAX, RING_MAX_PX, FLIGHT_BTN_MAX],
        'flight_buttons': [f'{c["sel"]} "{c["name"]}" a={c["fill"]}' for c in flight], 'too_opaque': bad_btn})


# ---------------------------------------------------------------- V4 no floating Find button
def test_v4_no_floating_find(ex):
    cats = cat_ids(ex)
    fl = [c for c in ex['rest']['controls'] if 'Find substations' in features_of(c) and c['qa'] not in cats]
    record('V4 no floating Find substations button', sz(ex), not fl,
           {'find_buttons_at_rest': [f'{c["sel"]} "{c["name"]}" {c["w"]}x{c["h"]} at {c["x"]},{c["y"]}' for c in fl]})


# ---------------------------------------------------------------- V5 edge ticker, no pause
def test_v5_edge_ticker_no_pause(ex):
    r = ex['rest']; t = r['ticker']; vw, vh = r['vw'], r['vh']
    pause_any = [f'{c["sel"]} "{label(c)[:30]}"' for c in r['controls'] if re.search(r'pause|❚❚|⏸|▌▌|\|\|', label(c), re.I)]
    if not t:
        record('V5 edge ticker (thin, full width, bottom, no pause, no labels)', sz(ex), False,
               {'ticker': None, 'pause_controls': pause_any}); return
    full = t['x'] <= 1 and t['x'] + t['w'] >= vw - 1
    thin = t['h'] <= TICKER_MAX_H
    bottom = t['y'] + t['h'] >= vh * 0.85
    words = re.findall(r'\bPARTIAL\b|\b\d+\s*h\b|\bago\b|\bpaused?\b|^LIVE\b|^OFFLINE\b(?!:)', t['text'])   # status chips, not the offline sentence
    ok = full and thin and bottom and not t['buttons'] and not t['labels'] and not words and not pause_any
    record('V5 edge ticker (thin, full width, bottom, no pause, no labels)', sz(ex), ok, {
        'box': f'{t["x"]},{t["y"]} {t["w"]}x{t["h"]}', 'full_width': full, f'thin<={TICKER_MAX_H}px': thin, 'at_bottom_edge': bottom,
        'buttons_in_ticker': t['buttons'], 'label_chips': t['labels'], 'label_words': words, 'pause_controls': pause_any,
        'ticker_fill_alpha': t.get('fill'), 'text': t['text'][:100]})


# ---------------------------------------------------------------- V6 full screen
def test_v6_full_screen(ex):
    r = ex['rest']; vw, vh = r['vw'], r['vh']; m = r['meta']
    cover = bool(m['viewport']) and 'viewport-fit=cover' in m['viewport']
    standalone = (m['apple'] == 'yes') or (m['mobile'] == 'yes') or bool(m['manifest'])
    cv = r['canvas'] or {}
    fills = cv.get('x', 9) <= 0 and cv.get('y', 9) <= 0 and cv.get('w', 0) >= vw and cv.get('h', 0) >= vh
    noscroll = r['scrollW'] <= vw + 1 and r['scrollH'] <= vh + 1
    record('V6 full screen', sz(ex), cover and fills and noscroll, {   # standalone meta is reported, not required (brief: viewport-fit=cover + safe-area)
        'viewport': m['viewport'], 'viewport_fit_cover': cover, 'standalone_meta': standalone,
        'canvas': cv, 'canvas_fills_viewport': fills, 'no_page_scroll': noscroll})


# ---------------------------------------------------------------- V7 category row
def test_v7_category_row(ex):
    cats = ex['cats']; vw = ex['rest']['vw']
    small = [f'{c["name"] or c["text"]} {c["w"]}x{c["h"]}' for c in cats if c['w'] < TAP or c['h'] < TAP]
    no_sheet = [k for k, d in ex['sheets'].items() if not d['census']['sheets'] and len(d['new']) < 2]
    ok = 2 <= len(cats) <= CAT_MAX and not small and not no_sheet and (ex['cats_where'] == 'bottom' or vw >= 900)
    record('V7 one bottom category row (<=5, 44px, each opens a sheet)', sz(ex), ok, {
        'categories': [c['name'] or c['text'] for c in cats], 'where': ex['cats_where'], 'count': len(cats),
        'under_44px': small, 'opens_nothing': no_sheet,
        'sheet_per_category': {k: [s['sel'] + (' "' + s['label'] + '"' if s['label'] else '') for s in d['census']['sheets']] for k, d in ex['sheets'].items()}})


# ---------------------------------------------------------------- V8 one sheet at a time + closes
def test_v8_one_sheet_at_a_time(ex):
    base = len(ex['rest']['sheets'])
    multi = {f'{s["a"]} -> {s["b"]}': [x['sel'] for x in s['sheets']] for s in ex['switching'] if len(s['sheets']) > 1}
    each_multi = {k: [x['sel'] for x in d['census']['sheets']] for k, d in ex['sheets'].items() if len(d['census']['sheets']) > 1}
    not_closed = {k: {'tried': d['close_how'], 'still_open': [x['sel'] for x in d['closed_sheets']]}
                  for k, d in ex['sheets'].items() if len(d['closed_sheets']) > base}
    opened = [k for k, d in ex['sheets'].items() if d['census']['sheets']]
    ok = bool(opened) and not multi and not each_multi and not not_closed and base == 0
    record('V8 one sheet at a time, each closes', sz(ex), ok, {
        'sheets_open_at_rest': [x['sel'] for x in ex['rest']['sheets']], 'two_sheets_after_A_then_B': multi,
        'one_tap_opens_several': each_multi, 'does_not_close': not_closed,
        'categories_that_open_a_sheet': opened,
        'close_method': {k: d['close_how'] for k, d in ex['sheets'].items()}, 'pairs_tried': len(ex['switching'])})


# ---------------------------------------------------------------- V9 no duplicate control names
def test_v9_no_duplicate_names(ex):
    def dups(cs):
        seen = {}
        for c in cs:
            if is_stick(c): continue
            n = norm(c['name'] or c['text'])
            if n in GENERIC or len(n) < 2: continue
            seen.setdefault(n, []).append(c['sel'])
        return {k: v for k, v in seen.items() if len(v) > 1}
    per_state = {'rest': dups(ex['rest']['controls'])}
    for k, d in ex['sheets'].items():
        per_state[f'sheet {k}'] = dups(d['census']['controls'])
    per_state = {k: v for k, v in per_state.items() if v}
    # the same command under two categories (sheet-new controls only)
    where = {}
    for k, d in ex['sheets'].items():
        for c in d['new']:
            n = norm(c['name'] or c['text'])
            if n in GENERIC or len(n) < 3 or is_close(c) or re.fullmatch(r'\d+[a-z]*', n): continue
            where.setdefault(n, set()).add(k)
    for c in ex['rest']['controls']:     # a sheet command that is also on screen at rest (e.g. FAST twice)
        n = norm(c['name'] or c['text'])
        if n in where: where[n].add('rest')
    cross = {k: sorted(v) for k, v in where.items() if len(v) > 1}
    record('V9 no duplicate control names', sz(ex), not per_state and not cross,
           {'same_name_in_one_state': per_state, 'same_command_in_two_places': cross})


# ---------------------------------------------------------------- V10 every feature reachable
def test_v10_every_feature_reachable(ex):
    depth = {}
    for c in ex['rest']['controls']:
        for f in features_of(c): depth.setdefault(f, 0)
    if ex['rest']['ticker']: depth.setdefault('Pipeline News', 0)
    if ex['rest']['credit']: depth.setdefault('Credits', 0)
    for k, d in ex['sheets'].items():
        for c in d['new']:
            for f in features_of(c): depth.setdefault(f, 1)
    for k, d in ex['depth2'].items():
        for c in d['new']:
            for f in features_of(c): depth.setdefault(f, 2)
    missing = [f for f in FEATURES if f not in depth]
    sub = [d for k, d in ex['depth2'].items() if 'Find substations' in d['feats']]
    subn = [c for d in sub for c in d['new']]
    # Find substations may itself be a category: then its sheet holds the sub-commands
    for k, d in ex['sheets'].items():
        if re.search(FEATURES['Find substations'] + r'|^subs?\b|substation', k, re.I): subn += d['new']
    has_search = any(c['tag'] in ('input', 'textarea') or c['role'] == 'searchbox' for c in subn)
    has_ukpn = any('UKPN secondaries' in features_of(c) for c in subn)
    ok = not missing and has_search and has_ukpn
    record('V10 every feature reachable (<=2 taps; Find substations has search + UKPN)', sz(ex), ok,
           {'missing': missing, 'depth': depth, 'find_has_search': has_search, 'find_has_ukpn_switch': has_ukpn,
            'categories': {k: [c['name'][:24] for c in d['new']][:24] for k, d in ex['sheets'].items()}})


# ---------------------------------------------------------------- V11 movement + keys + M
PROBE = "() => { const c = window.PILOT && PILOT.camLL ? PILOT.camLL() : null; return c && { spd: c.speed, alt: c.alt, hdg: c.hdg, mode: PILOT.mode ? PILOT.mode() : null }; }"


@pytest.mark.parametrize('w,h', [(390, 844), (1366, 768)], ids=['390x844', '1366x768'])
def test_v11_movement_covered(browser, base_url, w, h):
    v = View(browser, base_url, w, h); rest = v.fresh(); pg = v.pg
    stick = next((c for c in rest['controls'] if is_stick(c)), None)
    fb = [c for c in rest['controls'] if is_flight(c, w) and not is_stick(c) and not is_rail(c) and 'FAST' not in features_of(c)]
    rails = [c for c in rest['controls'] if is_rail(c)]
    rr = pg.evaluate("() => { const e = [...document.querySelectorAll('#joy-rail, #p-stick-rail, .p-stick-rail, [data-p-rail]')].find(e => e.getBoundingClientRect().height > 20 && getComputedStyle(e).display !== 'none'); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height, sel: '#' + e.id, name: e.id, text: '', aria: '', title: '', placeholder: '' }; }")
    if rr and not any(abs(c['x'] - rr['x']) < 2 and abs(c['y'] - rr['y']) < 2 for c in rails): rails.append(rr)
    detail = {'stick': stick and label(stick)[:80], 'forward_back': [label(c)[:30] for c in fb]}
    detail['rails'] = [label(c)[:40] for c in rails]
    if not pg.evaluate(PROBE):
        v.ctx.close(); record('V11 movement covered + keys + M', f'{w}x{h}', False, 'PILOT.camLL() not available'); return

    def delta(fn, ms=1300):
        a = pg.evaluate(PROBE); fn(); pg.wait_for_timeout(ms); b = pg.evaluate(PROBE)
        return {'spd': round(b['spd'] - a['spd'], 1), 'alt': round(b['alt'] - a['alt'], 1),
                'hdg': round((b['hdg'] - a['hdg'] + 540) % 360 - 180, 1)}
    for _ in range(24):      # wait out the arrival glide so idle drift does not mask the gestures
        a = pg.evaluate(PROBE); pg.wait_for_timeout(500); b = pg.evaluate(PROBE)
        if abs(b['spd'] - a['spd']) < 2 and abs(b['alt'] - a['alt']) < 2: break
    idle = delta(lambda: None)
    got = {'spd': 0, 'alt': 0, 'hdg': 0}; gest = {}
    if stick and stick['w'] > 0:
        cx, cy, R = stick['x'] + stick['w'] / 2, stick['y'] + stick['h'] / 2, min(stick['w'], stick['h']) / 2
        for nm, (fx, fy) in {'up': (0, -.8), 'down': (0, .8), 'right': (.8, 0), 'ring-top': (0, -.97), 'ring-bottom': (0, .97)}.items():
            def g(fx=fx, fy=fy):
                pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx + fx * R, cy + fy * R, steps=6)
            d = delta(g); pg.mouse.up(); pg.wait_for_timeout(500); gest[nm] = d
            for k in got: got[k] = max(got[k], abs(d[k]) - abs(idle[k]))
    for c in rails:  # drag the height rail up and down
        for nm, fy in (('up', -0.45), ('down', 0.45)):
            def drag(c=c, fy=fy):
                x, y = c['x'] + c['w'] / 2, c['y'] + c['h'] / 2
                pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x, y + fy * c['h'], steps=6)
            d = delta(drag); pg.mouse.up(); pg.wait_for_timeout(400); gest[f'rail {nm}'] = d
            for k in got: got[k] = max(got[k], abs(d[k]) - abs(idle[k]))
    for c in fb:     # hold each forward/back button
        def hold(c=c):
            pg.mouse.move(c['x'] + c['w'] / 2, c['y'] + c['h'] / 2); pg.mouse.down()
        d = delta(hold); pg.mouse.up(); pg.wait_for_timeout(400); gest['hold ' + label(c)[:16]] = d
        for k in got: got[k] = max(got[k], abs(d[k]) - abs(idle[k]))
    detail.update(idle=idle, gestures=gest, best_change_over_idle=got)
    ok = got['spd'] > 5 and got['hdg'] > 3 and got['alt'] > 3 if w < 900 else True
    if w >= 900:
        keys = {}
        for k in ('w', 'd', 'e'):
            pg.keyboard.down(k); keys[k] = delta(lambda: None, 1000); pg.keyboard.up(k); pg.wait_for_timeout(300)
        m0 = pg.evaluate(PROBE)['mode']; sheets0 = len(v.census()['sheets'])
        pg.mouse.click(w / 2, h / 2); pg.keyboard.press('m'); pg.wait_for_timeout(700)
        after = v.census(); m1 = after['mode']
        ov = pg.evaluate("() => [...document.querySelectorAll('.p-goto-map, .p-goto-ov, [class*=overview]')].some(e => e.getBoundingClientRect().width > 200 && getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden')")
        detail.update(keys=keys, m_key={'mode_before': m0, 'mode_after': m1, 'overview_opened': ov, 'sheets_before': sheets0, 'sheets_after': len(after['sheets'])})
        ok = ok and keys['w']['spd'] - idle['spd'] > 3 and abs(keys['d']['hdg']) > 3 and keys['e']['alt'] - idle['alt'] > 3 \
            and m1 != m0 and not ov
        if stick:   # a desktop that shows the stick must fly by it too
            ok = ok and got['spd'] > 5 and got['hdg'] > 3 and got['alt'] > 3
    v.ctx.close()
    record('V11 movement covered (speed, turn, climb) + desktop keys + M cycles views', f'{w}x{h}', ok, detail)


# ---------------------------------------------------------------- V12 hygiene
def test_v12_no_overlap_or_clip(ex):
    r = ex['rest']
    cov = [f'{c["sel"]} under {c["covered"]}' for c in r['controls'] if c['covered']]
    record('V12 no overlapping/covered/clipped controls (hygiene)', sz(ex), not r['overlaps'] and not r['clipped'] and not cov,
           {'overlaps': r['overlaps'], 'clipped': r['clipped'], 'covered_centres': cov})
