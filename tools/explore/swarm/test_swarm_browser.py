"""SUN-1 browser test: the swarm page at 390x844 against the fixture ledger, every network request blocked.

The page folder is assembled as extras.py's copy step does (page files + repokuiper.js/.css unchanged) and served on
127.0.0.1. raw.githubusercontent.com is answered from fixtures/runs-index.json (the ledger) and with a stand-in text
for any other path (the reader); every other request is aborted and recorded. Run only through brun.sh:
  /tmp/vk/build/bin/brun.sh SUN-1 python3 -m pytest -q -x tools/explore/swarm/test_swarm_browser.py
"""
import functools
import http.server
import json
import os
import shutil
import threading

import pytest

pw = pytest.importorskip('playwright.sync_api')

HERE = os.path.dirname(os.path.abspath(__file__))
RK = os.path.join(os.path.dirname(HERE), 'repokuiper')
FIX = os.path.join(HERE, 'fixtures', 'runs-index.json')
RAW = 'https://raw.githubusercontent.com/Ventusltd/neural-link-between-agents/main/'
LEDGER = RAW + 'SESSIONS/2026-12-05-EXPLORE-CODE-20/SWARM-20261206/runs/index.json'
SHOTS = os.environ.get('SWARM_SHOTS', '/tmp/vk/build/SUN-1/shots')
with open(FIX, encoding='utf-8') as fh:
    IX = json.load(fh)


def shot(page, name):
    try:
        os.makedirs(SHOTS, exist_ok=True)
        page.screenshot(path=os.path.join(SHOTS, name + '.png'))
    except OSError:
        pass


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp('site') / 'swarm'
    d.mkdir()
    for f in ('index.html', 'swarm.js', 'swarm-data.js', 'swarm.css'):
        shutil.copy(os.path.join(HERE, f), d / f)
    for f in ('repokuiper.js', 'repokuiper.css'):
        shutil.copy(os.path.join(RK, f), d / f)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(d.parent)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield 'http://127.0.0.1:%d/swarm/index.html' % srv.server_address[1]
    srv.shutdown()


@pytest.fixture(scope='module')
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:  # noqa: BLE001
            pytest.skip('Chromium not available: %s' % e)
        yield b
        b.close()


def open_page(browser, url, reduced=False):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1,
                              reduced_motion='reduce' if reduced else 'no-preference', color_scheme='light')
    seen = {'blocked': [], 'raw': [], 'errors': []}

    def route(r):
        u = r.request.url
        if u.startswith('http://127.0.0.1:') or u.startswith('blob:') or u.startswith('data:'):
            return r.continue_()
        if u == LEDGER:
            seen['raw'].append(u)
            return r.fulfill(status=200, content_type='application/json', body=json.dumps(IX))
        if u.startswith(RAW):
            seen['raw'].append(u)
            return r.fulfill(status=200, content_type='text/plain', body='STAND-IN TEXT for ' + u[len(RAW):])
        seen['blocked'].append(u)
        return r.abort()
    ctx.route('**/*', route)
    page = ctx.new_page()
    page.on('pageerror', lambda e: seen['errors'].append(str(e)))
    page.goto(url)
    page.wait_for_function('window.__swarm && __swarm.ready && window.__rk && __rk.ready', timeout=20000)
    page.wait_for_timeout(400)
    return ctx, page, seen


@pytest.fixture(scope='module')
def phone(browser, site):
    ctx, page, seen = open_page(browser, site)
    yield page, seen
    ctx.close()


def pick_run():
    """A run with uses, an order and a report (the card's links and the edges)."""
    return next(r for r in IX['runs'] if r['uses'] and r.get('report') and r.get('order'))


def test_bodies_clusters_and_active_count(phone):
    page, seen = phone
    assert page.evaluate('__rk.N') == len(IX['runs'])
    assert page.evaluate('KUIPER.NF - 1') == len(IX['clusters'])
    assert page.evaluate('KUIPER.D.folders.slice(1).map(f => f[0])') == list(IX['clusters'])
    active = sum(r['status'] == 'active' for r in IX['runs'])
    assert page.locator('#bars-rows li button').count() == active
    assert page.locator('#bars-sum b').first.inner_text() == str(active)
    assert 'ledger written %sZ' % IX['generated'][11:19] in page.inner_text('#bars-sum')
    assert 'can lag by a few minutes' in page.inner_text('#bars-note')
    # elapsed ticks each second
    first = page.locator('#bars-rows .el').first
    a = first.inner_text(); page.wait_for_timeout(1300); b = first.inner_text()
    assert a != b
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert seen['errors'] == [] and seen['blocked'] == []
    assert seen['raw'] == [LEDGER]
    shot(page, '1-home')


