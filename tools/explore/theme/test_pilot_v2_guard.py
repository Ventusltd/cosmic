"""Drone View UI v2 guard: the clean-screen rules every new control must keep (WP17, POLISH-4; gate tier B).

Source of the rules: /tmp/vk/ui2/BRIEF.md (owner request 2026-12-06 11:07, binding) and the Grid Highway brief
("the see-through HUD/stick and the bottom category row GO|VIEW|SUBS|GRID|MORE stay ... with no new clutter").
One-page summary for builders: V2-RULES.md beside this file. The page census is adapted from the UI2 QA lane's
_v2rules.py (WITNESS-71); this file is the short layout guard, test_highway_rules.py (WP10) holds the owner addenda.

Checked at 390x844 (touch phone) and 1366x768 (desktop), fresh profile, default view, at rest:
  G1  nothing in the middle of the screen: no control and no painted box in the central band
      (x 15-85 %, y 20-70 %) other than the reticle.
  G2  at rest only five zones: the HUD strip at the top, the stick cluster (stick, forward/back, FAST), the one
      category row, the edge ticker and the attribution line. No other visible control or floating box.
  G3  one bottom row of at most five category buttons, each named GO, VIEW, SUBS, GRID or MORE (on desktop the row
      may sit in a top bar instead); no second row of buttons near the bottom.
  G4  one sheet open at a time: each category opens exactly one sheet, opening a second category leaves one sheet,
      and Escape or the same category closes it back to the rest state.
  G5  see-through: every HUD surface has background alpha <= 0.25; stick fill <= 0.15, knob <= 0.35, ring
      border <= 2 px, and the forward/back/FAST buttons <= 0.25.
  G6  44 px taps: every control at rest and every button-like control inside each sheet is at least 44x44 CSS px
      (half a pixel slack). Text links inside the attribution line or inside sheet prose are exempt.
  G7  no duplicate controls: no two visible controls with the same name in one state, no command offered under
      two categories, and no sheet command that is also on screen at rest.
  G8  after a jump: the short-lived exceptions below may appear, but at most one previous and one next node control,
      nothing new outside them, and the middle stays empty except the arrival countdown ring.
  G9  no OpenStreetMap "Street" choice in VIEW (addendum 8: CARTO map styles only).
  G10 chrome always dark: HUD, row, stick, sheet, credit and the sky stay dark after every VIEW choice, and a stored
      light choice is not restored at start (addendum 7). G9 and G10 are xfail naming WP13 until WP13's
      pilot-view.js exists, then strict.

Short-lived exceptions live in one constant, TRANSIENT (keep the list short; each entry states its lifetime). Anything
else a new feature adds (arrival, compass, offline, zoom out, jump UI, Grid Highway, GridAtlas hand-off, landmarks)
must be a row or chip inside a sheet.

The page is published into a temp site with inject.py exactly as the explore build does, served locally with
?offline=1, and every non-local request is aborted. Skips only when Playwright/Chromium is missing.
Env: V2_GUARD_OUT=<file.json> writes every rule's detail; V2_GUARD_SHOTS=<dir> saves screenshots;
PILOT_THEME=<theme dir> tests another tree (default: the folder holding this file).
Run (browser tests one at a time on the shared machine):
  /tmp/vk/build/bin/brun.sh <WP> python3 -m pytest -q tools/explore/theme/test_pilot_v2_guard.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, os, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = Path(os.environ['PILOT_THEME']) if os.environ.get('PILOT_THEME') else HERE
SIZES = [(390, 844), (1366, 768)]
IDS = [f'{w}x{h}' for w, h in SIZES]

CATEGORIES = ('GO', 'VIEW', 'SUBS', 'GRID', 'MORE')   # owner wording, Grid Highway brief
CAT_MAX = 5
TAP = 43.5                       # 44 CSS px with half a pixel for sub-pixel layout
HUD_ALPHA_MAX = 0.25
STICK_FILL_MAX, KNOB_FILL_MAX, RING_MAX_PX, FLIGHT_BTN_MAX = 0.15, 0.35, 2.0, 0.25
MIDDLE = (0.15, 0.85, 0.20, 0.70)   # x0, x1, y0, y1 as fractions of the viewport
SETTLE_MS = 2500
TOP_BAR_PX = 72                  # desktop GridAtlas-like top bar

# The only controls allowed outside the five zones, and only for as long as stated. Selectors are matched with
# Element.closest(), so a button inside a listed group counts as that group.
TRANSIENT = {
    'arrival countdown (Now / Skip, or the ring with its skip X)': {
        'sel': '#p-arrival, [data-p-arrival], .p-arrival-ring, [data-p-arrival-ring]',
        'lifetime': 'only while the 5 s countdown after an arrival runs (owner addenda 1 and 4)',
        'middle': True},          # WP20 may move it to a ring at the crosshair: the one thing allowed in the middle
    'previous / next connected node': {
        'sel': '#p-hj, .p-hj-prev, .p-hj-next, [data-p-step]',
        'lifetime': 'only after a jump, while the camera is on a connected node; one set at most',
        'middle': False},
    'short note': {
        'sel': '#note, .pl-toast',
        'lifetime': 'hides itself within 5 s (PILOT.note)',
        'middle': False},
    'marked short-lived element': {
        'sel': '[data-p-transient]',
        'lifetime': 'as written in its data-p-transient attribute; must not show at rest',
        'middle': False},
}
# Breaches already known on base/1, each with the package that removes it. A run whose only breaches are listed here
# reports xfail (visible, not silent); a new breach fails. Delete an entry once its package has merged.
KNOWN = {
    'VIEW sheet offers Satellite and Street twice: pilot-arrival.js view row (button.p-arrival-v) and pilot-modes.js '
    '(button.p-modes-btn)': {'match': r'p-arrival-v', 'fixed_by': 'WP13 (one Highway, Satellite, Street control; '
                                                                   'arrival view block removed through WP20)'},
}
TRANSIENT_SEL = ', '.join(v['sel'] for v in TRANSIENT.values())
MIDDLE_OK_SEL = ', '.join(v['sel'] for v in TRANSIENT.values() if v['middle'])
HUD_SEL = '#hud, [data-p-zone="hud"], .p-hud-strip'
STICK_SEL = '#p-bl, #joy, #joy-rail, [data-p-stick], #p-fast, #p-stick-fast, [id^="p-stick-"], [data-p-zone="bl"]'
TICKER_SEL = '#p-ticker-edge, .p-ticker-host, .p-ticker, [data-ticker], [role=marquee]'
CREDIT_SEL = '#credit, [data-p-zone="credit"], .p-credit, .p-attrib'
ROW_SEL = '#p-sheet-dock, [data-p-cat]'
SHEET_SEL = ('[role=dialog], [aria-modal=true], #p-sheet, .p-sheet, [data-p-sheet], [data-sheet], .sheet, '
             '.p-panel, .p-tab-panel, [role=tabpanel], [role=menu]')
FLIGHT_NAME = re.compile(r'^(forward|back(ward)?)\b(?! to)|^fast\b|fast mode|flight stick|^climb|^descend|height rail', re.I)
GENERIC = {'', 'x', 'close', 'ok', 'done', 'back', 'on', 'off', 'clear', 'go', 'all', 'none', 'more', 'less',
           'cancel', 'search', 'show', 'hide', 'open'}
RESULTS: dict = {}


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

# ---------------------------------------------------------------- page census (adapted from _v2rules.CENSUS)
CENSUS = r"""
(cfg) => {
  const vw = innerWidth, vh = innerHeight;
  const Q = 'button,a[href],input:not([type=hidden]),select,textarea,summary,[role=button],[role=switch],[role=tab],' +
    '[role=menuitem],[role=menuitemcheckbox],[role=menuitemradio],[role=slider],[role=application],[role=checkbox],' +
    '[role=radio],[role=searchbox]';
  const QB = Q.replace(/,?input[^,]*|,?select|,?textarea|,?\[role=searchbox\]/g, '');
  const shown = el => { const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e);
      if (c.display === 'none' || c.visibility === 'hidden' || +c.opacity < 0.05 || e.hidden) return false; }
    return r.right > 0 && r.bottom > 0 && r.left < vw && r.top < vh; };
  const sel = e => e.id ? '#' + e.id : e.tagName.toLowerCase() +
    (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const path = el => { const a = []; for (let x = el; x && x !== document.body; x = x.parentElement) {
      if (x.id) { a.unshift('#' + CSS.escape(x.id)); break; }
      let i = 1; for (let s = x.previousElementSibling; s; s = s.previousElementSibling) if (s.tagName === x.tagName) i++;
      a.unshift(x.tagName.toLowerCase() + ':nth-of-type(' + i + ')'); }
    return (a[0] && a[0][0] === '#' ? '' : 'body > ') + a.join(' > '); };
  const txt = e => (e.innerText || e.value || '').replace(/\s+/g, ' ').trim();
  const name = e => {
    const by = e.getAttribute('aria-labelledby');
    if (by) return by.split(/\s+/).map(i => (document.getElementById(i) || {}).textContent || '').join(' ').replace(/\s+/g, ' ').trim();
    if (e.getAttribute('aria-label')) return e.getAttribute('aria-label').trim();
    if (e.labels && e.labels.length) return [...e.labels].map(l => l.textContent).join(' ').replace(/\s+/g, ' ').trim();
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName)) return (e.getAttribute('title') || e.placeholder || '').trim();
    return txt(e) || (e.getAttribute('title') || '').trim(); };
  const alphaOf = s => { if (!s || s === 'none' || s === 'transparent') return 0; let m = 0, any = false;
    for (const c of s.matchAll(/rgba?\(([^)]+)\)/g)) { any = true; const p = c[1].split(/[ ,\/]+/).filter(Boolean);
      let a = p.length >= 4 ? p[3] : '1'; a = a.endsWith('%') ? parseFloat(a) / 100 : parseFloat(a); m = Math.max(m, isNaN(a) ? 1 : a); }
    if (/url\(/.test(s)) { any = true; m = Math.max(m, 1); }
    return any ? m : 0; };
  const opac = e => { let o = 1; for (let n = e; n && n.nodeType === 1; n = n.parentElement) o *= +getComputedStyle(n).opacity; return o; };
  const fill = e => { const c = getComputedStyle(e); return +(Math.max(alphaOf(c.backgroundColor), alphaOf(c.backgroundImage)) * opac(e)).toFixed(3); };
  const ring = e => { const c = getComputedStyle(e); return Math.max(parseFloat(c.borderTopWidth) || 0, parseFloat(c.borderLeftWidth) || 0,
    (parseFloat(c.outlineWidth) || 0) * (c.outlineStyle !== 'none')); };
  const R = e => { const r = e.getBoundingClientRect(); return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) }; };
  const pick = s => [...document.querySelectorAll(s)].find(shown) || null;
  let hud = pick(cfg.hud);
  if (hud) for (let p = hud.parentElement; p && p !== document.body; p = p.parentElement) if (getComputedStyle(p).position === 'fixed') hud = p;
  const stick = pick('#joy, [data-p-stick]');
  const knob = stick && stick.querySelector('#knob, .knob, [data-knob], [class*=knob]');
  const ticker = pick(cfg.ticker), credit = pick(cfg.credit);
  const inZone = (e, s) => !!(s && e.closest(s));
  const ctl = [...document.querySelectorAll(Q)].filter(shown).filter(e => !e.closest('[inert],[aria-hidden=true]'))
    .filter(e => !e.parentElement.closest(QB) || e.matches('input,select,textarea'));
  const controls = ctl.map(e => { const r = e.getBoundingClientRect(); const p = e.parentElement;
    return { qa: path(e), sel: sel(e), tag: e.tagName.toLowerCase(), type: e.type || '', role: e.getAttribute('role') || '',
      name: name(e), text: txt(e).slice(0, 60), href: e.getAttribute('href'),
      x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height), fill: fill(e),
      inHud: !!(hud && hud.contains(e)), inStick: inZone(e, cfg.stick), inTicker: !!(ticker && ticker.contains(e)) || inZone(e, cfg.ticker),
      inCredit: !!(credit && credit.contains(e)) || inZone(e, cfg.credit), inRow: inZone(e, cfg.row), inSheet: inZone(e, cfg.sheet),
      transient: inZone(e, cfg.transient), middleOk: !!cfg.middleOk && inZone(e, cfg.middleOk),
      inline: e.tagName === 'A' && !!p && /^(P|SMALL|SPAN|LI|DD|TD|FIGCAPTION|LABEL)$/.test(p.tagName) && txt(p).length > txt(e).length + 2 }; });
  // outermost fixed/absolute boxes with paint or text: what floats over the map
  const boxes = [...document.querySelectorAll('body *')].filter(e => { const c = getComputedStyle(e);
      if (!(c.position === 'fixed' || c.position === 'absolute' || c.position === 'sticky') || e.tagName === 'CANVAS' || !shown(e)
          || e.closest('[aria-hidden=true]')) return false;
      const r = e.getBoundingClientRect(); if (r.width * r.height < 300) return false;
      if (!txt(e) && fill(e) < 0.02 && ring(e) === 0 && !e.querySelector('svg,img,canvas,button')) return false;
      for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) {
        const q = getComputedStyle(p).position; if (q === 'fixed' || q === 'absolute' || q === 'sticky') return false; }
      return true; })
    .map(e => ({ ...R(e), qa: path(e), sel: sel(e), text: txt(e).slice(0, 60),
      zone: (hud && (hud === e || hud.contains(e) || e.contains(hud))) ? 'hud' : inZone(e, cfg.stick) || (stick && e.contains(stick)) ? 'stick'
        : (ticker && (ticker === e || ticker.contains(e) || e.contains(ticker))) ? 'ticker'
        : (credit && (credit === e || credit.contains(e) || e.contains(credit))) ? 'credit'
        : e.matches(cfg.row) || inZone(e, cfg.row) ? 'row' : e.matches(cfg.sheet) || inZone(e, cfg.sheet) || e.querySelector(cfg.sheet) ? 'sheet' : null,
      transient: inZone(e, cfg.transient), middleOk: !!cfg.middleOk && inZone(e, cfg.middleOk) }));
  const plates = hud ? [hud, ...hud.querySelectorAll('*')].filter(shown).filter(e => { const r = e.getBoundingClientRect();
      return e === hud || r.width * r.height >= 1500; }).map(e => ({ sel: sel(e), fill: fill(e), ...R(e) })) : [];
  const sheets = [...document.querySelectorAll(cfg.sheet)].filter(shown)
    .filter(e => { const r = e.getBoundingClientRect(); return r.width * r.height >= 6000; })
    .filter((e, i, a) => !a.some(o => o !== e && o.contains(e))).map(e => ({ sel: sel(e), ...R(e) }));
  return { vw, vh, controls, boxes, sheets,
    hud: hud && { sel: sel(hud), ...R(hud), fill: fill(hud), plates },
    stick: stick && { sel: sel(stick), ...R(stick), fill: fill(stick), ring: ring(stick), knob: knob && { sel: sel(knob), fill: fill(knob) } } };
}
"""
CFG = {'hud': HUD_SEL, 'stick': STICK_SEL, 'ticker': TICKER_SEL, 'credit': CREDIT_SEL, 'row': ROW_SEL, 'sheet': SHEET_SEL,
       'transient': TRANSIENT_SEL, 'middleOk': MIDDLE_OK_SEL}


# ---------------------------------------------------------------- helpers
def label(c):
    return c['name'] or c['text']


def norm(s):
    s = s.lower().replace('satellite', 'sat').replace('&', 'and')
    s = re.sub(r'\(.*?\)|\[.*?\]', '', s)
    s = re.sub(r'\b[a-z]\b$', '', s.strip())
    return re.sub(r'[^a-z0-9]+', '', s)


def cat_of(c):
    m = re.match(r'^\s*(' + '|'.join(CATEGORIES) + r')\b', c.get('text') or c.get('name') or '')
    return m.group(1) if m else None


def is_buttonlike(c):
    return c['tag'] in ('button', 'a', 'summary') or c['role'] in (
        'button', 'switch', 'tab', 'menuitem', 'menuitemcheckbox', 'menuitemradio', 'checkbox', 'radio') \
        or c['type'] in ('checkbox', 'radio', 'button', 'submit')


def is_flight(c):
    return c['inStick'] or bool(FLIGHT_NAME.search(label(c).strip()))


def in_middle(b, vw, vh):
    x0, x1, y0, y1 = MIDDLE
    return b['x'] < vw * x1 and b['x'] + b['w'] > vw * x0 and b['y'] < vh * y1 and b['y'] + b['h'] > vh * y0


_SRC = None


def where(sel):
    """file:line of the first theme source line naming this element's id or class (a hint for the breach report)."""
    global _SRC
    if _SRC is None:
        _SRC = [(p.name, i, ln) for p in sorted(THEME.glob('pilot*.js')) + sorted(THEME.glob('pilot*.html'))
                for i, ln in enumerate(p.read_text(encoding='utf-8', errors='replace').splitlines(), 1)]
    m = re.match(r'^#([\w-]+)', sel) or re.match(r'^\w+\.([\w-]+)', sel)
    if not m:
        return 'unknown'
    tok = m.group(1)
    rx = re.compile(r'''(['"])%s\1|id=\\?['"]%s\\?['"]|class(Name)?=\\?['"][^'"]*\b%s\b''' % ((re.escape(tok),) * 3))
    for f, i, ln in _SRC:
        if rx.search(ln):
            return f'{f}:{i}'
    return 'unknown'


