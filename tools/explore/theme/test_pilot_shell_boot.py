"""Drone View's shell boots with nothing (SHELL-1 b; owner addendum 65: "make the shell bullet proof").

The shell is the page, the loader and the core: pilot.html, pilot.js, pilot.css and gridnav-core.js (GV1's CORE in
tools/explore/ci/drone_seal.py). Every pilot-<name>.js / .css is a cartridge. With ZERO cartridges the shell alone must:
  * start: body.ready, no uncaught page error, no cartridge registered (PILOT.modules() is empty);
  * fly: holding W (the core's throttle key) moves the camera;
  * draw the dark navigator grid: the core's wire grid (cyan lines on the dark ground, pilot.js drawGrid) is on the canvas.
The page is made the way inject.py makes the real one (pilot_module_html drops the tag of every module that is not on
disk), from a theme folder that holds only the shell, so this also proves no cartridge tag is written by hand.
Phone size, touch, every non-local request aborted, ?offline=1 (no imagery: the grid is the ground).

Run: /tmp/vk/build/bin/brun.sh <ID> python3 -m pytest -q tools/explore/theme/test_pilot_shell_boot.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, os, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/home/claude/cosmic/tools/explore/theme'))
SHELL = ('pilot.html', 'pilot.js', 'pilot.css', 'gridnav-core.js')
CARTRIDGE_TAG = re.compile(r'<script[^>]*\bsrc="pilot-[a-z0-9]+\.js[^"]*"|<link[^>]*\bhref="pilot-[a-z0-9]+\.css[^"]*"')


def _inject():
    spec = importlib.util.spec_from_file_location('inject_shell_boot', THEME / 'inject.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pw = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


def shell_only_page(tmp: Path) -> str:
    """The Pilot page as inject.py writes it from a theme folder that holds only the shell."""
    inj = _inject()
    only = tmp / 'shell-theme'; only.mkdir()
    for n in SHELL:
        shutil.copyfile(THEME / n, only / n)
    return inj.pilot_module_html((only / 'pilot.html').read_text(encoding='utf-8'), only)


def test_shell_only_page_has_no_cartridge_tag(tmp_path):
    page = shell_only_page(tmp_path)
    assert not CARTRIDGE_TAG.search(page), CARTRIDGE_TAG.search(page).group(0)
    assert 'src="pilot.js' in page and 'href="pilot.css' in page and 'src="gridnav-core.js' in page


@pytest.fixture(scope='module')
def served():
    inj = _inject()
    tmp = Path(tempfile.mkdtemp(prefix='pilot-shell-'))
    site = tmp / 'site'; site.mkdir()
    inj.sync_pilot(site, inj.copy_assets(site))
    (site / 'pilot' / 'index.html').write_text(shell_only_page(tmp), encoding='utf-8')
    for f in (site / 'pilot').glob('pilot-*.*'):   # the cartridges are not even on the server
        f.unlink()
    (site / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


# share of sampled ground pixels that are the grid's cyan (G and B well above R), and of dark ground pixels
GRID_JS = '''() => { const c = document.getElementById('pv'), g = c.getContext('2d'), w = c.width, h = c.height;
  const d = g.getImageData(0, Math.floor(h * 0.55), w, Math.floor(h * 0.4)).data; let cyan = 0, dark = 0, n = 0;
  for (let i = 0; i < d.length; i += 4 * 7) { n++; const r = d[i], gg = d[i + 1], b = d[i + 2];
    if (gg > r + 12 && b > r + 12) cyan++; if (r < 24 && gg < 40 && b < 48) dark++; }
  return { cyan: cyan / n, dark: dark / n, w: w, h: h }; }'''


@pw
def test_shell_alone_starts_flies_and_draws_the_dark_navigator_grid(served):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        ctx = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
        ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
        pg = ctx.new_page(); errs, asked = [], []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('request', lambda r: asked.append(r.url))
        pg.goto(served + '?offline=1')
        pg.wait_for_function("document.body.classList.contains('ready')", timeout=30000)
        mods = pg.evaluate('window.PILOT.modules()')
        pg.wait_for_timeout(1500)   # fixed-wait: the window in which the shell alone must ask for no cartridge (a negative: nothing to wait for)
        grid = pg.evaluate(GRID_JS)
        x0 = pg.evaluate('[PILOT.cam.x, PILOT.cam.y]')
        pg.keyboard.down('w'); pg.wait_for_timeout(1800); pg.keyboard.up('w')   # fixed-wait: W is held for 1.8 s; the hold is the input, as a person's
        x1 = pg.evaluate('[PILOT.cam.x, PILOT.cam.y]')
        b.close()
    assert not errs, errs
    assert mods == [], f'cartridges registered with no cartridge on the page: {mods}'
    assert not [u for u in asked if re.search(r'/pilot-[a-z0-9]+\.(js|css)', u)], 'the shell asked for a cartridge'
    moved = ((x1[0] - x0[0]) ** 2 + (x1[1] - x0[1]) ** 2) ** 0.5
    assert moved > 5, f'holding W moved the camera only {moved:.1f} m'
    assert grid['dark'] > 0.5, f'the ground is not dark: {grid}'
    assert grid['cyan'] > 0.004, f'no navigator grid lines on the ground: {grid}'
