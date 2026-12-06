"""Near-transparent top HUD for Drone View (UI2 lane HUD, GLASSHUD-17; for UI2-LEAD).

Checks the glass strip contract from /tmp/vk/ui2/BRIEF.md and /tmp/vk/declutter/HUD.md:
  * one slim 44 px strip (HDG / ALT / SPD over the compass tape), background alpha 10-20 %, light backdrop blur, safe-area-inset-top;
  * no SAT badge, no stacked status lines at rest; only alerts flash briefly (#hud-alert) and then hide;
  * tap (or I) expands the details: NEAREST, GROUND ("unknown" until terrain loads), POS, then the OS grid ref line;
    Esc and opening a panel collapse it on phones;
  * unknown is never zero: without terrain the height reads "ALT ~N m", never "N m AGL";
  * WCAG AA text contrast over bright AND dark imagery, measured on pixels: the canvas is swapped for a pure white or
    pure black backdrop, each HUD text is shot with and without its glyph colour, and every pixel that touches a glyph
    (up to 1 CSS px out) must reach 4.5:1 against the glyph colour. This is the halo rule of WCAG 2.x Understanding 1.4.3
    (a halo round the letters is their background); it fails if the halo is missing, too thin or translucent.

Builds pilot/ with inject.py into a temp site (like test_pilot_browser.py), serves it locally with ?offline=1 and
aborts every non-local request. Skips without Playwright/Chromium.
Run: python3 -m pytest -q tools/explore/theme/test_pilot_hud.py   (or PILOT_THEME=<scratch theme dir> from elsewhere)
"""
from __future__ import annotations

import functools, http.server, importlib.util, io, os, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/home/claude/cosmic/tools/explore/theme'))
SHOTS = Path(os.environ.get('PILOT_SHOTS', '/tmp/vk/ui2/hud/shots'))
PHONES = [(390, 844, 47, 34), (375, 667, 20, 0), (430, 932, 59, 34)]
AA = 4.5


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()


# ---------------------------------------------------------------- static
def _css():
    return (THEME / 'pilot.css').read_text(encoding='utf-8')


def _rule(css, sel):
    m = re.search(r'(?m)^' + re.escape(sel) + r'\s*\{([^}]*)\}', css)
    assert m, f'no top-level rule for {sel}'
    return m.group(1)


def test_static_glass_strip_rules():
    css, html, js = _css(), (THEME / 'pilot.html').read_text(encoding='utf-8'), (THEME / 'pilot.js').read_text(encoding='utf-8')
    hud = _rule(css, '#hud')
    assert 'var(--p-top)' in hud or 'safe-area-inset-top' in hud, 'the HUD must sit below safe-area-inset-top'
    assert 'safe-area-inset-top' in css
    halo = re.search(r'--hud-halo:([^;]*);', css)
    assert halo, 'HUD text needs its own halo token'
    offs = re.findall(r'(-?[\d.]+)px (-?[\d.]+)px 0 #000\b', halo.group(1))
    assert len(offs) >= 8 and max(abs(float(x)) + abs(float(y)) for x, y in offs) >= 2, 'a solid outline halo, not only a soft blur'
    head = html[html.index('<header id="hud"'):html.index('</header>')]
    assert 'data-p-zone="bar"' in head
    assert 'id="b-hudx"' in head and 'aria-haspopup="dialog"' in head and 'aria-controls="hud-x"' in head and 'aria-expanded="false"' in head
    assert re.search(r'id="hud-x"[^>]*\bhidden\b', head), 'details hidden at rest'
    assert 'h-sat' not in html and "'h-sat'" not in js, 'no SAT badge'
    assert 'id="h-gnd"' in head and 'unknown' in head.split('id="h-gnd"')[1][:60], 'GROUND reads unknown until terrain loads'
    strip = head[head.index('class="hud-strip"'):head.index('id="hud-alert"')]
    assert 'id="h-tape"' in strip and 'id="h-hdg"' in strip and 'id="h-near"' not in strip, 'one strip: readouts + tape; details behind the tap'