def breach(kind, c):
    return f'{c["sel"]} "{label(c)[:40] if "name" in c else c.get("text", "")[:40]}" {c["w"]}x{c["h"]} at {c["x"]},{c["y"]} ({where(c["sel"])}) [{kind}]'


def record(rule, size, ok, detail, breaches=()):
    known = {k: v['fixed_by'] for k, v in KNOWN.items() if any(re.search(v['match'], b) for b in breaches)}
    only_known = not ok and breaches and all(any(re.search(v['match'], b) for v in KNOWN.values()) for b in breaches)
    RESULTS.setdefault(rule, {})[size] = {'pass': bool(ok), 'xfail_known': bool(only_known), 'known': known, 'detail': detail}
    if only_known:
        pytest.xfail(f'{rule} @ {size}: only known breaches, each with its fixing package: {json.dumps(known)}')
    assert ok, f'{rule} @ {size}: {json.dumps(detail, ensure_ascii=False)[:2000]}'


def is_close(c):
    return bool(re.match(r'^(×|x|✕|close\b.*|done|hide\b.*)$', label(c).strip(), re.I))


# ---------------------------------------------------------------- site, browser, exploration
@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-v2-guard-'))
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
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html?offline=1'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()
    out = os.environ.get('V2_GUARD_OUT')
    if out:
        Path(out).write_text(json.dumps(RESULTS, indent=1, ensure_ascii=False))


