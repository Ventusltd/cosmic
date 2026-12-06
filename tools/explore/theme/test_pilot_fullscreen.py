"""Full-screen Drone View (DECLUTTER lane FULLSCREEN, FULLBLEED-19; owner addendum 2026-12-06 02:38, binding; UI2 FULLSCREEN,
EDGEWISE-12: the Pipeline News ticker moves to the bottom edge).

Rules: viewport-fit=cover with the standalone / web-app meta; the map canvas fills the viewport edge to edge (100dvh, under
the notch and the home bar); safe-area insets apply to floating controls only; no stacked header rows: the HUD is one slim
floating strip (back | HDG ALT SPD over the compass tape | details toggle), with NEAREST / POS / GROUND and the module
status lines behind the toggle (HUD.md, BEZEL-52). Builds pilot/ the way inject.py publishes it, serves it on 127.0.0.1
with ?offline=1 and aborts every other request. Skips the browser part without Playwright/Chromium.
Edge ticker (UI2, owner rule): one thin screen-wide strip on the bottom edge straight above the attribution line (which is the
very bottom line, above the home bar); the category row and everything docked over it sit above the strip; turning the
strip off closes its band; the play layer's 1100 px cap leaves the HUD, the credit line and the strip at full width.
Run: python3 -m pytest -q tools/explore/theme/test_pilot_fullscreen.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
HTML = (HERE / 'pilot.html').read_text()
CSS = (HERE / 'pilot.css').read_text()


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
needs_browser = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


# ---------------------------------------------------------------- static
def _meta(name):
    m = re.search(rf'<meta\s+name="{re.escape(name)}"\s+content="([^"]*)"', HTML)
    return m.group(1) if m else None


def test_viewport_and_standalone_meta():
    v = (_meta('viewport') or '').replace(' ', '')
    assert 'viewport-fit=cover' in v and 'width=device-width' in v, v
    assert 'user-scalable=no' not in v and 'maximum-scale=1' not in v, 'pinch zoom stays available'
    assert _meta('apple-mobile-web-app-capable') == 'yes'
    assert _meta('mobile-web-app-capable') == 'yes'
    assert _meta('apple-mobile-web-app-status-bar-style') == 'black-translucent'   # the map runs under the status bar
    assert _meta('theme-color')


def test_canvas_is_full_bleed_and_insets_are_for_floating_controls_only():
    pv = re.search(r'#pv\s*\{([^}]*)\}', CSS).group(1)
    assert 'inset: 0' in pv and '100dvh' in pv and 'safe-area' not in pv, pv
    assert re.search(r'html, body \{[^}]*height: 100dvh', CSS)
    hud = re.search(r'#hud \{([^}]*)\}', CSS).group(1)
    assert 'var(--p-top)' in hud and 'var(--p-l)' in hud and 'var(--p-r)' in hud, hud
    assert 'safe-area-inset-top' in re.search(r'body \{ --p-top:[^}]*\}', CSS).group(0)


def test_hud_is_one_strip_and_keeps_every_id():
    hud = HTML[HTML.index('<header id="hud"'):HTML.index('</header>')]
    for i in ('b-back', 'h-tape', 'h-hdg', 'h-alt', 'h-spd', 'h-near', 'h-pos', 'b-hudx', 'hud-x', 'h-gnd'):
        assert f'id="{i}"' in hud, i
    assert 'id="h-sat"' not in HTML, 'no SAT badge: the view control shows the view, a failure goes to the status slot (UI2 KEYMAP)'
    strip = hud[hud.index('class="hud-strip"'):hud.index('id="hud-x"')]
    assert 'id="h-tape"' in strip and 'id="h-hdg"' in strip, 'the tape and readouts share the one strip'
    assert 'id="h-near"' not in strip and 'id="h-pos"' not in strip, 'details stay behind the toggle'


# ---------------------------------------------------------------- browser
@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-fullscreen-test-'))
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


def _open(browser, url, w, h, insets=None, hidden_ticker=True):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900)
    if hidden_ticker:   # the ticker strip has its own tests; here the HUD sits at the top on its own
        ctx.add_init_script("localStorage.setItem('p-ticker-hidden','1')")
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    applied = False
    if insets:
        try:
            ctx.new_cdp_session(pg).send('Emulation.setSafeAreaInsetsOverride', {'insets': insets}); applied = True
        except Exception:
            applied = False
    pg.goto(url + '?offline=1', wait_until='load')
    pg.wait_for_timeout(1200)
    return ctx, pg, errs, applied


GEOM = '''(() => { const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
  return {w: innerWidth, h: innerHeight, pv: r('#pv'), hud: r('#hud'), strip: r('.hud-strip'), back: r('#b-back'), x: r('#b-hudx'),
          tape: r('.tape'), sat: document.getElementById('h-sat') ? getComputedStyle(document.getElementById('h-sat')).display : 'none',
          hx: getComputedStyle(document.getElementById('hud-x')).display, sw: document.documentElement.scrollWidth}; })()'''


@needs_browser
@pytest.mark.parametrize('w,h', [(390, 844), (375, 667), (430, 932), (1366, 768)])
def test_map_fills_viewport_and_hud_is_one_slim_row(served, browser, w, h):
    ctx, pg, errs, _ = _open(browser, served, w, h)
    g = pg.evaluate(GEOM)
    assert g['pv'] == [0, 0, w, h], g                        # canvas edge to edge
    assert g['sw'] <= w, g
    s = g['strip']
    assert 44 <= s[3] - s[1] <= 45, g                        # one 44 px row
    assert s[1] <= 6, g                                      # no safe area here: the strip floats at the top
    for k in ('back', 'x'):
        b = g[k]; assert min(b[2] - b[0], b[3] - b[1]) >= 43.5, (k, g)
    assert s[1] <= g['tape'][1] and g['tape'][3] <= s[3] + 0.5, 'the tape is inside the strip, not a second row'
    assert g['sat'] == 'none', g                             # no mode badge (the MAP/SAT/STREET control shows it)
    if w < 900:
        assert g['hx'] == 'none', g                          # phones start collapsed
    assert not errs, errs
    ctx.close()


@needs_browser
def test_details_toggle_by_button_key_and_escape(served, browser):
    ctx, pg, errs, _ = _open(browser, served, 390, 844)
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'false'
    pg.click('#b-hudx')
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'true' and pg.evaluate('getComputedStyle(document.getElementById("hud-x")).display') != 'none'
    assert pg.inner_text('#h-gnd') in ('unknown (terrain not loaded)',) or 'AMSL' in pg.inner_text('#h-gnd')   # unknown, never zero
    pg.keyboard.press('Escape')                              # Esc collapses first on phones, it does not leave the page
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'false' and pg.url.endswith('offline=1')
    pg.keyboard.press('i')
    assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'true'
    if pg.evaluate('!!document.querySelector("#p-tabs .pbtn")'):
        pg.evaluate('document.querySelector("#p-tabs .pbtn").click()')   # opening a sheet collapses the details on phones
        assert pg.get_attribute('#b-hudx', 'aria-expanded') == 'false'
    assert not errs, errs
    ctx.close()


@needs_browser
def test_collapsed_status_shows_alerts_only(served, browser):
    ctx, pg, errs, _ = _open(browser, served, 390, 844)
    pg.evaluate('PILOT.hud("status:fstest", "Fixture line"); PILOT.hud("status:fsalert", "Fixture feed unavailable")')
    vis = pg.evaluate('''[...document.querySelectorAll('#p-hud-status > .p-hud-sub')].filter(e => e.offsetHeight).map(e => e.dataset.key)''')
    assert vis == [], vis                                    # UI v2: no status lines over the map while collapsed
    assert 'unavailable' in pg.inner_text('#hud-alert')      # an alert flashes briefly under the strip instead (GLASSHUD-17)
    pg.click('#b-hudx')
    vis = pg.evaluate('''[...document.querySelectorAll('#p-hud-status > .p-hud-sub')].filter(e => e.offsetHeight).map(e => e.dataset.key)''')
    assert 'fstest' in vis and 'fsalert' in vis, vis
    assert not errs, errs
    ctx.close()


@needs_browser
def test_safe_area_insets_move_floating_controls_not_the_map(served, browser):
    ctx, pg, errs, applied = _open(browser, served, 390, 844, insets={'top': 47, 'bottom': 34, 'left': 0, 'right': 0})
    g = pg.evaluate(GEOM)
    if not applied or g['strip'][1] < 47:
        ctx.close(); pytest.skip('safe-area inset emulation unavailable in this Chromium')
    assert g['pv'] == [0, 0, 390, 844], g                    # the map still runs under the notch and home bar
    assert 47 <= g['strip'][1] <= 53, g                      # the HUD floats just below the notch
    cr = pg.evaluate('document.getElementById("credit").getBoundingClientRect().bottom')
    assert cr == 844 - 34, cr                                # the attribution line sits just above the home bar
    assert not errs, errs
    ctx.close()




# ---------------------------------------------------------------- edge ticker (UI2 FULLSCREEN, EDGEWISE-12)
TICKER_CSS = (HERE / 'pilot-ticker.css').read_text() if (HERE / 'pilot-ticker.css').is_file() else ''
LIVE = 'https://raw.githubusercontent.com/Ventusltd/globalgrid2050/pipeline-news-data/dist/pipeline_headlines.json'


def _feed():
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc).replace(microsecond=0)
    f = lambda d: d.strftime('%Y-%m-%dT%H:%M:%SZ')   # noqa: E731
    return {'schema': 'globalgrid2050.news.pipeline-headlines.v1', 'generated_at': f(now - timedelta(hours=2)), 'status': 'ok',
            'counts': {'items': 6, 'feeds_ok': 3, 'feeds_failed': 0},
            'items': [{'title': f'Fixture headline {n} about a grid connection', 'link': f'https://example.com/{n}', 'source': 'Fixture',
                       'date': f(now - timedelta(hours=n + 1))} for n in range(6)]}   # synthetic test data, not real headlines


def test_edge_strip_css_contract():
    if not TICKER_CSS:
        pytest.skip('ticker module not shipped')
    assert 'body.p-news-on' in TICKER_CSS and 'p-ticker-on' not in TICKER_CSS + CSS, 'body class must not match [class*=ticker]'
    edge = re.search(r'#p-ticker-edge \{([^}]*)\}', TICKER_CSS).group(1)
    assert 'left: 0' in edge and 'right: 0' in edge and 'var(--p-credit-h' in edge and 'safe-area-inset-bottom' in edge, edge
    assert 'pointer-events: none' in edge, edge
    cr = re.search(r'#credit \{ bottom: ([^;]*);', CSS).group(1)
    assert cr.strip() == 'env(safe-area-inset-bottom, 0px)', cr           # the attribution is the very bottom line
    assert re.search(r'#hud, #credit, #p-sheet-dock, #p-ticker-edge \{ max-width: none; \}', CSS)   # play.css 1100 px cap undone


def _open_news(browser, url, w, h, on=True):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900)
    if not on:
        ctx.add_init_script("localStorage.setItem('p-ticker-hidden','1')")
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    body = json.dumps(_feed())

    def router(route):
        u = route.request.url
        if u.startswith('http://127.0.0.1'):
            return route.continue_()
        if u == LIVE:
            return route.fulfill(status=200, content_type='application/json', headers={'access-control-allow-origin': '*'}, body=body)
        return route.abort()
    pg.route('**/*', router)
    pg.goto(url, wait_until='load')
    pg.wait_for_timeout(1500)
    return ctx, pg, errs


EDGE = '''(() => { const r = e => { if (!e) return null; const s = getComputedStyle(e); if (s.display === 'none' || s.visibility === 'hidden') return null;
    const b = e.getBoundingClientRect(); return b.width && b.height ? [b.left, b.top, b.right, b.bottom] : null; };
  const q = s => r(document.querySelector(s));
  const docked = [...document.querySelectorAll('#p-sheet-dock, .p-stick, #p-fast, #p-tabs, #pad, #keys, .p-hud-bottom')].map(e => [e.id || e.className, r(e)]).filter(x => x[1]);
  return {pv: q('#pv'), hud: q('#hud'), credit: q('#credit'), tk: q('#p-ticker-edge'), docked, sw: document.documentElement.scrollWidth,
          cls: document.body.className, links: document.querySelectorAll('#p-ticker-edge ul a[href]').length,
          btns: document.querySelectorAll('#p-ticker-edge button').length, text: (document.getElementById('p-ticker-edge') || {}).textContent || ''}; })()'''


@needs_browser
@pytest.mark.parametrize('w,h', [(390, 844), (375, 667), (430, 932), (1366, 768)])
def test_edge_ticker_on_bottom_edge_above_credit_and_below_everything(served, browser, w, h):
    if not TICKER_CSS:
        pytest.skip('ticker module not shipped')
    ctx, pg, errs = _open_news(browser, served, w, h)
    g = pg.evaluate(EDGE)
    assert g['pv'] == [0, 0, w, h], g                         # map edge to edge
    assert g['sw'] <= w, g
    c, t = g['credit'], g['tk']
    assert c and c[0] == 0 and c[2] == w and c[3] == h, g     # attribution: the very bottom line, full width (no 1100 px cap)
    assert t and t[0] == 0 and t[2] == w, g                   # strip: screen wide, edge to edge
    assert abs(t[3] - c[1]) <= 0.5, g                         # straight above the attribution
    for name, b in g['docked']:
        assert b[3] <= t[1] + 0.5, (name, b, t)               # the row, the stick and everything else float above the strip
    assert g['links'] >= 2 and g['btns'] == 0, g              # headlines linked; no pause, close or chip
    assert not re.search(r'LIVE|PARTIAL|STALE|SAVED|NO FEED|NEAR|MARKET|\bago\b|Date unavailable', g['text']), g['text']
    assert 'ticker' not in g['cls'], g['cls']                 # QA's [class*=ticker] finds only the strip
    if w >= 900:
        assert g['hud'] and g['hud'][2] - g['hud'][0] > 0, g
    assert not errs, errs
    ctx.close()


@needs_browser
def test_edge_ticker_off_closes_the_band(served, browser):
    if not TICKER_CSS:
        pytest.skip('ticker module not shipped')
    ctx, pg, errs = _open_news(browser, served, 390, 844)
    on = dict(pg.evaluate(EDGE)['docked']).get('p-sheet-dock')
    ctx.close()
    ctx, pg, errs2 = _open_news(browser, served, 390, 844, on=False)
    g = pg.evaluate(EDGE)
    off = dict(g['docked']).get('p-sheet-dock')
    assert g['tk'] is None, g
    if on and off:
        assert 40 <= off[3] - on[3] <= 48, (on, off)          # the row drops by the band (44 px) when the strip is off
    assert not errs and not errs2, errs + errs2
    ctx.close()
