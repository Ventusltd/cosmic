"""Browser tests for the see-through flight stick (theme/pilot-stick.js, UI2 lane STICK, GIMBAL-38).

Owner 2026-12-06: see-through joystick, maybe forward/back buttons, almost transparent, not in the way of the full screen.
SPEC.md section 13: pilot-stick.js owns #p-bl / #joy / #joy-rail and moves the core's #p-fast; the core exposes
PILOT.stickInput({yaw, thr, lift}).

Two thumbs (UI2-LEAD): the disc lower left (turn + speed), the climb rail with forward / FAST / back lower right.

Never touches a real theme folder: the base theme (default: the UI2-LEAD worktree, /tmp/vk/ui2/wt/tools/explore/theme) is
copied to a scratch directory, the module is dropped in, and two variants are published with inject.py and served locally:
  - dropin:     the base exactly as it is plus pilot-stick.js/.css (its core hook PILOT.input, the v1 name)
  - integrated: the INTEGRATE.md edits applied (core PILOT.stickInput per SPEC.md section 13, #p-bl in layoutSlots, tests)
Most checks run on 'integrated' only (the machine is shared); 'dropin' gets a smoke test.
Every external host is aborted and the page runs with ?offline=1. Phones 390x844 and 375x667 (touch), desktop 1366x768.
Covers: see-through look (no fills, thin ring, faint knob, brighter only while touched, pixels behind the stick barely
change), 44 px targets, no overlap, bl zone budget, turn / speed / climb through the core, analogue control, forward and
back hold buttons (and switching them off), two-thumb input, FAST held to boost (never a toggle), flight cancel, the one-time hint,
reduced-motion safety, keyboard unchanged, focus ring, no vibration, and the theme's static suite on the integrated copy.
Skips without Playwright/Chromium.
Where it runs from: next to pilot-stick.js in theme/ (after integration), or from the lane folder with the theme at
$PILOT_THEME (default /tmp/vk/ui2/wt/tools/explore/theme). Screenshots: $PILOT_SHOTS (default /tmp/vk/ui2/stick/shots).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_stick.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, io, os, re, shutil, socketserver, subprocess, sys, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SRC = HERE if (HERE / 'pilot.js').is_file() else Path(os.environ.get('PILOT_THEME', '/tmp/vk/ui2/wt/tools/explore/theme'))
MOD = HERE if (HERE / 'pilot-stick.js').is_file() else SRC
SHOTS = Path(os.environ.get('PILOT_SHOTS', '/tmp/vk/ui2/stick/shots'))
VARIANTS = ('dropin', 'integrated')
INT = ('integrated',)
DISC, RAIL, FAST, FWD, BACK = '#joy .p-stick-disc', '#joy-rail', '#p-fast', '#p-stick-fwd', '#p-stick-back'


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pytestmark = pytest.mark.skipif(CH is None or not (MOD / 'pilot-stick.js').is_file() or not (SRC / 'pilot.js').is_file(),
                                reason='Playwright, pilot-stick.js or the theme folder unavailable')

# ------------------------------------------------------------------ INTEGRATE.md edits (file, old, new); idempotent
HOOK_OLD = re.compile(r"  // ---- touch flight: theme/pilot-stick\.js \(one joystick\) feeds these channels through PILOT\.input \(DECLUTTER STICK\)\n.*?\n  \};\n", re.S)
HOOK = """  // ---- touch flight: theme/pilot-stick.js owns #joy (SPEC.md section 13) and feeds these channels through PILOT.stickInput
  var stick = { x: 0, thr: 0 }, btnState = { thr: 0, lift: 0 };
  PILOT.stickInput = function (o) {   // {yaw, thr, lift} in -1..1, analogue like the keys; take: true = the user took control
    o = o || {}; var v = function (x) { return clamp(+x || 0, -1, 1); };
    if ('yaw' in o) stick.x = v(o.yaw); if ('thr' in o) stick.thr = v(o.thr); if ('lift' in o) btnState.lift = v(o.lift);
    if (o.take || stick.x || stick.thr || btnState.lift) userTook();
    applyKeys();
  };