def _page(browser, url, w, h):
    mob = w < 900
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=mob, is_mobile=mob,
                              device_scale_factor=2 if mob else 1, reduced_motion='no-preference')
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
    pg = ctx.new_page()
    pg.goto(url, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.modules && PILOT.modules().length >= 3', timeout=20000)
    pg.wait_for_timeout(SETTLE_MS)
    return ctx, pg


def _census(pg):
    return pg.evaluate(CENSUS, CFG)


def _shot(pg, name):
    d = os.environ.get('V2_GUARD_SHOTS')
    if d:
        Path(d).mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(Path(d) / f'v2guard-{name}.png'))


def _click(pg, qa, wait=700):
    loc = pg.locator(qa).first
    try:
        loc.click(timeout=2000)
    except Exception:
        try:
            loc.dispatch_event('click', timeout=1500)
        except Exception:
            pass
    pg.wait_for_timeout(wait)
    return _census(pg)


EXPLORED: dict = {}


def explore(browser, url, w, h):
    """Rest census (after 6 s more, so short notes are gone), then on the same page: each category's sheet, a switch
    to the next category, and the close."""
    if (w, h) in EXPLORED:
        return EXPLORED[(w, h)]
    ctx, pg = _page(browser, url, w, h)
    pg.wait_for_timeout(6000)
    rest = _census(pg)
    _shot(pg, f'{w}x{h}-rest')
    rest_q = {c['qa'] for c in rest['controls']}
    cats = sorted([c for c in rest['controls'] if cat_of(c) and is_buttonlike(c) and not c['inSheet']], key=lambda c: (c['y'], c['x']))
    sheets, switching = {}, []
    for i, c in enumerate(cats):
        after = _click(pg, c['qa'])
        _shot(pg, f'{w}x{h}-sheet-{cat_of(c)}')
        new = [x for x in after['controls'] if x['qa'] not in rest_q]
        nxt = cats[(i + 1) % len(cats)] if len(cats) > 1 else None
        sw = _click(pg, nxt['qa']) if nxt else after
        switching.append({'a': cat_of(c), 'b': nxt and cat_of(nxt), 'sheets': [s['sel'] for s in sw['sheets']]})
        # close: Escape (from a panel it steps back first, so press up to three times), then the same category again
        closed, how = sw, None
        for k in range(3):
            pg.keyboard.press('Escape'); pg.wait_for_timeout(350); closed = _census(pg)
            if len(closed['sheets']) <= len(rest['sheets']):
                how = 'Escape' + (' x%d' % (k + 1) if k else ''); break
        if how is None and nxt:
            closed = _click(pg, nxt['qa'])
            how = 'tap category again' if len(closed['sheets']) <= len(rest['sheets']) else None
        sheets[cat_of(c)] = {'cat': c, 'census': after, 'new': new, 'close_how': how,
                             'still_open': [s['sel'] for s in closed['sheets']] if how is None else []}
    ctx.close()
    EXPLORED[(w, h)] = {'rest': rest, 'cats': cats, 'sheets': sheets, 'switching': switching}
    return EXPLORED[(w, h)]


