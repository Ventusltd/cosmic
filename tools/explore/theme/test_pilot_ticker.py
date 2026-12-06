"""Browser tests for the optional Pilot ticker module (theme/pilot-ticker.js, MARQUEE-53).

Builds pilot/ the way inject.py publishes it into a temp site and serves it on 127.0.0.1. Playwright routes the three
published feed URLs (Pipeline News live headlines, the saved snapshot and the data-gb-electricity price files) to
fixtures in this file. Every other external host is aborted, so nothing leaves the machine. The fixtures are
synthetic test data, not real headlines. Runs at 390x844 (phone, touch) and 1366x768.
Covers malformed dates, a stale feed, a failed load, the snapshot fallback, local relevance, tap to card, reduced
motion, the hide toggle, 44 px targets and no overlap with the HUD or controls. Skips without Playwright/Chromium.
Screenshots: $PILOT_SHOTS (default /tmp/vk/pilot200/shots).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_ticker.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, os, shutil, socketserver, tempfile, threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SHOTS = Path(os.environ.get('PILOT_SHOTS', '/tmp/vk/pilot200/shots'))
ORIGIN = (52.2053, 0.1218)
LIVE = 'https://raw.githubusercontent.com/Ventusltd/globalgrid2050/pipeline-news-data/dist/pipeline_headlines.json'
SNAP_PART = '/uk_renewables_pipeline/202611280922/news/pipeline_headlines.snapshot.json'
PRICE_BASE = 'https://raw.githubusercontent.com/Ventusltd/data-gb-electricity/cf48c8d6fdd9ab686c4af7261149d81a0129f7fc/derived/price-daily-browser/'
PN_NEWS = 'https://globalgrid2050.com/uk_renewables_pipeline/202611280922/#headlinesHeading'
SCHEMA = 'globalgrid2050.news.pipeline-headlines.v1'


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pytestmark = pytest.mark.skipif(CH is None or not (HERE / 'pilot-ticker.js').is_file(), reason='Playwright or pilot-ticker.js unavailable')


def iso(dt: datetime) -> str:
    return dt.strftime('%Y-%m-%dT%H:%M:%SZ')


NOW = datetime.now(timezone.utc).replace(microsecond=0)


def item(n, date=..., **kw):
    it = {'title': f'Fixture headline {n}', 'link': f'https://example.com/{n}', 'source': 'Fixture', 'category': 'other', 'technology': None, 'possible_match': None}
    if date is not ...:
        it['date'] = date
    it.update(kw)
    return it


def feed(items, generated=None, status='ok', **kw):
    d = {'schema': SCHEMA, 'generated_at': iso(generated or NOW - timedelta(hours=2)), 'status': status,
         'counts': {'items': len(items), 'feeds_ok': 3, 'feeds_failed': 0}, 'items': items}
    d.update(kw)
    return d


MALFORMED = feed([
    item(0, iso(NOW - timedelta(hours=3))),           # valid ISO
    item(1),                                           # date omitted, no first_seen
    item(2, 'bad'),                                    # malformed string
    item(3, 0),                                        # numeric
    item(4, ['2026-11-28']),                           # array
    item(5, iso(NOW - timedelta(days=1)).replace('T', ' ')),  # not the strict form
    item(6, '2026-02-30'),                             # impossible calendar date
    item(7, None, first_seen=iso(NOW - timedelta(hours=5))),  # falls back to First collected
    item(8, iso(NOW + timedelta(days=3))),             # ahead of the clock
    item(9, {'y': 2026}),                              # object
    item(10, (NOW - timedelta(days=2)).strftime('%Y-%m-%d')),  # date only, valid
    {'title': 'Unsafe link', 'link': 'javascript:alert(1)', 'source': 'Fixture', 'date': iso(NOW)},
    {'title': 'Duplicate', 'link': 'https://example.com/0', 'source': 'Fixture', 'date': iso(NOW - timedelta(days=9))},
    {'title': '', 'link': 'https://example.com/empty', 'source': 'Fixture'},
    'not an object', None, 42,
])

PRICE_INDEX = {'schema': 'data-gb-electricity.system-sell-daily.v1.index', 'unit': 'GBP/MWh', 'last_date': '2026-10-31',
               'parts': [{'year': 2026, 'path': '2026.json'}]}
PRICE_YEAR = {'schema': 'data-gb-electricity.system-sell-daily.v1', 'unit': 'GBP/MWh', 'year': 2026, 'rows': [
    {'date': '2026-10-30', 'priced_periods': 48, 'expected_periods': 48, 'mean_available_gbp_per_mwh': 81.5, 'minimum_observed_gbp_per_mwh': 40, 'maximum_observed_gbp_per_mwh': 120, 'coverage_status': 'COMPLETE_SOURCE_DAY'},
    {'date': '2026-10-31', 'priced_periods': 0, 'expected_periods': 48, 'mean_available_gbp_per_mwh': None, 'minimum_observed_gbp_per_mwh': None, 'maximum_observed_gbp_per_mwh': None, 'coverage_status': 'NO_OBSERVATIONS'}]}


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-ticker-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    # REPD fixture (test only, not real data): a site 1 km north of ORIGIN and one far away in Scotland
    (tmp / 'pilot' / 'repd-fixture.json').write_text(json.dumps({'schema': 'gridatlas.browser-registry.v1', 'generation': 'test', 'source': {'dataset': 'test fixture'},
        'records': [{'repd_ref': '9001', 'name': 'Quillbrook Fen Solar Farm', 'technology': 'solar', 'status': 'operational', 'capacity_mw': 5,
                     'latitude': ORIGIN[0] + 0.009, 'longitude': ORIGIN[1]},
                    {'repd_ref': '9002', 'name': 'Farhaven Moor Wind Farm', 'technology': 'wind_onshore', 'status': 'operational', 'capacity_mw': 50,
                     'latitude': 57.5, 'longitude': -4.5}]}))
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


def _open(browser, url, w=390, h=844, live=None, snapshot=None, price=True, reduced=False, query='', storage_hidden=False):
    """live/snapshot: dict (served as JSON), int (HTTP status) or None (= 503)."""
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900,
                              reduced_motion='reduce' if reduced else 'no-preference')
    if storage_hidden:
        ctx.add_init_script("localStorage.setItem('p-ticker-hidden','1')")
    pg = ctx.new_page(); errs, hits = [], []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))

    def answer(route, body):
        if isinstance(body, dict):
            route.fulfill(status=200, content_type='application/json', headers={'access-control-allow-origin': '*'}, body=json.dumps(body))
        else:
            route.fulfill(status=body or 503, headers={'access-control-allow-origin': '*'}, body='unavailable')

    def router(route):
        u = route.request.url
        if u.startswith('http://127.0.0.1'):
            return route.continue_()
        hits.append(u)
        if u == LIVE:
            return answer(route, live)
        if u.endswith(SNAP_PART):
            return answer(route, snapshot)
        if u.startswith(PRICE_BASE):
            return answer(route, (PRICE_INDEX if u.endswith('index.json') else PRICE_YEAR) if price else 503)
        return route.abort()
    pg.route('**/*', router)
    pg.goto(url + query, wait_until='load')
    pg.wait_for_timeout(1500)
    return ctx, pg, errs, hits


def _ticker(pg):
    return pg.evaluate('''(() => { const b = document.querySelector('.p-ticker');
      return b ? {state: b.dataset.state, motion: b.dataset.motion, chip: b.querySelector('.p-ticker-chip').textContent,
        chipLabel: b.querySelector('.p-ticker-chip').getAttribute('aria-label'),
        titles: [...b.querySelectorAll('ul.p-ticker-list .p-ticker-t')].map(e => e.textContent),
        dates: [...b.querySelectorAll('ul.p-ticker-list .p-ticker-d')].map(e => e.textContent),
        msg: (b.querySelector('.p-ticker-msg') || {}).textContent || ''} : null; })()''')


def _status(pg):
    return pg.evaluate('new Promise(r => PILOT.emit("ticker:query", {reply: r}))')


# ---------------------------------------------------------------- data rules

def test_malformed_dates_never_interrupt_rendering(served, browser):
    ctx, pg, errs, _ = _open(browser, served, live=MALFORMED, price=False)
    t = _ticker(pg)
    assert t and t['state'] == 'live' and t['chip'].startswith('LIVE'), t
    news = [x for x in t['titles'] if x.startswith('Fixture headline')]
    assert sorted(news) == sorted(f'Fixture headline {n} — Fixture' for n in range(11)), news   # every safe headline kept, once
    assert not any('Unsafe' in x or 'Duplicate' in x for x in t['titles']), t['titles']
    by = dict(zip(t['titles'], t['dates']))
    assert by['Fixture headline 0 — Fixture'].endswith('3 h ago'), by
    assert by['Fixture headline 7 — Fixture'].endswith('5 h ago'), by          # first_seen fallback
    assert by['Fixture headline 10 — Fixture'].endswith('2 days ago'), by      # date-only form
    for n in (1, 2, 3, 4, 5, 6, 9):
        assert by[f'Fixture headline {n} — Fixture'] == 'Date unavailable', (n, by)
    assert by['Fixture headline 8 — Fixture'] == 'Date unavailable (ahead of this clock)', by
    # dated first (newest first), undated after
    first_undated = next(i for i, d in enumerate(t['dates']) if d.startswith('Date unavailable'))
    assert all(not d.startswith('Date unavailable') for d in t['dates'][:first_undated]) and all(d.startswith('Date unavailable') for d in t['dates'][first_undated:])
    # card for First collected says so
    pg.evaluate('[...document.querySelectorAll("ul.p-ticker-list .p-ticker-item")].find(b => b.textContent.includes("headline 7")).click()')
    assert 'First collected' in pg.inner_text('#card')
    assert not errs, errs
    ctx.close()


def test_stale_feed_is_labelled_overdue(served, browser):
    stale = feed([item(1, iso(NOW - timedelta(hours=50)))], generated=NOW - timedelta(hours=40))
    ctx, pg, errs, _ = _open(browser, served, live=stale, price=False)
    t = _ticker(pg)
    assert t['state'] == 'overdue' and t['chip'].startswith('STALE'), t
    assert 'refresh is overdue' in t['chipLabel'], t
    st = _status(pg)
    assert st['source'] == 'live' and st['items'] == 1
    partial = feed([item(1, iso(NOW - timedelta(hours=1)))], status='partial', counts={'feeds_ok': 40, 'feeds_failed': 9})
    ctx.close()
    ctx, pg, errs2, _ = _open(browser, served, live=partial, price=False)
    t = _ticker(pg)
    assert t['state'] == 'partial' and '40 sources succeeded, 9 failed' in t['chipLabel'], t
    assert not errs and not errs2, errs + errs2
    ctx.close()


def test_failed_load_says_unknown_not_zero(served, browser):
    ctx, pg, errs, hits = _open(browser, served, live=503, snapshot=503, price=False)
    t = _ticker(pg)
    assert t['state'] == 'unavailable' and t['chip'] == 'NO FEED', t
    assert 'unknown, not zero' in t['msg'] and not t['titles'], t
    assert LIVE in hits and any(h.endswith(SNAP_PART) for h in hits), hits
    assert 'Pipeline News' not in pg.text_content('#credit')   # no credit line for data that is not shown
    assert not errs, errs
    ctx.close()
    # an invalid live document (wrong schema) is a failure too, and falls back to the saved snapshot
    snap = feed([item(1, iso(NOW - timedelta(days=19)))], generated=NOW - timedelta(days=19))
    ctx, pg, errs, _ = _open(browser, served, live={'schema': 'wrong', 'items': []}, snapshot=snap, price=False)
    t = _ticker(pg)
    assert t['state'] == 'snapshot' and t['chip'].startswith('SAVED') and 'saved snapshot' in t['chipLabel'], t
    assert t['titles'] == ['Fixture headline 1 — Fixture'], t
    assert not errs, errs
    ctx.close()


def test_offline_never_fetches(served, browser):
    ctx, pg, errs, hits = _open(browser, served, live=MALFORMED, query='?offline=1')
    t = _ticker(pg)
    assert t['state'] == 'offline' and 'unknown, not zero' in t['msg'], t
    assert not [h for h in hits if 'githubusercontent' in h], hits
    assert not errs, errs
    ctx.close()


def test_market_item_dated_and_historical(served, browser):
    ctx, pg, errs, _ = _open(browser, served, live=feed([item(1, iso(NOW - timedelta(hours=1)))]))
    t = _ticker(pg)
    m = [d for x, d in zip(t['titles'], t['dates']) if 'system sell price' in x]
    assert m and m[0].startswith('30 Oct 2026') and m[0].endswith('historical'), t    # last priced day, never the unpriced 31st
    assert any('£81.50/MWh' in x for x in t['titles']), t
    assert 'Elexon' in pg.inner_text('#credit')
    ctx.close()


# ---------------------------------------------------------------- context, tap, motion, hide

def test_local_items_float_only_when_the_feed_names_them(served, browser):
    items = [item(1, iso(NOW - timedelta(minutes=30)), title='Unrelated grid policy news'),
             item(2, iso(NOW - timedelta(hours=6)), title='Approval for Quillbrook Fen expansion'),
             item(3, iso(NOW - timedelta(hours=7)), title='Developer buys site', possible_match={'repd_ref': '9001', 'site_name': 'Quillbrook Fen Solar Farm', 'basis': 'technology'}),
             item(4, iso(NOW - timedelta(hours=8)), title='Farhaven Moor turbines arrive'),
             item(5, iso(NOW - timedelta(hours=9)), title='Panel prices fall', technology='solar')]
    ctx, pg, errs, _ = _open(browser, served, live=feed(items), price=False, query='?repdsrc=repd-fixture.json')
    if not pg.evaluate('!!(PILOT.layer && PILOT.layer("repd") && PILOT.layer("repd")._api)'):
        ctx.close(); pytest.skip('repd module not shipped')
    before = _ticker(pg)['titles']
    assert before[0].startswith('Unrelated'), before     # nothing floats before REPD is loaded
    pg.evaluate(f'PILOT.flyTo({ORIGIN[0]}, {ORIGIN[1]}, {{instant: true}})')
    pg.evaluate('PILOT.layer("repd")._api.load()')
    pg.wait_for_timeout(1200)
    t = _ticker(pg)
    order = [x.split(' — ')[0] for x in t['titles']]
    assert order[:3] == ['Developer buys site', 'Approval for Quillbrook Fen expansion', 'Panel prices fall'], order
    assert order[3:] == ['Unrelated grid policy news', 'Farhaven Moor turbines arrive'], order   # far site (Scotland) does not float
    assert pg.evaluate('document.querySelectorAll("ul.p-ticker-list .p-ticker-near").length') == 3
    pg.evaluate('document.querySelector("ul.p-ticker-list .p-ticker-item").click()')
    card = pg.inner_text('#card')
    assert 'REPD 9001' in card and 'not a confirmed link' in card, card
    assert not errs, errs
    ctx.close()


@pytest.mark.parametrize('w,h', [(390, 844), (1366, 768)])
def test_tap_opens_card_with_pipeline_news_source(served, browser, w, h):
    ctx, pg, errs, _ = _open(browser, served, w, h, live=feed([item(1, iso(NOW - timedelta(hours=2))), item(2, iso(NOW - timedelta(hours=4)))]))
    assert _ticker(pg)['motion'] == 'flowing'
    pg.evaluate('[...document.querySelectorAll("ul.p-ticker-list .p-ticker-item")].find(b => b.textContent.includes("Fixture headline 1")).click()')
    pg.wait_for_timeout(200)
    links = pg.evaluate('[...document.querySelectorAll("#card a.p-ticker-link")].map(a => [a.textContent, a.href, a.target, a.rel])')
    assert [PN_NEWS] == [l[1] for l in links if l[0] == 'Open in Pipeline News'], links
    assert any(l[1].startswith('https://example.com/') and 'noreferrer' in l[3] for l in links), links
    assert 'Publisher date' in pg.inner_text('#card') and 'h ago' in pg.inner_text('#card')
    assert _ticker(pg)['motion'] == 'static'      # reading pauses the strip
    assert not errs, errs
    ctx.close()


def test_reduced_motion_is_static_and_pause_button(served, browser):
    two = feed([item(1, iso(NOW - timedelta(hours=2))), item(2, iso(NOW - timedelta(hours=4)))])
    ctx, pg, errs, _ = _open(browser, served, live=two, reduced=True, price=False)
    t = _ticker(pg)
    assert t['motion'] == 'static', t
    assert pg.evaluate('getComputedStyle(document.querySelector(".p-ticker-track")).animationName') == 'none'
    assert pg.evaluate('document.querySelector("[data-p-ticker-pause]").hidden')
    ctx.close()
    ctx, pg, errs, _ = _open(browser, served, live=two, price=False)
    pg.click('[data-p-ticker-pause]')
    assert _ticker(pg)['motion'] == 'static' and pg.get_attribute('[data-p-ticker-pause]', 'aria-pressed') == 'true'
    pg.click('[data-p-ticker-pause]')
    assert _ticker(pg)['motion'] == 'flowing'
    assert not errs, errs
    ctx.close()


def test_hide_toggle_persists_and_restores_from_panel(served, browser):
    ctx, pg, errs, _ = _open(browser, served, live=feed([item(1, iso(NOW - timedelta(hours=2)))]), price=False)
    pg.click('[data-p-ticker-hide]')
    assert _ticker(pg) is None
    assert pg.evaluate('localStorage.getItem("p-ticker-hidden")') == '1'
    pg.evaluate('PILOT.openPanel("ticker")')
    pg.click('[data-p-ticker-toggle]')
    assert _ticker(pg) is not None
    ctx.close()
    ctx, pg, errs2, _ = _open(browser, served, live=feed([item(1, iso(NOW - timedelta(hours=2)))]), price=False, storage_hidden=True)
    assert _ticker(pg) is None and _status(pg)['hidden'] is True
    assert not errs and not errs2
    ctx.close()


@pytest.mark.parametrize('w,h', [(390, 844), (1366, 768)])
def test_layout_targets_and_no_overlap(served, browser, w, h):
    many = feed([item(n, iso(NOW - timedelta(hours=n + 1)), title=f'A fairly long fixture headline number {n} about a grid connection') for n in range(12)])
    ctx, pg, errs, _ = _open(browser, served, w, h, live=many)
    pg.wait_for_timeout(500)
    SHOTS.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(SHOTS / f'pilot-ticker-{w}x{h}.png'))
    sw, iw = pg.evaluate('[document.documentElement.scrollWidth, innerWidth]')
    assert sw <= iw, (sw, iw)
    r = pg.evaluate('''(() => { const box = document.querySelector('.p-ticker').getBoundingClientRect();
      const hit = (sel) => [...document.querySelectorAll(sel)].filter(e => { const s = getComputedStyle(e); return s.display !== 'none' && s.visibility !== 'hidden'; })
        .map(e => [sel + (e.id ? '#' + e.id : ''), e.getBoundingClientRect()]).filter(([, r]) => r.width > 0 && r.height > 0)
        .filter(([, r]) => Math.min(r.right, box.right) - Math.max(r.left, box.left) > 1 && Math.min(r.bottom, box.bottom) - Math.max(r.top, box.top) > 1).map(([n]) => n);
      const small = [...document.querySelectorAll('.p-ticker button')].filter(b => !b.hidden).map(b => b.getBoundingClientRect())
        .filter(r => r.right > box.left && r.left < box.right).filter(r => Math.min(r.width, r.height) < 43.5).length;
      return {box: [box.left, box.top, box.right, box.bottom], hits: hit('#hud, #hud *, #pad, #pad *, #p-fast, #p-tabs, #joy, #credit, #card, .p-hud-left, .p-hud-right, .p-hud-status, .p-hud-top > .p-hud-sub:not(.p-ticker-host)'), small,
              h: box.height}; })()''')
    assert not r['hits'], r
    assert r['small'] == 0, r
    assert 44 <= r['h'] <= 48, r                 # thin: one 44 px row
    assert r['box'][0] >= 0 and r['box'][2] <= w, r
    assert not errs, errs
    ctx.close()