# ---------------------------------------------------------------- browser
pw = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-hud-'))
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


def _open(browser, url, w, h, top=0, bottom=0, fine=False):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=not fine, is_mobile=not fine and w < 900,
                              device_scale_factor=2 if w < 900 else 1)
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'net::ERR' not in m.text and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    if top or bottom:
        try:
            ctx.new_cdp_session(pg).send('Emulation.setSafeAreaInsetsOverride', {'insets': {'top': top, 'bottom': bottom, 'left': 0, 'right': 0}})
        except Exception:
            pass
    pg.goto(url + '?offline=1', wait_until='load')
    pg.wait_for_timeout(1200)
    return ctx, pg, errs


VIS = '''e => { if (!e) return false; const s = getComputedStyle(e), r = e.getBoundingClientRect();
  return s.display !== 'none' && s.visibility !== 'hidden' && +s.opacity > 0 && r.width > 0 && r.height > 0 && !e.closest('[hidden]'); }'''


def _vis(pg, sel):
    return pg.evaluate(f'(sel) => ({VIS})(document.querySelector(sel))', sel)


@pw
@pytest.mark.parametrize('w,h,top,bottom', PHONES, ids=[f'{p[0]}x{p[1]}' for p in PHONES])
def test_slim_glass_strip_at_rest(served, browser, w, h, top, bottom):
    ctx, pg, errs = _open(browser, served, w, h, top, bottom)
    SHOTS.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(SHOTS / f'hud-rest-{w}x{h}.png'), clip={'x': 0, 'y': 0, 'width': w, 'height': 160})
    r = pg.evaluate('''() => { const hd = document.getElementById('hud'), sp = hd.querySelector('.hud-strip'), s = getComputedStyle(sp), b = sp.getBoundingClientRect();
      const env = (() => { const p = document.createElement('div'); p.style.cssText = 'position:fixed;top:0;height:env(safe-area-inset-top,0px)'; document.body.appendChild(p); const v = p.offsetHeight; p.remove(); return v; })();
      const st = hd.querySelector('.tape').getBoundingClientRect(), bx = document.getElementById('b-hudx').getBoundingClientRect();
      const m = /rgba?\\(([^)]+)\\)/.exec(s.backgroundColor), a = m ? (m[1].split(/[\\s,\\/]+/).filter(Boolean).map(parseFloat)[3] ?? 1) : 0;
      const ro = [...hd.querySelectorAll('#b-hudx .ro')].map(e => { const q = e.getBoundingClientRect(); return { t: e.textContent.trim(), lines: e.getClientRects().length, h: q.height,
          inside: q.left >= bx.left - 0.5 && q.right <= bx.right + 0.5, over: e.scrollWidth > e.clientWidth + 1 }; });
      return { env, top: b.top, h: b.height, tapeIn: st.top >= b.top - 0.5 && st.bottom <= b.bottom + 0.5, alpha: a, blur: s.backdropFilter || s.webkitBackdropFilter || '',
               sat: !!document.getElementById('h-sat'), ro }; }''')
    if top:
        assert r['env'] in (top, 0), r    # 0 only where this Chromium cannot emulate insets
    assert r['top'] >= r['env'] - 0.5, f'strip under the notch: {r}'
    assert 0.10 <= r['alpha'] <= 0.20, f'strip tint alpha {r["alpha"]} outside 10-20 %'
    assert 'blur(' in r['blur'], r
    assert r['tapeIn'] and 43.5 <= r['h'] <= 45, f'one slim 44 px strip holding the readouts and the tape: {r}'
    assert not r['sat'], 'no SAT badge'
    bad = [x for x in r['ro'] if x['lines'] > 1 or x['h'] > 20 or not x['inside']]
    assert len(r['ro']) == 3 and not bad, f'HDG / ALT / SPD must sit on one line, unclipped, at {w}: {bad or r["ro"]}'
    assert not _vis(pg, '#hud-x'), 'details are collapsed at rest on phones'
    # no stacked status line is visible at rest (the OS ref line exists, but only inside the details)
    lines = pg.evaluate(f'''() => [...document.querySelectorAll('.p-hud-status > .p-hud-sub')].filter(e => !e.hidden).map(e => [e.dataset.key, ({VIS})(e)])''')
    assert lines and all(not v for _, v in lines), f'status lines visible at rest: {lines}'
    # 44 px taps, and both controls are on top at their centres (not covered by another lane's boxes)
    for sel in ('#b-back', '#b-hudx'):
        b = pg.evaluate('''sel => { const e = document.querySelector(sel), r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2, t = document.elementFromPoint(x, y);
          return { w: r.width, h: r.height, top: r.top, onTop: !!t && (t === e || e.contains(t)) }; }''', sel)
        assert b['w'] >= 43.5 and b['h'] >= 43.5, (sel, b)
        assert b['onTop'], (sel, 'covered', b)
        assert b['top'] >= r['env'] - 0.5, (sel, 'inside the notch', b)
    sw, iw = pg.evaluate('[document.documentElement.scrollWidth, innerWidth]')
    assert sw <= iw, (sw, iw)
    assert not errs, errs
    ctx.close()