@pytest.fixture(params=SIZES, ids=IDS)
def ex(request, browser, served):
    w, h = request.param
    return explore(browser, served, w, h)


def sz(ex):
    return f"{ex['rest']['vw']}x{ex['rest']['vh']}"


# ---------------------------------------------------------------- G1 nothing in the middle
def test_g1_nothing_in_the_middle(ex):
    r = ex['rest']; vw, vh = r['vw'], r['vh']
    bad = [breach('control', c) for c in r['controls'] if in_middle(c, vw, vh)]
    bad += [breach('box', b) for b in r['boxes'] if in_middle(b, vw, vh) and b['zone'] != 'hud']
    record('G1 nothing in the middle of the screen at rest', sz(ex), not bad, {'middle_band': MIDDLE, 'breaches': bad}, bad)


# ---------------------------------------------------------------- G2 only the five zones at rest
def _outside_zones(c, r, desk):
    hud_bottom = (r['hud']['y'] + r['hud']['h']) if r['hud'] else 0
    if c.get('inHud') or c.get('zone') in ('hud', 'stick', 'ticker', 'credit', 'row'):
        return False
    if c.get('inStick') or c.get('inTicker') or c.get('inCredit') or c.get('inRow') or ('name' in c and is_flight(c)) or cat_of(c):
        return False
    if c['y'] + c['h'] <= hud_bottom + 4 or (desk and c['y'] + c['h'] <= TOP_BAR_PX):
        return False                                      # the HUD strip and its tap targets (back, details)
    return True