def test_tap_opens_card_with_links_and_edges_draw(phone):
    page, _ = phone
    r = pick_run()
    page.evaluate('__rk.pause(true); __swarm.hold = true')  # hold the pulse still so two frames compare
    i = page.evaluate('__swarm.index(%s)' % json.dumps(r['id']))
    page.evaluate('KUIPER.centreOn(%d)' % i)
    page.wait_for_timeout(900)
    x, y = page.evaluate('__swarm.screenOf(%s)' % json.dumps(r['id']))
    page.mouse.click(x, y)
    page.wait_for_timeout(400)
    assert page.evaluate('__rk.sel') == i
    card = page.locator('#card')
    assert card.is_visible()
    t = card.inner_text()
    for s in (r['id'], 'order page', 'report page', 'record', 'travel in', 'ordinal k = %d' % r['k'], 'seq %d' % r['seq'], 'uses ('):
        assert s in t, s
    assert card.locator('a[data-read][data-kind="report"]').get_attribute('href') == RAW + r['report']
    # edges: draw the same frame (paused, same camera, card open) with and without the selected run's arcs; the
    # pixels that differ and are blue (#66ccff / #00ffff over black) are the arcs
    out = set(page.evaluate('KUIPER.arr.bout[%d].map(j => KUIPER.D.files[j][0])' % i))
    assert out and out >= {u for u in r['uses'] if u in {x['id'] for x in IX['runs']}} - {r['id']}
    snap = """() => { const c = document.getElementById('sky'); return c.getContext('2d').getImageData(0, 0, c.width, c.height).data; }"""
    page.evaluate("""(i) => { const A = KUIPER.arr; window.__keep = [A.bout[i].splice(0), A.bin[i].splice(0)]; KUIPER.redraw(); }""", i)
    page.wait_for_timeout(300)
    page.evaluate("(snap) => { window.__noarcs = (new Function('return ' + snap))()(); }", snap)
    page.evaluate("""(i) => { const A = KUIPER.arr; A.bout[i].push(...__keep[0]); A.bin[i].push(...__keep[1]); KUIPER.redraw(); }""", i)
    page.wait_for_timeout(300)
    blue = page.evaluate("""(snap) => { const a = (new Function('return ' + snap))()(), b = window.__noarcs; let n = 0;
      for (let k = 0; k < a.length; k += 4) if ((a[k] !== b[k] || a[k + 1] !== b[k + 1] || a[k + 2] !== b[k + 2]) && a[k + 2] > 150 && a[k] < 140 && a[k + 1] > 100) n++;
      return n; }""", snap)
    assert blue > 30, blue
    shot(page, '2-card')
    page.evaluate('__swarm.hold = false')


def test_travel_in_shows_report_text(phone):
    page, seen = phone
    r = pick_run()
    s0 = page.evaluate('KUIPER.cam.s')
    page.locator('#card a[data-travel]').click()
    page.wait_for_timeout(1000)
    assert page.evaluate('KUIPER.cam.s') > s0
    assert page.locator('#reader').is_visible()
    assert page.locator('#rd-text').inner_text() == 'STAND-IN TEXT for ' + r['report']
    assert RAW + r['report'] in seen['raw']
    shot(page, '3-travel-in')
    assert seen['blocked'] == []


def test_chrome_is_dark(phone):
    page, _ = phone
    lum = page.evaluate("""() => ['body', '#bars', '#reader', '#hud'].map(s => {
      const c = getComputedStyle(document.querySelector(s)).backgroundColor.match(/[\\d.]+/g).map(Number);
      return (c.length > 3 && c[3] === 0) ? 0 : (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]); })""")
    assert all(v < 30 for v in lum), lum
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme").startswith('dark')
    small = page.evaluate("""() => [...document.querySelectorAll('#tools button, #tools a, #bars button, #reader button')]
      .filter(b => b.offsetParent).map(b => b.getBoundingClientRect()).filter(r => r.height < 44 || r.width < 44).length""")
    assert small == 0


def test_pulse_runs_and_reduced_motion_stops_it(phone, browser, site):
    page, _ = phone
    assert page.evaluate('__swarm.pulseOn') is True
    p1 = page.evaluate('__swarm.phase'); page.wait_for_timeout(700); p2 = page.evaluate('__swarm.phase')
    assert p1 != p2
    ctx, rp, seen = open_page(browser, site, reduced=True)
    try:
        assert rp.evaluate('KUIPER.reducedMotion') is True
        assert rp.evaluate('__swarm.pulseOn') is False
        a = rp.evaluate('__swarm.phase'); rp.wait_for_timeout(700); b = rp.evaluate('__swarm.phase')
        assert a == b == 0
        assert rp.evaluate('KUIPER.paused') is True
        assert seen['errors'] == [] and seen['blocked'] == []
    finally:
        ctx.close()