"""
EDITS = [
    ('pilot.js', HOOK_OLD, HOOK),
    ('pilot.js', "    input.pitch = (kd.arrowup ? 1 : 0) - (kd.arrowdown ? 1 : 0) - stick.y * 0.6;\n"
                 "    input.thr = (kd.w ? 1 : 0) - (kd.s ? 1 : 0) + btnState.thr;\n",
                 "    input.pitch = (kd.arrowup ? 1 : 0) - (kd.arrowdown ? 1 : 0);\n"
                 "    input.thr = (kd.w ? 1 : 0) - (kd.s ? 1 : 0) + btnState.thr + stick.thr;\n"),
    ('pilot.js', "var fl = $('p-stick'), card", "var fl = $('p-bl'), card"),
    ('test_pilot_ticker.py', "'#hud, #hud *, #p-stick, #p-stick *,", "'#hud, #hud *, #p-bl, #p-bl *,"),
    ('test_pilot_subfind.py', "'#hud, #hud *, #p-stick, #p-stick *,", "'#hud, #hud *, #p-bl, #p-bl *,"),
]


def integrate(theme: Path) -> None:
    for name, old, new in EDITS:
        f = theme / name
        if not f.is_file():
            continue
        s = f.read_text(encoding='utf-8')
        if isinstance(old, re.Pattern):
            n = len(old.findall(s))
            if n == 0 and (new == '' or new in s):
                continue   # already applied
            assert n == 1, f'{name}: {old.pattern[:60]!r} matched {n} times; INTEGRATE.md is out of date'
            s = old.sub(lambda m: new, s)
        else:
            if new and new in s or (not new and old not in s):
                continue
            if name.startswith('test_') and old not in s:
                continue   # another lane rewrote that test's selector list (UI2-LEAD)
            assert s.count(old) == 1, f'{name}: {old[:60]!r} found {s.count(old)} times; INTEGRATE.md is out of date'
            s = s.replace(old, new)
        f.write_text(s, encoding='utf-8')


def _scratch(root: Path, variant: str) -> Path:
    theme = root / variant / 'theme'
    shutil.copytree(SRC, theme, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'))
    for n in ('pilot-stick.js', 'pilot-stick.css', 'test_pilot_stick.py'):
        if (MOD / n).is_file() and MOD != theme:
            shutil.copyfile(MOD / n, theme / n)
    if variant == 'integrated':
        integrate(theme)
    return theme


def _publish(theme: Path) -> Path:
    spec = importlib.util.spec_from_file_location(f'inject_{theme.parent.name}', theme / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    site = theme.parent / 'site'
    vers = inj.copy_assets(site)
    inj.sync_pilot(site, vers)
    (site / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (site / 'favicon.ico').write_bytes(b'')
    (site / 'theme' / 'play-index.json').write_text('{}')
    return site


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope='module')
def scratch():
    root = Path(tempfile.mkdtemp(prefix='pilot-stick-test-'))
    out, servers = {}, []
    for v in VARIANTS:
        theme = _scratch(root, v)
        site = _publish(theme)
        handler = functools.partial(_Quiet, directory=str(site))
        srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        out[v] = {'theme': theme, 'url': f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'}
    yield out
    for s in servers:
        s.shutdown()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _open(browser, url, w=390, h=844, reduced=False, hint_seen=True, ctx=None, init=None, q='', feel=False, stop=True, auto=True):
    if ctx is None:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900,
                                  reduced_motion='reduce' if reduced else 'no-preference')
        if hint_seen:
            ctx.add_init_script("try { localStorage.setItem('p-stick-hint', '1'); } catch (e) {}")
        if feel:   # automated browsers get no visual feel unless they ask (pilot-stick.js, like pilot-opening.js)
            ctx.add_init_script("try { localStorage.setItem('p-feel', '1'); } catch (e) {}")
        if init:
            ctx.add_init_script(init)
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(url + '?offline=1' + q, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && PILOT.stick', timeout=15000)
    if auto:
        pg.evaluate('PILOT.setManualSpeedKmh(null)')  # inherited stick tests exercise AUTO explicitly
    if stop:
        pg.evaluate('PILOT.stop()')
    pg.wait_for_timeout(400)
    return ctx, pg, errs


def _cam(pg):
    return pg.evaluate('PILOT.camLL()')


def _centre(pg, sel):
    b = pg.locator(sel).bounding_box()
    return b['x'] + b['width'] / 2, b['y'] + b['height'] / 2, b


def _hold(pg, sel, fx, fy, ms):
    """Press the centre of sel, slide to (fx, fy) x half-size from the centre, hold ms, release. Returns the axes held."""
    cx, cy, b = _centre(pg, sel)
    pg.mouse.move(cx, cy); pg.mouse.down()
    if fx or fy:
        pg.mouse.move(cx + fx * b['width'] / 2, cy + fy * b['height'] / 2, steps=4)
    pg.wait_for_timeout(ms)
    axes = pg.evaluate('PILOT.stick.axes()')
    pg.mouse.up()
    pg.wait_for_timeout(60)
    return axes


def _dh(a, b):
    return (b - a + 540) % 360 - 180


def _overlap(a, b):
    return a['x'] < b['x'] + b['width'] - 1 and b['x'] < a['x'] + a['width'] - 1 and a['y'] < b['y'] + b['height'] - 1 and b['y'] < a['y'] + a['height'] - 1


def _alpha(c):
    m = re.match(r'rgba?\(([^)]+)\)', c or '')
    if not m:
        return 1.0 if c and c not in ('transparent', 'none') else 0.0
    p = [float(x) for x in re.split(r'[\s,/]+', m.group(1).strip()) if x]
    return p[3] if len(p) > 3 else 1.0


STYLE_JS = '''sel => { const e = document.querySelector(sel), s = getComputedStyle(e);
  return {bg: s.backgroundColor, bc: s.borderTopColor, bw: parseFloat(s.borderTopWidth), op: +s.opacity, td: s.transitionDuration}; }'''

# bl-zone controls the ACCESS gate counts (same selector as test_pilot_declutter.py CTRL)
CTRL = ("a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [role=menuitem], [role=tab], "
        "[role=switch], [role=checkbox], [role=radio], [role=slider], [role=application], [tabindex]:not([tabindex='-1'])")
BL_CTRLS_JS = '''ctrl => [...document.querySelectorAll('[data-p-zone="bl"]')].flatMap(z => [...z.querySelectorAll(ctrl)])
  .filter(e => e.id !== 'joy' && !e.closest('[aria-hidden="true"]') && getComputedStyle(e).display !== 'none' && e.getClientRects().length).map(e => e.id)'''


# ------------------------------------------------------------------ layout and accessibility
@pytest.mark.parametrize('variant,w,h', [('integrated', 390, 844), ('integrated', 375, 667), ('integrated', 430, 932), ('dropin', 390, 844)])
def test_phone_layout_two_thumbs_targets_zone(scratch, browser, variant, w, h):
    ctx, pg, errs = _open(browser, scratch[variant]['url'], w, h)
    try:
        r = pg.evaluate('''(() => {
          const box = s => { const e = document.querySelector(s); if (!e || !e.getClientRects().length) return null; const r = e.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height}; };
          const vis = e => !!e && getComputedStyle(e).display !== 'none' && e.getClientRects().length > 0;
          const top = s => { const b = box(s); const e = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); return !!e && !!e.closest('#p-bl'); };
          const parts = ['#joy .p-stick-disc', '#joy-rail', '#p-fast', '#p-stick-fwd', '#p-stick-back'];
          return {bl: box('#p-bl'), right: box('#p-stick-r'), joy: box('#joy'), parts: Object.fromEntries(parts.map(s => [s, box(s)])),
            card: box('#card'), credit: box('#credit'), dock: box('#p-sheet-dock'), tabs: vis(document.getElementById('p-tabs')) ? box('#p-tabs') : null,
            ticker: box('#p-ticker-edge'), keys: box('#keys'),
            zone: document.getElementById('p-bl').getAttribute('data-p-zone'), nJoy: document.querySelectorAll('#joy').length,
            fastIn: !!document.querySelector('#p-bl #p-fast'), nFast: document.querySelectorAll('#p-fast').length,
            holdVisible: [...document.querySelectorAll('[data-hold]')].filter(vis).length, holdPresent: document.querySelectorAll('[data-hold]').length,
            onTop: parts.filter(s => !top(s)), mode: PILOT.stick.mode(), hook: typeof PILOT.stickInput, railHidden: document.getElementById('joy-rail').closest('[aria-hidden="true"]') !== null};
        })()''')
        for k, b in r['parts'].items():
            assert b and b['width'] >= 44 and b['height'] >= 44, (k, b)
        assert min(r['joy']['width'], r['joy']['height']) >= 96, r['joy']
        s, rt = r['bl'], r['right']
        for b in (s, rt):
            assert b['x'] >= 0 and b['y'] >= 0 and b['x'] + b['width'] <= w and b['y'] + b['height'] <= h, b
        assert s['x'] + s['width'] <= w * 0.4, 'disc lower left'
        assert rt['x'] >= w * 0.6, 'climb rail and buttons lower right (right thumb)'
        assert rt['x'] - (s['x'] + s['width']) >= 100, 'the middle of the view stays clear'
        assert s['y'] > h * 0.55 and rt['y'] > h * 0.55, 'both low on the screen'
        assert r['zone'] == 'bl' and r['nJoy'] == 1 and r['nFast'] == 1 and r['fastIn'], r
        assert not r['railHidden'], 'the rail is visible to the gate (feature "climb rail")'
        assert r['holdVisible'] == 0, 'old hold buttons are gone'
        assert r['onTop'] == [], f'stick parts covered: {r["onTop"]}'
        for k in ('card', 'credit', 'tabs', 'dock', 'ticker', 'keys'):
            if r[k] and r[k]['height'] > 0:
                assert not _overlap(s, r[k]) and not _overlap(rt, r[k]), (k, s, rt, r[k])
        bl = pg.evaluate(BL_CTRLS_JS, CTRL)
        assert len(bl) <= 3, f'bottom-left zone budget is 3 controls besides #joy: {bl}'
        assert r['holdPresent'] == 0 and r['mode'] == 'hook'
        assert r['hook'] == 'function' or variant == 'dropin'   # UI v2: the core already carries the hook, so the drop-in sees it too
        SHOTS.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(SHOTS / f'stick-{w}-{variant}.png'))
        assert not errs, errs
    finally:
        ctx.close()


def test_see_through_at_rest_brighter_only_while_touched(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        st = lambda s: pg.evaluate(STYLE_JS, s)
        for sel in ('#p-bl', '#joy', DISC, RAIL, FAST, FWD, BACK, '#rail-knob', '#knob'):
            v = st(sel)
            assert _alpha(v['bg']) <= 0.1, f'{sel}: no fill at rest ({v["bg"]})'
            assert v['op'] == 1, 'colours, not opacity (opacity would hide it from assistive checks)'
        for sel in (DISC, FAST, FWD, BACK):
            v = st(sel)
            assert v['bw'] <= 1.5 and _alpha(v['bc']) <= 0.5, f'{sel}: thin faint ring at rest ({v})'
        k0, d0 = st('#knob'), st(DISC)
        assert _alpha(k0['bc']) <= 0.6
        cx, cy, b = _centre(pg, DISC)
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx + 10, cy, steps=2); pg.wait_for_timeout(250)
        k1, d1 = st('#knob'), st(DISC)
        pg.mouse.up(); pg.wait_for_timeout(300)
        k2, d2 = st('#knob'), st(DISC)
        assert _alpha(k1['bg']) > _alpha(k0['bg']) + 0.1 and d1['bc'] != d0['bc'], ('brighter while touched', k0, k1, d0, d1)
        assert k2['bg'] == k0['bg'] and d2['bc'] == d0['bc'], 'back to faint after release'
        assert not errs, errs
    finally:
        ctx.close()


def test_pixels_behind_the_stick_barely_change(scratch, browser):
    from PIL import Image, ImageChops
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        pg.evaluate('PILOT._timeScale = 0.1'); pg.wait_for_timeout(300)
        b = pg.locator('#joy').bounding_box()
        clip = {'x': b['x'], 'y': b['y'], 'width': b['width'], 'height': b['height']}
        shot = lambda: Image.open(io.BytesIO(pg.screenshot(clip=clip))).convert('L')
        hide = lambda on: pg.evaluate(f"document.getElementById('p-bl').style.visibility = '{'hidden' if on else ''}'")
        hide(True); pg.wait_for_timeout(120); a1 = shot(); pg.wait_for_timeout(120); a2 = shot()
        hide(False); pg.wait_for_timeout(120); s = shot()
        noise = sum(1 for p in ImageChops.difference(a1, a2).get_flattened_data() if p > 48)
        diff = sum(1 for p in ImageChops.difference(a1, s).get_flattened_data() if p > 48) - noise
        n = a1.width * a1.height
        assert diff / n < 0.12, f'the stick covers {diff / n:.0%} of its box with strong marks; it must stay see-through'
        assert diff / n > 0.004, 'but it must still be visible'
        assert not errs, errs
    finally:
        ctx.close()


def test_aria_names_and_keyshortcuts(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        r = pg.evaluate('''[...document.querySelectorAll('#joy, #p-fast, #p-stick-fwd, #p-stick-back')].map(e =>
          ({id: e.id, label: e.getAttribute('aria-label'), keys: e.getAttribute('aria-keyshortcuts'), focus: e.tabIndex >= 0}))''')
        assert len(r) == 4 and all(x['label'] and x['keys'] and x['focus'] for x in r), r
        assert pg.evaluate("document.getElementById('joy').getAttribute('role')") == 'application'
        help_ = pg.evaluate("(() => { const h = document.getElementById(document.getElementById('joy').getAttribute('aria-describedby')); return [h.hidden, h.textContent]; })()")
        assert help_[0] is True and help_[1].startswith('Disc:')
        own_text = pg.evaluate('''[...document.querySelectorAll('#p-bl *')].filter(e => !e.hidden && getComputedStyle(e).display !== 'none' &&
          [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())).map(e => e.id || e.className)''')
        assert own_text == [], f'visible labels are CSS text with a halo, not text on a plate: {own_text}'
    finally:
        ctx.close()


def test_focus_order_and_two_tone_ring(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        pg.focus('#joy')
        order = ['joy']
        for _ in range(3):
            pg.keyboard.press('Tab'); order.append(pg.evaluate('document.activeElement.id'))
        assert order == ['joy', 'p-stick-fwd', 'p-fast', 'p-stick-back'], order
        pg.keyboard.press('Shift+Tab'); pg.keyboard.press('Shift+Tab')
        ring = pg.evaluate('''(() => { const s = getComputedStyle(document.activeElement); return [s.outlineStyle, parseFloat(s.outlineWidth), s.outlineColor, s.boxShadow]; })()''')
        assert ring[0] != 'none' and ring[1] >= 2 and ring[2] == 'rgb(255, 255, 255)' and ('rgba(0, 0, 0, 0.9)' in ring[3] or 'rgb(0, 0, 0)' in ring[3]), ring   # legibility lane: opaque black outer ring
        assert not errs, errs
    finally:
        ctx.close()


# ------------------------------------------------------------------ flight through the core
@pytest.mark.parametrize('variant', VARIANTS)
def test_turn_left_and_right(scratch, browser, variant):
    ctx, pg, errs = _open(browser, scratch[variant]['url'])
    try:
        h0 = _cam(pg)['hdg']; ax = _hold(pg, DISC, 0.95, 0, 900); h1 = _cam(pg)['hdg']
        assert ax['yaw'] > 0.8 and abs(ax['thr']) < 0.05, ax
        assert _dh(h0, h1) > 15, (h0, h1)
        assert pg.evaluate('PILOT.stick.axes().yaw') == 0
        assert pg.evaluate("document.getElementById('knob').style.transform") == ''
        pg.wait_for_timeout(150); h2 = _cam(pg)['hdg']
        assert abs(_dh(h1, h2)) < 3, 'turning stops when released'
        _hold(pg, DISC, -0.95, 0, 900); h3 = _cam(pg)['hdg']
        assert _dh(h2, h3) < -15, (h2, h3)
        assert _cam(pg)['speed'] < 1, 'turning on the spot in a hover stays a hover (RELAY-1812)'
        assert not errs, errs
    finally:
        ctx.close()


@pytest.mark.parametrize('variant', INT)
def test_speed_up_analogue_and_release_settles_to_a_hover(scratch, browser, variant):
    ctx, pg, errs = _open(browser, scratch[variant]['url'])
    try:
        assert _cam(pg)['speed'] < 1
        p0 = _cam(pg)['pitch'] if 'pitch' in _cam(pg) else None
        ax = _hold(pg, DISC, 0, -0.5, 1200); v_half = _cam(pg)['speed']
        assert 0.2 < ax['thr'] < 0.7, ax
        pg.evaluate('PILOT.stop()'); pg.wait_for_timeout(100)
        ax = _hold(pg, DISC, 0, -0.98, 1200); v_full = _cam(pg)['speed']
        assert ax['thr'] > 0.9, ax
        assert v_full > 18 and v_half < v_full * 0.8, (v_half, v_full)
        if p0 is not None:
            assert abs(_cam(pg)['pitch'] - p0) < 2, 'the stick no longer pitches the view'
        pg.wait_for_timeout(3400); c = _cam(pg)
        assert c['speed'] < 1, f'let go = hover (addendum 9): {c["speed"]} m/s 3.4 s after release'
        _hold(pg, DISC, 0, -0.98, 1000)
        _hold(pg, DISC, 0, 0.98, 1500); v_slow = _cam(pg)['speed']
        assert v_slow < 1, v_slow
        top = pg.evaluate('PILOT.law.cap(PILOT.camLL().agl, false)')
        assert v_full <= top + 1, 'the stick never passes the top speed for this height (PILOT.law, lane N1)'
        assert not errs, errs
    finally:
        ctx.close()


@pytest.mark.parametrize('variant', INT)
def test_rail_climbs_and_descends(scratch, browser, variant):
    ctx, pg, errs = _open(browser, scratch[variant]['url'])
    try:
        a0 = _cam(pg)['alt']; ax = _hold(pg, RAIL, 0, -0.95, 900); a1 = _cam(pg)['alt']
        assert ax['lift'] > 0.8 and ax['yaw'] == 0 and ax['thr'] == 0, ax
        assert a1 - a0 > 30, (a0, a1)
        assert pg.evaluate("document.getElementById('rail-knob').style.transform") == ''
        pg.wait_for_timeout(200); a2 = _cam(pg)['alt']
        assert abs(a2 - a1) < 8, 'height holds when released'
        assert _cam(pg)['speed'] < 1, 'the rail alone keeps the hover: speed 0 (owner recording 5, RELAY-1812)'
        _hold(pg, RAIL, 0, 0.95, 700); a3 = _cam(pg)['alt']
        assert a2 - a3 > 30, (a2, a3)
        assert not errs, errs
    finally:
        ctx.close()


@pytest.mark.parametrize('variant', INT)
def test_forward_and_back_buttons_hold_to_move(scratch, browser, variant):
    ctx, pg, errs = _open(browser, scratch[variant]['url'])
    try:
        ax = _hold(pg, FWD, 0, 0, 1200); v1 = _cam(pg)['speed']
        assert ax['thr'] == 1 and ax['yaw'] == 0, ax
        assert v1 > 18, v1
        assert pg.evaluate('PILOT.stick.axes().thr') == 0
        pg.wait_for_timeout(150); v2 = _cam(pg)['speed']
        assert v2 > v1 * 0.8, 'a short coast first, never a sudden stop'
        pg.wait_for_timeout(3300)
        assert _cam(pg)['speed'] < 1, 'then it settles into a hover, like the stick'
        _hold(pg, FWD, 0, 0, 1200); v2 = _cam(pg)['speed']
        ax = _hold(pg, BACK, 0, 0, 2500); v3 = _cam(pg)['speed']
        assert ax['thr'] == -1, ax
        assert v3 < 2, f'holding back slows to a stop ({v2} -> {v3}); the core never flies backwards'
        assert pg.evaluate('PILOT.camLL().speed') >= 0
        assert not errs, errs
    finally:
        ctx.close()


def test_buttons_are_optional_and_remembered(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        assert pg.evaluate('PILOT.stick.buttons()') is True
        w_on = pg.locator('#p-stick-r').bounding_box()
        assert pg.evaluate('PILOT.stick.buttons(false)') is False
        assert not pg.locator(FWD).is_visible() and not pg.locator(BACK).is_visible() and pg.locator(FAST).is_visible()
        assert len(pg.evaluate(BL_CTRLS_JS, CTRL)) == 1
        pg.close()
        _, pg, errs2 = _open(browser, scratch['integrated']['url'], ctx=ctx)
        assert pg.evaluate('PILOT.stick.buttons()') is False, 'remembered (localStorage p-stick-fb)'
        assert pg.locator('#p-stick-r').bounding_box()['height'] < w_on['height']
        pg.evaluate('PILOT.stick.buttons(true)')
        assert pg.locator(FWD).is_visible() and pg.locator(BACK).is_visible()
        assert not errs and not errs2, errs + errs2
    finally:
        ctx.close()


def test_two_thumbs_turn_and_climb_together(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        px, py, pb = _centre(pg, DISC); rx, ry, rb = _centre(pg, RAIL)
        cdp = ctx.new_cdp_session(pg)
        c0 = _cam(pg)
        pts = [{'x': px, 'y': py, 'id': 1}, {'x': rx, 'y': ry, 'id': 2}]
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': pts})
        pts = [{'x': px + pb['width'] * 0.45, 'y': py, 'id': 1}, {'x': rx, 'y': ry - rb['height'] * 0.45, 'id': 2}]
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': pts})   # floating origin: deflection = drag
        pg.wait_for_timeout(900)
        ax = pg.evaluate('PILOT.stick.axes()')
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        pg.wait_for_timeout(100)
        c1 = _cam(pg)
        assert ax['yaw'] > 0.6 and ax['lift'] > 0.6, ax
        assert _dh(c0['hdg'], c1['hdg']) > 10 and c1['alt'] - c0['alt'] > 20, (c0, c1)
        assert pg.evaluate('PILOT.stick.axes()') == {'yaw': 0, 'thr': 0, 'lift': 0}
        assert not errs, errs
    finally:
        ctx.close()


def test_left_thumb_turns_while_right_thumb_speeds_up(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        px, py, pb = _centre(pg, DISC); fx, fy, fb = _centre(pg, FWD)
        cdp = ctx.new_cdp_session(pg)
        c0 = _cam(pg)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': px, 'y': py, 'id': 1}, {'x': fx, 'y': fy, 'id': 2}]})
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': px - pb['width'] * 0.45, 'y': py, 'id': 1}, {'x': fx, 'y': fy, 'id': 2}]})
        pg.wait_for_timeout(1000)
        ax = pg.evaluate('PILOT.stick.axes()')
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        pg.wait_for_timeout(100)
        c1 = _cam(pg)
        assert ax['yaw'] < -0.6 and ax['thr'] == 1, ax
        assert _dh(c0['hdg'], c1['hdg']) < -10 and c1['speed'] > 15, (c0, c1)
        assert not errs, errs
    finally:
        ctx.close()


@pytest.mark.parametrize('variant', INT)
def test_stick_takes_over_from_a_flight(scratch, browser, variant):
    ctx, pg, errs = _open(browser, scratch[variant]['url'])
    try:
        for sel in (DISC, FWD):
            pg.evaluate('(() => { const c = PILOT.camLL(); PILOT.flyTo(c.lat + 0.4, c.lon).catch(() => {}); })()')
            pg.wait_for_timeout(200)
            assert pg.evaluate('PILOT.debug().flight') is not None
            _hold(pg, sel, 0.3 if sel == DISC else 0, 0, 150)
            assert pg.evaluate('PILOT.debug().flight') is None, sel
        assert not errs, errs
    finally:
        ctx.close()


# ------------------------------------------------------------------ FAST
FAST_ST = "(() => { const b = document.getElementById('p-fast'); return [PILOT.fast(), PILOT.boost(), b.getAttribute('data-label'), b.getAttribute('aria-pressed'), b.textContent]; })()"
NOTE_JS = "(() => { const n = document.getElementById('note'); return n.hidden ? '' : n.textContent; })()"


@pytest.mark.parametrize('variant', INT)
def test_fast_is_held_never_switched_on(scratch, browser, variant):
    """Owner addendum 19 (lane N1): FAST is hold to boost. A tap latches nothing and flies nothing; F holds too."""
    ctx, pg, errs = _open(browser, scratch[variant]['url'])
    try:
        st = lambda: pg.evaluate(FAST_ST)
        rest = [0, False, 'FAST', 'false', '']
        assert st() == rest
        pg.click(FAST); pg.wait_for_timeout(60)
        assert st() == rest, 'a tap latches nothing: no level, no boost'
        assert 'FAST is held' in pg.evaluate(NOTE_JS), 'a press that moved nothing gets one line of help'
        cx, cy, _ = _centre(pg, FAST)
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.wait_for_timeout(700)
        assert st() == [0, True, 'FAST', 'true', ''], 'held: boost on, lit, still no level'
        assert pg.evaluate('PILOT.cam.speed') == 0, 'FAST alone flies nothing'
        pg.mouse.up(); pg.wait_for_timeout(60)
        assert st() == rest, 'let go: off'
        pg.keyboard.down('f'); pg.wait_for_timeout(80)
        assert st() == [0, True, 'FAST', 'true', ''], 'the F key holds too'
        pg.keyboard.up('f'); pg.wait_for_timeout(60)
        assert st() == rest
        pg.keyboard.press('f'); pg.keyboard.press('f'); pg.wait_for_timeout(60)
        assert st() == rest, 'F never steps a level'
        assert pg.evaluate('PILOT.cam.speed') == 0
        assert not errs, errs
    finally:
        ctx.close()


@pytest.mark.parametrize('variant', INT)
def test_fast_held_boosts_the_stick_and_lets_go(scratch, browser, variant):
    """The stick held fully forward flies at the top speed for this height; with FAST held (here the F key, so the
    mouse can keep the disc) it is faster, never over the law's FAST speed; FAST let go, the plain speed again; the
    stick let go, a hover. No level, and the height never moves by itself."""
    ctx, pg, errs = _open(browser, scratch[variant]['url'])
    try:
        z0 = pg.evaluate('PILOT.cam.z')
        plain, fast = pg.evaluate('[PILOT.law.cap(PILOT.camLL().agl, false), PILOT.law.cap(PILOT.camLL().agl, true)]')
        assert fast > plain * 1.3, (plain, fast)
        cx, cy, b = _centre(pg, DISC)
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx, cy - b['height'] * 0.49, steps=4)
        pg.wait_for_timeout(1600); v1 = pg.evaluate('PILOT.cam.speed')
        assert abs(v1 - plain) <= 0.03 * plain, (v1, plain)
        pg.keyboard.down('f'); pg.wait_for_timeout(1600); v2 = pg.evaluate('PILOT.cam.speed')
        assert plain * 1.3 < v2 <= fast + 1, (v2, plain, fast)
        assert pg.evaluate(FAST_ST)[:2] == [0, True]
        pg.keyboard.up('f'); pg.wait_for_timeout(1300); v3 = pg.evaluate('PILOT.cam.speed')
        assert abs(v3 - plain) <= 0.03 * plain, 'FAST let go: the plain top speed again'
        pg.mouse.up(); pg.wait_for_timeout(1600)
        assert pg.evaluate('PILOT.cam.speed') < 1, 'the stick let go: a hover'
        assert pg.evaluate(FAST_ST)[:2] == [0, False]
        assert abs(pg.evaluate('PILOT.cam.z') - z0) <= 1.0, 'the height never moved by itself'
        assert 'FAST is held' not in pg.evaluate(NOTE_JS), 'no help line when FAST did its job'
        assert not errs, errs
    finally:
        ctx.close()


# ------------------------------------------------------------------ hint, motion, keyboard
def test_hint_shows_once_on_first_use_never_at_rest(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'], hint_seen=False)
    try:
        pg.wait_for_timeout(1500)
        note = lambda: pg.evaluate("(() => { const n = document.getElementById('note'); return n.hidden ? '' : n.textContent; })()")
        assert 'Flight stick' not in note(), 'nothing extra at rest'
        _hold(pg, RAIL, 0, -0.3, 100)
        t = note()
        assert 'Flight stick' in t and 'climb' in t and 'FAST' in t, t
        nb = pg.locator('#note').bounding_box()
        for sel in ('#p-bl', '#p-stick-r'):
            assert not _overlap(nb, pg.locator(sel).bounding_box()), f'the hint must not cover the controls ({sel})'
        SHOTS.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(SHOTS / 'stick-390-hint.png'))
        assert pg.evaluate("localStorage.getItem('p-stick-hint')") == '1'
        pg.close()
        _, pg, errs2 = _open(browser, scratch['integrated']['url'], ctx=ctx)
        _hold(pg, DISC, 0.3, 0, 100)
        assert 'Flight stick' not in note(), 'one time only'
        assert not errs and not errs2, errs + errs2
    finally:
        ctx.close()


def test_reduced_motion_is_safe(scratch, browser):
    q = "getComputedStyle(document.getElementById('knob')).transitionDuration"
    ctx, pg, _ = _open(browser, scratch['integrated']['url'])
    try:
        assert pg.evaluate(q) != '0s'
        assert pg.evaluate('PILOT.stick.reduced') is False
    finally:
        ctx.close()
    ctx, pg, errs = _open(browser, scratch['integrated']['url'], reduced=True)
    try:
        assert pg.evaluate(q) == '0s'
        for sel in ('#rail-knob', DISC, FAST, FWD):
            assert pg.evaluate(f"getComputedStyle(document.querySelector('{sel}')).transitionDuration") == '0s', sel
        assert pg.evaluate('PILOT.stick.reduced') is True
        ax = _hold(pg, RAIL, 0, -0.98, 300)
        assert 0.5 < ax['lift'] <= 0.6 + 1e-9, f'climb and descend capped under reduced motion: {ax}'
        cx, cy, b = _centre(pg, DISC)
        pg.keyboard.down('f')
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx, cy - b['height'] * 0.49, steps=4)
        pg.wait_for_timeout(1600)
        lv = pg.evaluate('[PILOT.fast(), PILOT.cam.speed, PILOT.law.cap(PILOT.camLL().agl, false), PILOT.law.REDUCED_K]')
        pg.mouse.up(); pg.keyboard.up('f')
        assert lv[0] == 0 and abs(lv[1] - lv[2] * lv[3]) <= 0.03 * lv[2], f'reduced motion: six tenths of the top speed, FAST adds nothing: {lv}'
        run = pg.evaluate("document.getAnimations().filter(a => a.playState === 'running' && a.effect && a.effect.target && a.effect.target.closest && a.effect.target.closest('#p-bl')).length")
        assert run == 0
        assert not errs, errs
    finally:
        ctx.close()


@pytest.mark.parametrize('variant', INT)
def test_desktop_keyboard_unchanged_and_layout(scratch, browser, variant):
    ctx, pg, errs = _open(browser, scratch[variant]['url'], w=1366, h=768)
    try:
        c0 = _cam(pg)
        pg.keyboard.down('w'); pg.keyboard.down('d'); pg.wait_for_timeout(700); pg.keyboard.up('w'); pg.keyboard.up('d')
        c1 = _cam(pg)
        assert c1['speed'] > 10 and _dh(c0['hdg'], c1['hdg']) > 10, (c0, c1)
        pg.keyboard.down('e'); pg.wait_for_timeout(500); pg.keyboard.up('e')
        assert _cam(pg)['alt'] > c1['alt'] + 20
        pg.keyboard.down('f'); assert pg.get_attribute(FAST, 'aria-pressed') == 'true', 'F holds FAST'
        pg.keyboard.up('f'); assert pg.get_attribute(FAST, 'aria-pressed') == 'false' and pg.get_attribute(FAST, 'data-label') == 'FAST'
        boxes = pg.evaluate('''(() => { const b = s => { const e = document.querySelector(s); if (!e || !e.getClientRects().length) return null; const r = e.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height}; };
          return {bl: b('#p-bl'), joy: b('#joy'), card: b('#card'), keys: b('#keys'), credit: b('#credit'), pad: b('#pad')}; })()''')
        s = boxes['bl']
        assert s['x'] < 100 and s['y'] + s['height'] <= 768, 'lower left on wide screens too'
        assert min(boxes['joy']['width'], boxes['joy']['height']) >= 96
        for k in ('card', 'keys', 'credit', 'pad'):
            if boxes[k] and boxes[k]['height'] > 0:
                assert not _overlap(s, boxes[k]), (k, s, boxes[k])
        rt = pg.locator('#p-stick-r').bounding_box()
        assert rt['x'] > 683, 'right thumb cluster on the right'
        cat = pg.locator('#p-sheet-dock button').filter(visible=True)
        if cat.count():
            cat.first.click(); pg.wait_for_timeout(300)
            sh = pg.evaluate("(() => { const e = document.getElementById('p-sheet'); if (!e || !e.getClientRects().length || getComputedStyle(e).display === 'none') return null; const r = e.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height}; })()")
            if sh:
                rt2 = pg.locator('#p-stick-r').bounding_box()
                assert not _overlap(rt2, sh), ('an open side sheet never covers the right thumb', rt2, sh)
                vis = pg.evaluate("(() => { const b = document.getElementById('p-stick-fwd').getBoundingClientRect(); const e = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); return !!e && !!e.closest('#p-bl'); })()")
                assert vis
            SHOTS.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(SHOTS / 'stick-1366-sheet.png'))
            pg.keyboard.press('Escape')
        SHOTS.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(SHOTS / f'stick-1366-{variant}.png'))
        assert not errs, errs
    finally:
        ctx.close()


def test_open_sheet_hides_stick_on_phone(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        for cls in ('p-panel-open', 'p-sheet-open'):
            pg.evaluate(f"document.body.classList.add('{cls}')")
            assert pg.evaluate("getComputedStyle(document.getElementById('p-bl')).display") == 'none', cls
            pg.evaluate(f"document.body.classList.remove('{cls}')")
        assert pg.evaluate("getComputedStyle(document.getElementById('p-bl')).display") != 'none'
    finally:
        ctx.close()


def test_sits_above_a_docked_bottom_row(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        pg.evaluate('''(() => { const n = document.createElement('nav'); n.id = 'p-cats'; n.setAttribute('data-p-dock', '');
          n.style.cssText = 'position:fixed;left:0;right:0;bottom:40px;height:52px;z-index:7'; document.body.appendChild(n); PILOT.stick.place(); })()''')
        bl, cats = pg.locator('#p-bl').bounding_box(), pg.locator('#p-cats').bounding_box()
        assert bl['y'] + bl['height'] <= cats['y'] - 6, (bl, cats)
        pg.evaluate("document.getElementById('p-cats').remove(); PILOT.stick.place()")
        assert pg.locator('#p-bl').bounding_box()['y'] >= bl['y']
        assert not errs, errs
    finally:
        ctx.close()


# ------------------------------------------------------------------ static rules
def test_module_is_haptic_free_and_self_contained():
    js = (MOD / 'pilot-stick.js').read_text()
    assert 'vibrate' not in js.replace('No vibration', ''), 'no haptics'
    assert 'fetch(' not in js and 'innerHTML' not in js
    assert 'FASTV' not in js, 'drives the core, never its internals'
    # WP28 feel: the only camera writes are the settle speed, centimetre height nudges and the pitch bound
    assert not re.search(r'cam\.(yaw|x|y)\s*[-+*/]?=(?!=)', js), 'never moves or turns the camera itself'
    assert 'Ventus Ltd additionally licenses this material under Apache-2.0' in js, 'vendored dipAt notice'
    css = (MOD / 'pilot-stick.css').read_text()
    assert 'prefers-reduced-motion' in css and 'safe-area-inset-bottom' in css
    assert not re.search(r'@keyframes|animation\s*:(?!\s*none)', css), 'no animations'


def test_theme_static_suite_passes_on_integrated_copy(scratch):
    theme = scratch['integrated']['theme']
    r = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', str(theme / 'test_pilot_static.py')],
                       capture_output=True, text=True, cwd=str(theme))
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]


# ------------------------------------------------------------------ WP28: release = hover, flight feel (addenda 9 and 11)
# Records every frame in the page: time, speed, height, the stick's raw throttle and the feel state.
REC_JS = '''() => { window.__rec = []; if (window.__recOff) window.__recOff();
  window.__recOff = PILOT.onFrame(() => { const c = PILOT.camLL(), f = PILOT.feel.state();
    __rec.push({t: performance.now(), v: PILOT.cam.speed, z: PILOT.cam.z, agl: c.agl, pitch: PILOT.cam.pitch, thr: PILOT.stick.axes().thr,
      roll: f.roll, nose: f.nose, heave: f.heave, rush: f.rush, drift: f.drift, k: f.k, q: f.q, tf: f.transform, settling: f.settling}); }); }'''


def _rec(pg):
    return pg.evaluate('window.__rec.slice()')


def _hover_after(rec, t0):
    """Seconds from t0 (ms) to the first frame under 1 m/s, and the speed at t0."""
    after = [r for r in rec if r['t'] >= t0]
    v0 = after[0]['v']
    hit = next((r for r in after if r['v'] < 1), None)
    return ((hit['t'] - t0) / 1000 if hit else None), v0, after


def test_release_settles_to_a_hover_in_stated_time_height_held(scratch, browser):
    """Flight test F01: 77 m/s was still held 2.5 s after release. Now: a short coast, then a smooth settle, under 1 m/s
    within COAST_S + settleSeconds(v) (1.03 s from 77 m/s; never more than 1.3 s), height held."""
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        lim = pg.evaluate('PILOT.feel.LIMITS')
        assert abs(lim['RELEASE_MAX_S'] - 1.3) < 1e-9, lim
        cx, cy, b = _centre(pg, DISC)
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx, cy - b['height'] * 0.49, steps=4)
        pg.wait_for_function('PILOT.cam.speed >= 77', timeout=15000)
        pg.evaluate(REC_JS)
        pg.mouse.up()
        pg.wait_for_timeout(2400)
        rec = _rec(pg)
        t0 = next(r['t'] for r in rec if r['thr'] == 0)
        th, v0, after = _hover_after(rec, t0)
        bound = pg.evaluate(f'PILOT.feel.COAST_S + PILOT.feel.settleSeconds({v0})')
        assert 77 <= v0 <= pg.evaluate('PILOT.law.cap(PILOT.camLL().agl, false)') + 1, v0
        assert th is not None and th <= bound + 0.12, f'under 1 m/s after {th} s (stated {bound:.2f} s from {v0:.0f} m/s)'
        assert bound <= 1.3, bound
        v02 = next(r['v'] for r in after if r['t'] >= t0 + 180)
        assert v02 >= 0.9 * v0, f'a short coast first, not a sudden stop ({v0} -> {v02})'
        win = [r for r in after]
        dec = max((win[i]['v'] - win[j]['v']) / ((win[j]['t'] - win[i]['t']) / 1000)
                  for i in range(len(win)) for j in range(i + 1, len(win)) if win[j]['t'] - win[i]['t'] >= 100 and win[j]['t'] - win[i]['t'] < 140)
        assert dec <= 1.15 * v0 * 3.1416 / (2 * (bound - 0.1)), f'eased out on the half-cosine, no slam: peak deceleration {dec:.0f} m/s2'
        z0 = after[0]['z']
        assert max(abs(r['z'] - z0) for r in after) <= 1.0, 'height held through the settle'
        assert all(r['v'] < 1 for r in after if r['t'] > t0 + th * 1000), 'and it stays in the hover'
        assert pg.evaluate('PILOT.feel.state().last.why') == 'hover'
        assert not errs, errs
    finally:
        ctx.close()


def test_two_thumbs_fast_and_stick_let_go_together_hover(scratch, browser):
    """Flight test F01: FAST off left 216 km/h. Now FAST is held with the right thumb while the left pushes the disc;
    both let go at once: a hover within the stated time, FAST off, and the height held throughout (lane N1: no speed
    the stick or FAST can reach lifts the aircraft)."""
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        px, py, pb = _centre(pg, DISC); fx, fy, _ = _centre(pg, FAST)
        plain = pg.evaluate('PILOT.law.cap(PILOT.camLL().agl, false)')
        cdp = ctx.new_cdp_session(pg)
        pg.evaluate(REC_JS)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': px, 'y': py, 'id': 1}, {'x': fx, 'y': fy, 'id': 2}]})
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': px, 'y': py - pb['height'] * 0.45, 'id': 1}, {'x': fx, 'y': fy, 'id': 2}]})
        pg.wait_for_timeout(1800)
        held = pg.evaluate('[PILOT.fast(), PILOT.boost(), PILOT.cam.speed]')
        assert held[0] == 0 and held[1] is True and held[2] > plain * 1.3, ('FAST held with the stick: faster than the plain top speed, no level', held, plain)
        t0 = pg.evaluate('performance.now()')
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        pg.wait_for_timeout(2400)
        rec = _rec(pg)
        th, v0, after = _hover_after(rec, t0)
        assert th is not None and th <= 1.3 + 0.15, f'both let go: under 1 m/s after {th} s from {v0:.0f} m/s'
        assert pg.evaluate('[PILOT.fast(), PILOT.boost()]') == [0, False]
        assert max(r['z'] for r in rec) - min(r['z'] for r in rec) <= 1.0, 'height held from the push to the hover'
        assert not errs, errs
    finally:
        ctx.close()


def test_floating_origin_first_touch_never_jumps(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        cx, cy, b = _centre(pg, DISC)
        pg.mouse.move(cx + 18, cy); pg.mouse.down(); pg.wait_for_timeout(60)
        a = pg.evaluate('[PILOT.stick.axes(), PILOT.stick.sent()]')
        assert a[0]['yaw'] == 0 and a[0]['thr'] == 0 and a[1]['yaw'] == 0 and a[1]['thr'] == 0, a
        pg.mouse.move(cx + 18 + 25, cy, steps=3); pg.wait_for_timeout(250)
        a = pg.evaluate('[PILOT.stick.axes(), PILOT.stick.sent()]')
        pg.mouse.up()
        assert a[0]['yaw'] > 0.2 and abs(a[0]['thr']) < 0.05 and a[1]['yaw'] > 0, a
        rx, ry, rb = _centre(pg, RAIL)
        pg.mouse.move(rx, ry - 18); pg.mouse.down(); pg.wait_for_timeout(60)
        assert pg.evaluate('PILOT.stick.axes().lift') == 0
        pg.mouse.move(rx, ry - 18 - 25, steps=3); pg.wait_for_timeout(100)
        assert pg.evaluate('PILOT.stick.axes().lift') > 0.2
        pg.mouse.up()
        assert not errs, errs
    finally:
        ctx.close()


def test_forward_and_brake_glyphs_do_not_read_as_climb(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        g = pg.evaluate('''['#p-stick-fwd', '#p-stick-back', '#joy-rail .p-stick-chev-up'].map(s => { const c = getComputedStyle(document.querySelector(s), s.includes('chev') ? null : '::before');
          return {clip: c.clipPath, tf: c.transform, w: parseFloat(c.width), h: parseFloat(c.height), bw: parseFloat(c.borderTopWidth) || 0, bg: c.backgroundColor}; })''')
        fwd, back, chev = g
        assert 'polygon' in fwd['clip'] and fwd['tf'] == 'none', f'forward is a filled arrowhead, not a rotated chevron: {fwd}'
        assert back['clip'] == 'none' and abs(back['w'] - back['h']) < 0.5 and back['tf'] == 'none', f'brake is a stop square: {back}'
        assert chev['tf'] != 'none' and chev['bw'] > 0, f'the rail keeps its thin chevrons: {chev}'
        assert pg.get_attribute(FWD, 'aria-label').startswith('Forward') and pg.get_attribute(BACK, 'aria-label').startswith('Brake')
        assert not errs, errs
    finally:
        ctx.close()


def test_pitch_is_bounded_at_level(scratch, browser):
    """Flight test F01 item 3: swiping up tilted into empty sky."""
    ctx, pg, errs = _open(browser, scratch['integrated']['url'])
    try:
        lim = pg.evaluate('PILOT.feel.LIMITS.PITCH_UP_MAX')
        pg.mouse.move(195, 560); pg.mouse.down()
        worst = -9
        for k in range(1, 9):
            pg.mouse.move(195, 560 - k * 40, steps=2)
            worst = max(worst, pg.evaluate('PILOT.cam.pitch'))
        pg.mouse.up()
        assert worst <= lim + 1e-9, f'pitch {worst} above level'
        pg.keyboard.down('ArrowUp'); pg.wait_for_timeout(1200); pg.keyboard.up('ArrowUp')
        assert pg.evaluate('PILOT.cam.pitch') <= lim + 1e-9
        assert not errs, errs
    finally:
        ctx.close()


def test_flight_feel_effects_exist_and_are_bounded(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'], feel=True)
    try:
        L = pg.evaluate('PILOT.feel.LIMITS')
        assert (L['ROLL_MAX_DEG'], L['PITCH_MAX_DEG'], L['HEAVE_MAX_PX'], L['VIG_MAX'], L['DRIFT_M'], L['DIP_MAX_M']) == (3, 2, 6, 0.3, 0.03, 0.06), L
        pg.evaluate('PILOT.budget && PILOT.budget.quality(0)')
        assert pg.evaluate('PILOT.feel.state().auto') is False
        # bank and nose-down: forward and right together, then release (braking lifts the nose)
        pg.evaluate(REC_JS)
        cx, cy, b = _centre(pg, DISC)
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx + b['width'] * 0.45, cy - b['height'] * 0.45, steps=4)
        pg.wait_for_timeout(2500)
        t_rel = pg.evaluate('performance.now()'); pg.mouse.up()
        pg.wait_for_timeout(4500)
        rec = [r for r in _rec(pg) if r['q'] <= 2]
        hold = [r for r in rec if r['t'] < t_rel]; brake = [r for r in rec if r['t'] >= t_rel]
        assert max(abs(r['roll']) for r in hold) > 0.5, 'banks into the turn'
        assert all(abs(r['roll']) <= 3 + 1e-6 for r in rec)
        assert min(r['nose'] for r in hold) < -0.2, 'nose dips while accelerating'
        assert max(r['nose'] for r in brake) > 0.2, 'nose lifts while braking'
        assert all(abs(r['nose']) <= 2 + 1e-6 for r in rec)
        assert any(r['tf'] for r in hold), 'the view (canvas) carries the motion'
        st = pg.evaluate('PILOT.feel.state()')
        assert st['transform'] == '' and pg.evaluate("document.getElementById('pv').style.transform") == '', f'level and still at a hover: {st}'
        # hover drift: a few centimetres at rest, net zero
        pg.evaluate(REC_JS); pg.wait_for_timeout(2500)
        rest = _rec(pg); rest = [r for r in rest if r['t'] >= rest[0]['t'] + 1600]
        d = [r['drift'] for r in rest]
        assert max(abs(x) for x in d) <= 0.03 + 1e-9 and max(abs(x) for x in d) > 0.003, d[:10]
        assert max(r['z'] for r in rest) - min(r['z'] for r in rest) <= 0.07
        # the vendored landing dip stays within 6 cm
        dips = pg.evaluate('[...Array(300).keys()].map(i => PILOT.feel.dipAt(i / 1000, 100))')
        assert min(dips) >= -0.06 - 1e-9 and pg.evaluate('PILOT.feel.dipAt(0.022, 4)') < -0.01
        # heave: a climb launch moves the view, bounded
        pg.evaluate(REC_JS)
        _hold(pg, RAIL, 0, -0.95, 700); pg.wait_for_timeout(600)
        hv = [r['heave'] for r in _rec(pg)]
        assert max(abs(x) for x in hv) > 1 and max(abs(x) for x in hv) <= 6 + 1e-6, max(hv)
        # ground rush: low and fast
        pg.evaluate('PILOT.stop(); PILOT.cam.z = PILOT.cam.z - PILOT.camLL().agl + 20; PILOT.setSpeed(100)')
        pg.wait_for_timeout(1800)
        st = pg.evaluate('PILOT.feel.state()')
        vig = pg.evaluate("(() => { const e = document.getElementById('p-feel-rush'); return [e.hidden, +e.style.opacity, getComputedStyle(e).pointerEvents]; })()")
        assert 0.1 < st['rush'] <= 0.3 + 1e-9, st
        assert vig[0] is False and 0 < vig[1] <= 0.3 and vig[2] == 'none', vig
        pg.evaluate('PILOT.stop()')
        assert not errs, errs
    finally:
        ctx.close()


def test_feel_is_off_under_reduced_motion_and_scaled_by_the_budget(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'], reduced=True, feel=True)
    try:
        pg.evaluate('PILOT.budget && PILOT.budget.quality(0)')
        pg.evaluate(REC_JS)
        cx, cy, b = _centre(pg, DISC)
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx + b['width'] * 0.45, cy - b['height'] * 0.45, steps=4)
        pg.wait_for_timeout(1500)
        t0 = pg.evaluate('performance.now()'); pg.mouse.up()
        pg.wait_for_timeout(1600)
        rec = _rec(pg)
        assert all(r['k'] == 0 and r['roll'] == 0 and r['nose'] == 0 and r['heave'] == 0 and r['rush'] == 0 and r['drift'] == 0 and r['tf'] == '' for r in rec), 'no feel under reduced motion'
        assert pg.evaluate("document.getElementById('p-feel-rush').hidden") is True
        th, v0, _ = _hover_after(rec, t0)
        assert th is not None and th <= 1.0 + 0.15, f'reduced motion: no coast, a short settle ({th} s from {v0} m/s)'
    finally:
        ctx.close()
    ctx, pg, errs2 = _open(browser, scratch['integrated']['url'], feel=True)
    try:
        for q, kk in ((3, 0), (2, 0.5)):
            pg.evaluate(f'PILOT.budget.quality({q})'); pg.evaluate(REC_JS)
            _hold(pg, DISC, 0.45, -0.45, 1500)
            rec = [r for r in _rec(pg) if r['q'] == q]
            assert rec and all(r['k'] == kk for r in rec), (q, rec[:2])
            assert all(abs(r['roll']) <= 3 * kk + 1e-6 and abs(r['nose']) <= 2 * kk + 1e-6 for r in rec), q
            if kk == 0:
                assert all(r['tf'] == '' for r in rec), 'off at the lowest phone budget step'
            pg.evaluate('PILOT.stop()'); pg.wait_for_timeout(300)
        assert not errs2, errs2
    finally:
        ctx.close()
    ctx, pg, errs3 = _open(browser, scratch['integrated']['url'])
    try:
        st = pg.evaluate('PILOT.feel.state()')
        assert st['auto'] is True and st['k'] == 0, 'automation without p-feel=1 sees no visual feel (like the opening)'
    finally:
        ctx.close()


def test_touch_to_fly_hand_over_hovers_with_a_cue(scratch, browser):
    """Flight test F01 item 2: after "touch to fly" a tap parked the view with no cue."""
    ctx, pg, errs = _open(browser, scratch['integrated']['url'], q='&opening=1', stop=False)
    try:
        if not pg.evaluate('PILOT.opening && PILOT.opening.state().on'):
            pytest.skip('opening not running in this build: ' + str(pg.evaluate('PILOT.opening && PILOT.opening.state()')))
        pg.evaluate(REC_JS)
        t0 = pg.evaluate('performance.now()')
        pg.touchscreen.tap(195, 420)
        pg.wait_for_timeout(150)
        cue = pg.evaluate("[document.getElementById('p-bl').classList.contains('p-stick-cue'), (() => { const n = document.getElementById('note'); return n.hidden ? '' : n.textContent; })()]")
        assert cue[0], 'the stick lights up'
        assert 'Hovering' in cue[1] or 'Flight stick' in cue[1], cue
        pg.wait_for_timeout(2300)
        th, v0, after = _hover_after(_rec(pg), t0)
        assert v0 > 15 and th is not None and 0.15 < th <= 2.0, f'coast then settle from the circling speed ({v0} m/s, {th} s)'
        pg.wait_for_timeout(500)
        assert pg.evaluate("document.getElementById('p-bl').classList.contains('p-stick-cue')") is False, 'the cue goes away'
        assert not errs, errs
    finally:
        ctx.close()


def test_manual_airspeed_selector_and_release(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated']['url'], auto=False)
    try:
        pg.locator('#b-hudx').click()
        assert pg.locator('#p-speedometer').is_visible()
        pg.locator('#p-speedometer summary').click()
        assert pg.locator('#p-speed-range').get_attribute('min') == '1000'
        assert pg.locator('#p-speed-range').get_attribute('max') == '20000'
        assert pg.evaluate('PILOT.law.manualKmh()') == 1000
        pg.locator('#p-speed-set').click()
        assert pg.evaluate('PILOT.law.manualKmh()') == 1000
        assert pg.evaluate('PILOT.cam.speed') < 1, 'selection does not fly the aircraft'
        pg.locator('#p-speed-range').fill('1500')
        assert pg.evaluate('PILOT.law.manualKmh()') == 1500
        assert pg.locator('#p-speed-selected').inner_text() == '1500 km/h'
        pg.locator('#b-hudx').click()
        pg.locator('#p-fast').click()
        assert pg.evaluate('PILOT.law.manualKmh()') == 1000
        pg.locator('#p-fast').click()
        assert pg.evaluate('PILOT.law.manualKmh()') == 20000
        assert pg.locator('#p-fast').get_attribute('aria-pressed') == 'true'
        pg.evaluate('PILOT.cam.z += 100; PILOT.stickInput({thr:1,yaw:0,lift:0,take:true})')
        pg.wait_for_function('PILOT.cam.speed * 3.6 >= 19999', timeout=10000)
        assert pg.evaluate('PILOT.cam.speed * 3.6') <= 20000.01
        pg.locator('#p-stick-back').click()
        pg.wait_for_function('PILOT.cam.speed < 1 && PILOT.law.manualKmh() === 1000', timeout=5000)
        assert pg.locator('#p-fast').get_attribute('aria-pressed') == 'false'
        pg.wait_for_function('PILOT.hovering() && PILOT.travelDetailReady()', timeout=8000)
        pg.locator('#b-hudx').click()
        if not pg.locator('#p-speed-auto').is_visible():
            pg.locator('#p-speedometer summary').click()
        pg.locator('#p-speed-auto').click()
        assert pg.evaluate('PILOT.law.manualKmh()') is None
        assert not errs, errs
    finally:
        ctx.close()