def test_g2_only_five_zones_at_rest(ex):
    r = ex['rest']; desk = r['vw'] >= 900
    extra = [breach('control', c) for c in r['controls'] if _outside_zones(c, r, desk)]
    extra += [breach('box', b) for b in r['boxes'] if _outside_zones(b, r, desk)]
    record('G2 at rest only HUD strip, stick cluster, category row, ticker and attribution', sz(ex),
           not extra and r['hud'] is not None, {'hud': r['hud'] and r['hud']['sel'], 'breaches': extra,
                                                'transient_rules': {k: v['lifetime'] for k, v in TRANSIENT.items()},
                                                'controls_at_rest': len(r['controls'])}, extra)


# ---------------------------------------------------------------- G3 one bottom row, <= 5 named categories
def test_g3_one_bottom_row(ex):
    r = ex['rest']; vw, vh = r['vw'], r['vh']; desk = vw >= 900
    cats = ex['cats']
    names = [cat_of(c) for c in cats]
    ys = {round(c['y'] + c['h'] / 2) for c in cats}
    one_line = bool(ys) and max(ys) - min(ys) <= 10
    at_bottom = bool(cats) and all(c['y'] > vh * 0.7 for c in cats)
    in_top_bar = desk and bool(cats) and all(c['y'] + c['h'] <= TOP_BAR_PX + 30 for c in cats)
    # any other run of >= 2 button-like controls in the bottom 30 % (stick cluster, ticker and attribution aside)
    pool = [c for c in r['controls'] if is_buttonlike(c) and not cat_of(c) and not is_flight(c) and not c['inTicker']
            and not c['inCredit'] and not c['href'] and c['y'] > vh * 0.7]
    rows = {}
    for c in pool:
        rows.setdefault(round((c['y'] + c['h'] / 2) / 12), []).append(c)
    second = [[breach('row', c) for c in v] for v in rows.values() if len(v) >= 2]
    ok = 2 <= len(cats) <= CAT_MAX and len(set(names)) == len(names) and one_line and (at_bottom or in_top_bar) and not second
    record('G3 one bottom row of at most five categories (GO, VIEW, SUBS, GRID, MORE)', sz(ex), ok, {
        'categories': names, 'allowed': CATEGORIES, 'one_line': one_line, 'at_bottom': at_bottom, 'desktop_top_bar': in_top_bar,
        'second_row': second, 'boxes': [f'{c["sel"]} {c["w"]}x{c["h"]} at {c["x"]},{c["y"]}' for c in cats]})


# ---------------------------------------------------------------- G4 one sheet at a time
def test_g4_one_sheet_at_a_time(ex):
    base = len(ex['rest']['sheets'])
    each = {k: [s['sel'] for s in d['census']['sheets']] for k, d in ex['sheets'].items()}
    none_opened = [k for k, v in each.items() if len(v) - base < 1]
    several = {k: v for k, v in each.items() if len(v) - base > 1}
    after_switch = {f'{s["a"]} -> {s["b"]}': s['sheets'] for s in ex['switching'] if len(s['sheets']) - base > 1}
    not_closed = {k: d['still_open'] for k, d in ex['sheets'].items() if d['close_how'] is None}
    ok = base == 0 and bool(each) and not none_opened and not several and not after_switch and not not_closed
    record('G4 one sheet open at a time; each closes', sz(ex), ok, {
        'open_at_rest': [s['sel'] for s in ex['rest']['sheets']], 'opens_no_sheet': none_opened, 'opens_several': several,
        'two_open_after_switch': after_switch, 'does_not_close': not_closed,
        'close_method': {k: d['close_how'] for k, d in ex['sheets'].items()}})