@pw
def test_tap_expands_details_and_collapses(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, 47, 34)
    url0 = pg.url.split('#')[0]
    pg.click('#b-hudx'); pg.wait_for_timeout(200)
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'true' and _vis(pg, '#hud-x')
    pg.screenshot(path=str(SHOTS / 'hud-expanded-390x844.png'), clip={'x': 0, 'y': 0, 'width': 390, 'height': 260})
    txt = pg.inner_text('#hud-x')
    for k in ('NEAREST', 'GROUND', 'POS'):
        assert k in txt, (k, txt)
    assert pg.inner_text('#h-gnd').startswith('unknown'), 'offline: no terrain, GROUND must read unknown'
    assert re.search(r'-?\d+\.\d{5}, -?\d+\.\d{5}', pg.inner_text('#h-pos')), pg.inner_text('#h-pos')
    pg.wait_for_timeout(400)
    assert _vis(pg, '#hud-x .p-goto-os') and 'OS' in pg.inner_text('#hud-x .p-goto-os'), 'OS grid ref shows in the details'
    # the details fit on screen and do not scroll sideways
    b = pg.evaluate("(() => { const r = document.getElementById('hud').getBoundingClientRect(); return [r.right, r.bottom]; })()")
    assert b[0] <= 390.5 and b[1] < 844 / 2, b
    # Esc collapses first on phones and does not leave the page
    pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
    assert pg.url.split('#')[0] == url0 and pg.get_attribute('#b-hudx', 'aria-expanded') == 'false' and not _vis(pg, '#hud-x')
    # bar-zone disclosure: Enter opens, Escape closes and focus stays on the trigger
    pg.focus('#b-hudx'); pg.keyboard.press('Enter'); pg.wait_for_timeout(100)
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'true'
    pg.keyboard.press('Escape'); pg.wait_for_timeout(100)
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'false' and pg.evaluate("document.activeElement.id") == 'b-hudx'
    # a short tap on the map folds the details away (GridAtlas close rule)
    pg.click('#b-hudx'); pg.wait_for_timeout(100); pg.mouse.click(195, 400); pg.wait_for_timeout(200)
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'false', 'a tap on the map must close the details'
    # I toggles
    pg.keyboard.press('i'); pg.wait_for_timeout(100)
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'true'
    pg.keyboard.press('i'); pg.wait_for_timeout(100)
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'false'
    # opening any panel collapses the details on phones
    pg.click('#b-hudx'); pg.wait_for_timeout(100)
    opened = pg.evaluate("(() => { const n = Object.keys(PILOT.panels ? PILOT.panels() : {})[0] || 'goto'; PILOT.openPanel(n); return !document.getElementById('p-sheet') || !document.getElementById('p-sheet').hidden; })()")
    if opened:
        assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'false', 'panel open must collapse the HUD details on phones'
    assert not errs, errs
    ctx.close()


