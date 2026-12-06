"""Browser check of the neutral page layer (theme/play.js after owner addenda 38 to 40).

On a fixture site built by inject.py (the same graph as test_theme.py), served on 127.0.0.1 at 390x844:
- index.html and s/0001.html draw the navigation bar (home link, mode slot, Random file) and fire pl:hud-ready;
- the section page links its live tool and offers Fly there (file 0 names a coordinate system);
- no badge, streak, points, praise or visit wording is visible, no reward element exists, and nothing is written to
  localStorage; entries an earlier version left under "ec-play:*" are removed, other keys stay;
- key r goes to a file anchor of a section page; no console errors.
Run: /tmp/vk/build/bin/brun.sh PO1 python3 -m pytest -q tools/explore/theme/test_play_neutral.py
"""
from __future__ import annotations

import functools, http.server, re, shutil, socketserver, sys, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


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
WORDS = re.compile(r'\b(badges?|streaks?|points|earned|visited|collected|well done|great job|code of the day|hunt|in a row)\b', re.I)


@pytest.fixture(scope='module')
def served():
    import inject
    from test_theme import make_site
    tmp = Path(tempfile.mkdtemp(prefix='play-neutral-'))
    site = make_site(tmp)
    inject.run(site, quiet=True, ide=False)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _page(browser, base):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, reduced_motion='reduce')
    ctx.route(re.compile(r'^(?!http://127\.0\.0\.1).*'), lambda r: r.abort())
    ctx.add_init_script("""try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1');
      localStorage.setItem('ec-play:badges', '{"first":"2026-12-01"}'); localStorage.setItem('ec-play:days', '["2026-12-05"]');
      localStorage.setItem('other:keep', '1'); } } catch (e) {}
      window.__hudReady = 0; document.addEventListener('pl:hud-ready', function () { window.__hudReady++; });""")
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    return ctx, pg, errs


def _neutral(pg):
    pg.wait_for_selector('#pl-hud')
    text = pg.evaluate("document.body.innerText + ' ' + [].map.call(document.querySelectorAll('[aria-label],[title]'), "
                       "function (e) { return (e.getAttribute('aria-label') || '') + ' ' + (e.getAttribute('title') || ''); }).join(' ')")
    assert not WORDS.search(text), WORDS.search(text).group(0)
    assert pg.locator('.pl-toast, .pl-badge, .pl-badges, .pl-where, .pl-count, .pl-meter, .pl-visited, .pl-panel').count() == 0
    keys = pg.evaluate("Object.keys(localStorage).sort()")
    assert keys == ['other:keep'], keys


def test_index_and_section_are_neutral(served, browser):
    ctx, pg, errs = _page(browser, served)
    try:
        pg.goto(served + '/index.html')
        _neutral(pg)
        assert pg.evaluate("document.documentElement.getAttribute('data-pl-hud')") == 'ready'
        assert pg.evaluate("window.__hudReady") == 1
        assert pg.locator('#pl-hud .pl-brand').get_attribute('href').endswith('index.html')
        assert pg.locator('#pl-hud [data-pl-slot="modes"]').count() == 1
        assert pg.locator('#pl-random').get_attribute('aria-label') == 'Random file (key r)'
        assert pg.locator('details.pl-about > summary').inner_text() == 'About this build'

        pg.goto(served + '/s/0001.html')
        _neutral(pg)
        pg.wait_for_selector('a.pl-live')
        assert pg.locator('a.pl-live').get_attribute('href') == 'https://example.org/tool/'
        assert pg.locator('#pl-hud a.pl-fly').get_attribute('href').endswith('pilot/?file=0')
        assert pg.locator('#f1 .pl-chip.fly').count() == 1
        pg.evaluate("document.activeElement && document.activeElement.blur && document.activeElement.blur()")
        with pg.expect_navigation():
            pg.keyboard.press('r')
        assert re.search(r'/s/000[12]\.html#f\d+$', pg.url), pg.url
        assert errs == [], errs
    finally:
        ctx.close()