# ---------------------------------------------------------------- G5 see-through HUD and stick
def test_g5_see_through_hud_and_stick(ex):
    r = ex['rest']; h, s = r['hud'], r['stick']; vw = r['vw']
    hud_max = max([p['fill'] for p in h['plates']] or [h['fill']]) if h else None
    flight = [c for c in r['controls'] if is_flight(c) and c['sel'] not in ('#joy',)]
    too_opaque = [f'{c["sel"]} "{label(c)[:30]}" alpha {c["fill"]} ({where(c["sel"])})' for c in flight if c['fill'] > FLIGHT_BTN_MAX + 1e-6]
    stick_ok = True
    if s:
        knob = s['knob']
        stick_ok = s['fill'] <= STICK_FILL_MAX + 1e-6 and s['ring'] <= RING_MAX_PX and (not knob or knob['fill'] <= KNOB_FILL_MAX + 1e-6)
    elif vw < 900:
        stick_ok = False                                  # a touch phone must show the stick
    ok = h is not None and hud_max <= HUD_ALPHA_MAX + 1e-6 and stick_ok and not too_opaque
    record('G5 see-through HUD (alpha <= 0.25) and stick', sz(ex), ok, {
        'hud': h and h['sel'], 'hud_max_alpha': hud_max,
        'hud_plates_most_opaque': h and [f'{p["sel"]} {p["fill"]}' for p in sorted(h['plates'], key=lambda p: -p['fill'])[:4]],
        'stick': s and {'sel': s['sel'], 'fill': s['fill'], 'ring_px': s['ring'], 'knob_fill': s['knob'] and s['knob']['fill']},
        'limits': {'hud': HUD_ALPHA_MAX, 'stick': STICK_FILL_MAX, 'knob': KNOB_FILL_MAX, 'ring_px': RING_MAX_PX, 'flight_buttons': FLIGHT_BTN_MAX},
        'flight_buttons_too_opaque': too_opaque})


# ---------------------------------------------------------------- G6 44 px taps
def test_g6_44px_taps(ex):
    def small(cs, buttons_only):
        return [breach('tap', c) for c in cs if (c['w'] < TAP or c['h'] < TAP) and not c['inCredit'] and not c['inline']
                and not (c['inTicker'] and c['href']) and (is_buttonlike(c) or not buttons_only)]
    rest = small(ex['rest']['controls'], False)
    sheets = {k: small([c for c in d['new'] if c['inSheet']], True) for k, d in ex['sheets'].items()}
    sheets = {k: v for k, v in sheets.items() if v}
    record('G6 44 px taps at rest and in every sheet', sz(ex), not rest and not sheets,
           {'tap_px': TAP, 'at_rest': rest, 'in_sheets': sheets}, rest + [b for v in sheets.values() for b in v])


# ---------------------------------------------------------------- G7 no duplicate controls
def test_g7_no_duplicate_controls(ex):
    def dups(cs):
        seen = {}
        for c in cs:
            if c['sel'] == '#joy' or c['inline']:
                continue
            n = norm(label(c))
            if n in GENERIC or len(n) < 2:
                continue
            seen.setdefault(n, []).append(c['sel'])
        return {k: v for k, v in seen.items() if len(v) > 1}
    per_state = {'rest': dups(ex['rest']['controls'])}
    for k, d in ex['sheets'].items():
        per_state[f'sheet {k}'] = dups(d['census']['controls'])
    per_state = {k: v for k, v in per_state.items() if v}
    where_ = {}
    for k, d in ex['sheets'].items():
        for c in d['new']:
            n = norm(label(c))
            if n in GENERIC or len(n) < 3 or c['inline'] or is_close(c) or re.fullmatch(r'\d+[a-z]*', n):
                continue
            where_.setdefault(n, set()).add(k)
    for c in ex['rest']['controls']:
        n = norm(label(c))
        if n in where_:
            where_[n].add('rest')
    cross = {k: sorted(v) for k, v in where_.items() if len(v) > 1}
    flat = [f'{st}: "{n}" {" ".join(v)} ({", ".join(where(x) for x in v)})' for st, d in per_state.items() for n, v in d.items()]
    flat += [f'"{n}" under {", ".join(v)}' for n, v in cross.items()]
    record('G7 no duplicate controls', sz(ex), not per_state and not cross,
           {'same_name_in_one_state': per_state, 'same_command_in_two_places': cross, 'breaches': flat}, flat)


# ---------------------------------------------------------------- G8 after a jump: only the listed exceptions
JUMP = """async () => {
  const t0 = Date.now();
  if (window.PILOT && PILOT.graph && PILOT.graph.load) { try { PILOT.graph.load(); } catch (e) {} }
  while (!(window.PILOT && PILOT.graph && PILOT.graph.ready) && Date.now() - t0 < 20000) await new Promise(r => setTimeout(r, 200));
  if (!(window.gridatlas && gridatlas.navigate && PILOT.graph && PILOT.graph.ready)) return { err: 'navigate or graph not ready' };
  const pick = (q, kv) => { const n = PILOT.graph.find(q, 20).filter(x => x.kv === kv)[0]; return n ? PILOT.graph.record(n.id) : null; };
  const a = pick('Elstree', 400);
  if (!a) return { err: 'no Elstree 400 kV node in the graph' };
  try { await gridatlas.navigate(a.id, { instant: true }); } catch (e) { return { err: 'first jump: ' + (e.code || e) }; }
  const nb = (gridatlas.here() || {}).neighbours || [];
  if (!nb.length) return { err: 'Elstree has no connected node in the graph' };
  try { await gridatlas.navigate(nb[0], { speed: 'hyper' }); } catch (e) { return { err: 'second jump: ' + (e.code || e) }; }
  return { at: (gridatlas.here() || {}).id || null };
}"""
STEP_NAME = re.compile(r'\b(previous|prev|next)\b.*\b(node|substation|landmark|site|stop)\b|^[‹›]$', re.I)