@pw
def test_desktop_starts_collapsed_and_opens_on_click(served, browser):
    # UI v2 QA (V1/V2): desktop also starts with the slim strip only; a click or I opens the details
    ctx, pg, errs = _open(browser, served, 1366, 768, fine=True)
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'false' and not _vis(pg, '#hud-x')
    pg.click('#b-hudx'); pg.wait_for_timeout(150)
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'true' and _vis(pg, '#hud-x')
    pg.screenshot(path=str(SHOTS / 'hud-1366x768.png'), clip={'x': 0, 'y': 0, 'width': 1366, 'height': 240})
    assert not errs, errs
    ctx.close()


@pw
def test_only_alerts_flash_then_hide(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, 47, 34)
    pg.evaluate("PILOT.hudAlert('', 1)"); pg.wait_for_timeout(50)   # clear the start-up offline flash (satellite not loaded)
    pg.evaluate("PILOT.hud('status:hudtest', 'Plain info line')")
    pg.wait_for_timeout(100)
    assert not _vis(pg, '#hud-alert') and not _vis(pg, '[data-key=hudtest]'), 'plain status lines stay in the details'
    pg.evaluate("PILOT.hud('status:hudtest2', 'Test feed unavailable offline')")
    pg.wait_for_timeout(100)
    assert _vis(pg, '#hud-alert') and 'unavailable' in pg.inner_text('#hud-alert'), 'alerts flash under the strip'
    assert pg.get_attribute('#hud-alert', 'role') == 'status'
    # the same alert text does not flash again on every refresh
    pg.evaluate("document.getElementById('hud-alert').hidden = true; PILOT.hud('status:hudtest2', 'Test feed unavailable offline')")
    assert not _vis(pg, '#hud-alert')
    pg.evaluate("PILOT.hudAlert('short alert', 300)")
    assert _vis(pg, '#hud-alert')
    pg.wait_for_timeout(600)
    assert not _vis(pg, '#hud-alert'), 'alerts hide again by themselves'
    pg.click('#b-hudx'); pg.wait_for_timeout(100)
    assert pg.evaluate("document.querySelector('[data-key=hudtest2]').hasAttribute('data-alert')") and _vis(pg, '[data-key=hudtest2]')
    assert not errs, errs
    ctx.close()


@pw
def test_unknown_ground_is_never_zero(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844)
    t, a = pg.inner_text('#h-alt-t'), pg.inner_text('#h-alt')
    assert t == 'ALT' and a.startswith('~') and 'AGL' not in a, (t, a)
    pg.evaluate("PILOT.groundSource(function () { return 12; })"); pg.wait_for_timeout(300)
    t, a, g = pg.inner_text('#h-alt-t'), pg.inner_text('#h-alt'), pg.inner_text('#h-gnd')
    assert t == 'AGL' and not a.startswith('~') and 'm AMSL' in g, (t, a, g)
    pg.evaluate("PILOT.setFast(2)"); pg.wait_for_timeout(100)
    assert pg.get_attribute('#h-spd', 'data-fast') == '2' and 'FAST' not in pg.inner_text('#h-spd')
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- pixel contrast over bright and dark backdrops
TEXTS = ['#b-back', '#h-hdg', '#b-hudx .rt', '#h-alt', '#h-spd', '#h-tape']
TEXTS_X = ['#h-near', '#h-gnd', '#h-pos', '#hud-x dt', '#hud-x .p-goto-os', '#hud-alert']


def _lin(v):
    import numpy as np
    v = v / 255.0
    return np.where(v <= 0.03928, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def _lum(rgb):
    l = _lin(rgb.astype(float))
    return 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2]


def _dilate(mask, r):
    import numpy as np
    out = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out