@pytest.mark.parametrize('w,h', SIZES, ids=IDS)
def test_g8_after_a_jump_only_listed_exceptions(browser, served, w, h):
    rest = explore(browser, served, w, h)['rest']
    rest_q = {c['qa'] for c in rest['controls']}
    ctx, pg = _page(browser, served, w, h)
    try:
        j = pg.evaluate(JUMP)
        pg.wait_for_timeout(600)
        after = _census(pg)
        _shot(pg, f'{w}x{h}-after-jump')
        pg.wait_for_timeout(8000)                         # countdown 5 s, then its short status line
        later = _census(pg)
    finally:
        ctx.close()
    if j.get('err'):
        record('G8 after a jump only the listed short-lived exceptions', f'{w}x{h}', False, {'could_not_jump': j['err']})
    vw, vh = after['vw'], after['vh']; desk = vw >= 900
    new = [c for c in after['controls'] if c['qa'] not in rest_q]
    # the HUD's own top read-out line (core .p-hud-top) is part of the HUD strip: after a jump it names the target, its kV
    # and distance (owner relay 16:40, WP12) and clears when the pilot flies off
    hud_line = lambda c: str(c.get('sel', '')).startswith(('#p-hud-top', '.p-hud-top'))
    not_listed = [breach('control', c) for c in new if not c['transient'] and not hud_line(c) and _outside_zones(c, after, desk)]
    not_listed += [breach('box', b) for b in after['boxes'] if not b['transient'] and not hud_line(b) and _outside_zones(b, after, desk)]
    prev = [c['sel'] for c in after['controls'] if STEP_NAME.search(label(c)) and re.search(r'prev|‹', label(c), re.I)]
    nxt = [c['sel'] for c in after['controls'] if STEP_NAME.search(label(c)) and re.search(r'next|›', label(c), re.I)]
    middle = [breach('middle', c) for c in after['controls'] + after['boxes'] if in_middle(c, vw, vh) and not c['middleOk']
              and c.get('zone') != 'hud']
    countdown_left = [breach('outlived', c) for c in later['controls'] if c['middleOk']]   # Now / Skip after the count
    ok = not not_listed and len(prev) <= 1 and len(nxt) <= 1 and not middle and not countdown_left
    record('G8 after a jump only the listed short-lived exceptions', f'{w}x{h}', ok, {
        'jump': j, 'new_controls': [f'{c["sel"]} "{label(c)[:30]}"' for c in new], 'not_in_exception_list': not_listed,
        'previous_controls': prev, 'next_controls': nxt, 'middle': middle, 'countdown_buttons_after_8s': countdown_left,
        'exceptions': {k: v['lifetime'] for k, v in TRANSIENT.items()}}, not_listed + middle + countdown_left)


# ---------------------------------------------------------------- G9, G10: owner addenda 7 and 8 (dark chrome, CARTO only)
# Built by WP13 (one view control, single view state). Until WP13 has landed (its new pilot-view.js is absent) a
# failure here is reported as xfail naming WP13; once pilot-view.js exists the two rules are strict.
WP13_LANDED = (THEME / 'pilot-view.js').exists()
OSM_STREET = re.compile(r'\bstreet\b|openstreetmap|\bosm\b', re.I)
LIGHT_LUM = 0.5           # relative luminance above which a surface or the sky counts as light
VIEW_CHOICE = ('[data-p-mode], [data-p-view], [data-p-mapstyle], [data-p-map-style], #p-sheet [data-p-sheet-cat="view"] '
               '[role=radio], #p-sheet [data-p-sheet-cat="view"] [role=menuitemradio]')
STORED_LIGHT = {'pilot.mode': 'street', 'pilot.view': 'street', 'pilot.mapstyle': 'light', 'pilot.mapStyle': 'light'}

CHROME_JS = r"""
(cfg) => {
  const lum = s => { const m = String(s).match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(parseFloat);
    const a = p.length >= 4 ? p[3] : 1; const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return { l: +(0.2126 * f(p[0]) + 0.7152 * f(p[1]) + 0.0722 * f(p[2])).toFixed(3), a }; };
  const shown = e => { const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    for (let x = e; x; x = x.parentElement) { const c = getComputedStyle(x); if (c.display === 'none' || c.visibility === 'hidden' || x.hidden) return false; } return true; };
  const sel = e => e.id ? '#' + e.id : e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/)[0] : '');
  const out = [];
  for (const e of document.querySelectorAll(cfg.surfaces)) { if (!shown(e)) continue; const c = getComputedStyle(e);
    const bg = lum(c.backgroundColor), fg = lum(c.color);
    // a selected tab or category may be a light highlight (as in GridAtlas); that is a state, not a light theme
    if (/^true$/.test(e.getAttribute('aria-expanded') || e.getAttribute('aria-pressed') || e.getAttribute('aria-selected') || '')) continue;
    out.push({ sel: sel(e), bg: bg && bg.a > 0.05 ? bg.l : null, bgA: bg ? bg.a : 0, fg: fg ? fg.l : null }); }
  const hud = document.querySelector('#hud'); const hb = hud ? hud.getBoundingClientRect().bottom : 60;
  return { surfaces: out, skyY: Math.round(hb + 16), mode: window.PILOT && PILOT.mode ? PILOT.mode() : null,
           view: window.PILOT && PILOT.view && PILOT.view.get ? PILOT.view.get() : null };
}
"""
CHROME_SURFACES = '#hud, #b-hudx, [data-p-cat], #p-sheet-dock, #p-sheet, #joy, #p-stick-fwd, #p-stick-back, #p-fast, #credit'


def _sky_lum(pg, y, vw):
    """mean relative luminance of a strip of the sky just under the HUD, from a screenshot (offline: no tiles there)."""
    import io
    from PIL import Image
    png = pg.screenshot(clip={'x': vw * 0.3, 'y': y, 'width': vw * 0.4, 'height': 24})
    im = Image.open(io.BytesIO(png)).convert('RGB').resize((32, 4))
    b = im.tobytes(); px = [tuple(b[i:i + 3]) for i in range(0, len(b), 3)]
    f = lambda v: (v / 255) / 12.92 if v <= 10 else (((v / 255) + 0.055) / 1.055) ** 2.4
    return round(sum(0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b) for r, g, b in px) / len(px), 3)


def _light(pg, vw, where_):
    c = pg.evaluate(CHROME_JS, {'surfaces': CHROME_SURFACES})
    bad = [f'{where_}: {s["sel"]} background luminance {s["bg"]} (alpha {s["bgA"]})' for s in c['surfaces']
           if s['bg'] is not None and s['bg'] > LIGHT_LUM]
    bad += [f'{where_}: {s["sel"]} dark text (luminance {s["fg"]}) means a light theme' for s in c['surfaces']
            if s['fg'] is not None and s['fg'] < 0.2 and s['sel'] not in ('#joy',)]
    sky = _sky_lum(pg, c['skyY'], vw)
    if sky > LIGHT_LUM:
        bad.append(f'{where_}: sky under the HUD luminance {sky}')
    return bad, {'mode': c['mode'], 'view': c['view'], 'sky': sky}


def _pending_wp13(rule, size, ok, detail, breaches):
    RESULTS.setdefault(rule, {})[size] = {'pass': bool(ok), 'pending': None if WP13_LANDED else 'WP13', 'detail': detail}
    if not ok and not WP13_LANDED:
        pytest.xfail(f'{rule} @ {size}: expected until WP13 lands (pilot-view.js absent): {json.dumps(breaches, ensure_ascii=False)[:600]}')
    assert ok, f'{rule} @ {size}: {json.dumps(detail, ensure_ascii=False)[:2000]}'


def test_g9_no_openstreetmap_street_choice_in_view(ex):
    view = ex['sheets'].get('VIEW')
    if not view:
        _pending_wp13('G9 no OpenStreetMap Street choice in VIEW (addendum 8)', sz(ex), False, {'error': 'no VIEW sheet'}, ['no VIEW sheet'])
    bad = [breach('street', c) for c in view['census']['controls'] if c['inSheet'] and OSM_STREET.search(label(c))]
    _pending_wp13('G9 no OpenStreetMap Street choice in VIEW (addendum 8)', sz(ex), not bad,
                  {'breaches': bad, 'view_controls': [label(c)[:30] for c in view['new']][:30]}, bad)


@pytest.mark.parametrize('w,h', SIZES, ids=IDS)
def test_g10_chrome_always_dark(browser, served, w, h):
    """Every VIEW choice keeps the HUD, row, stick, sheet, credit and sky dark; a remembered light choice is not
    restored at start (addendum 7 rules 2 and 3)."""
    ctx, pg = _page(browser, served, w, h)
    bad, seen = [], {}
    try:
        b, info = _light(pg, w, 'default view'); bad += b; seen['default'] = info
        cat = pg.locator('[data-p-cat="view"]').first
        cat.click(timeout=3000); pg.wait_for_timeout(600)
        n = pg.locator(VIEW_CHOICE).filter(visible=True).count()
        for i in range(min(n, 8)):
            if not pg.locator('#p-sheet').is_visible():
                cat.click(timeout=3000); pg.wait_for_timeout(500)
            loc = pg.locator(VIEW_CHOICE).filter(visible=True).nth(i)
            name = (loc.get_attribute('aria-label') or loc.inner_text() or '').strip()[:30]
            try:
                loc.click(timeout=2000)
            except Exception:
                continue
            pg.wait_for_timeout(900)
            b, info = _light(pg, w, f'VIEW "{name}" (sheet open)'); bad += b
            pg.keyboard.press('Escape'); pg.wait_for_timeout(300); pg.keyboard.press('Escape'); pg.wait_for_timeout(500)
            b, info = _light(pg, w, f'VIEW "{name}"'); bad += b; seen[name] = info
        # a light choice remembered from an earlier visit must not come back at start
        pg.evaluate('(kv) => { for (const k in kv) try { localStorage.setItem(k, kv[k]); } catch (e) {} }', STORED_LIGHT)
        pg.reload(wait_until='load')
        pg.wait_for_function('window.PILOT && PILOT.modules && PILOT.modules().length >= 3', timeout=20000)
        pg.wait_for_timeout(SETTLE_MS)
        b, info = _light(pg, w, 'start with a stored light choice'); bad += b; seen['stored light'] = info
        if str(info['mode']) == 'street' or str(info['view']) == 'street':
            bad.append(f'start with a stored light choice: opened in {info}')
        _shot(pg, f'{w}x{h}-stored-light')
    finally:
        ctx.close()
    _pending_wp13('G10 chrome always dark in every view; no light start (addendum 7)', f'{w}x{h}', not bad,
                  {'breaches': bad, 'views': seen, 'limit_luminance': LIGHT_LUM}, bad)