def _measure_np(pg, sel, dpr, centre=1.0):
    import numpy as np
    from PIL import Image
    box = pg.evaluate('''sel => { const e = document.querySelector(sel); const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
      const m = /rgba?\\(([^)]+)\\)/.exec(s.color)[1].split(/[\\s,\\/]+/).filter(Boolean).map(parseFloat);
      return { x: Math.max(0, r.left - 10), y: Math.max(0, r.top - 6), w: r.width + 20, h: r.height + 12, fg: m }; }''', sel)
    if centre < 1:   # the tape fades out at both ends by design (decorative, aria-hidden): judge its unfaded middle
        cx = box['x'] + box['w'] / 2; box['w'] *= centre; box['x'] = cx - box['w'] / 2
    clip = {'x': box['x'], 'y': box['y'], 'width': min(box['w'], pg.viewport_size['width'] - box['x']), 'height': box['h']}
    shot = lambda: np.asarray(Image.open(io.BytesIO(pg.screenshot(clip=clip))).convert('RGB')).astype(int)
    for _ in range(8):   # live readouts (HDG, ALT) can tick between shots: keep only a pair taken while the text stood still
        a = shot()
        pg.evaluate("sel => document.querySelector(sel).classList.add('__ht')", sel)
        b = shot()
        pg.evaluate("sel => document.querySelector(sel).classList.remove('__ht')", sel)
        if np.array_equal(a, shot()):
            break
        pg.wait_for_timeout(120)
    else:
        return None
    mask = np.abs(a - b).max(axis=2) > 20                         # every pixel the glyph colour touches (incl. antialias)
    if mask.sum() < 4:
        return None
    ring = _dilate(mask, max(1, round(dpr))) & ~mask                # up to 1 CSS px outside the glyphs
    ring[:2, :] = False; ring[-2:, :] = False; ring[:, :2] = False; ring[:, -2:] = False
    fg = np.array(box['fg'][:3], dtype=float)
    lf, lr = _lum(fg[None, :])[0], _lum(a[ring])
    cr = (np.maximum(lf, lr) + 0.05) / (np.minimum(lf, lr) + 0.05)
    return float(np.percentile(cr, 2)), float(np.median(cr)), int(ring.sum())


@pw
@pytest.mark.parametrize('backdrop', ['white', 'black'])
def test_text_meets_aa_over_bright_and_dark_imagery(served, browser, backdrop):
    ctx, pg, errs = _open(browser, served, 390, 844, 47, 34)
    pg.add_style_tag(content=f'#pv {{ visibility: hidden !important; }} html, body {{ background: {backdrop} !important; }} '
                             '.__ht, .__ht * { color: transparent !important; } '
                             'body > :not(#hud):not(#pv) { visibility: hidden !important; }')
    pg.evaluate("PILOT.hudAlert('Test alert: feed unavailable', 60000)")
    pg.wait_for_timeout(400)
    pg.evaluate("window.__raf = window.requestAnimationFrame; window.requestAnimationFrame = () => 0; 0"); pg.wait_for_timeout(300)
    bad, seen = [], []
    for sel in TEXTS + ['#hud-alert']:
        r = _measure_np(pg, sel, 2, 0.6 if sel == '#h-tape' else 1.0)
        if r is None:
            bad.append(f'{sel}: no glyph pixels found'); continue
        seen.append((sel, round(r[0], 2), round(r[1], 2)))
        if r[0] < AA:
            bad.append(f'{sel}: {r[0]:.2f}:1 over {backdrop} (median {r[1]:.2f})')
    pg.evaluate("window.requestAnimationFrame = window.__raf; 0"); pg.evaluate("PILOT.hudDetails(true)"); pg.wait_for_timeout(600)
    pg.evaluate("window.requestAnimationFrame = () => 0; 0"); pg.wait_for_timeout(300)   # freeze the frame loop: HDG/POS/OS tick while flying
    for sel in TEXTS_X[:-1]:
        r = _measure_np(pg, sel, 2)
        if r is None:
            bad.append(f'{sel}: no glyph pixels found'); continue
        seen.append((sel, round(r[0], 2), round(r[1], 2)))
        if r[0] < AA:
            bad.append(f'{sel}: {r[0]:.2f}:1 over {backdrop} (median {r[1]:.2f})')
    pg.screenshot(path=str(SHOTS / f'hud-contrast-{backdrop}.png'), clip={'x': 0, 'y': 0, 'width': 390, 'height': 260})
    print(backdrop, seen)
    assert not bad, bad
    assert not errs, errs
    ctx.close()
