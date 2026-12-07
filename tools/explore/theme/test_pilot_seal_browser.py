"""Drone View generations in a phone-size headless browser (GV1, PROTECT-1).

The real Drone View page is built with inject.py and published as generations with drone_fast.py (as the workflow
does), served on 127.0.0.1 (every other host aborted), and opened at 390x844 with touch in Chromium, and in WebKit
when Playwright has one here (else that case is skipped and says so; IG5's workflow runs it on GitHub):
  * each generation's preview link starts sealed ("ok") and is that generation (drone_preview.py's own check);
  * the live link serves what the pointer names; going live and rolling back move it, and nothing else changes;
  * one changed byte in a published module is refused by the browser and shown on screen, naming the file, with a
    link to the previous generation; the module does not run.

Run: python3 -m pytest -q tools/explore/theme/test_pilot_seal_browser.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
CI = HERE.parent / 'ci'
SHOTS = Path(tempfile.gettempdir()) / 'pilot-seal-shots'
pytest.importorskip('playwright.sync_api', exc_type=ImportError)   # skip cleanly where ci.sh shims Playwright out


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


df = _load('drone_fast_b', CI / 'drone_fast.py')
dp = _load('drone_preview_b', CI / 'drone_preview.py')
ds = df.seal
inj = _load('inject_seal', HERE / 'inject.py')
CH = next((str(c) for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome'))), None)
SHA_A, SHA_B = 'a' * 40, 'b' * 40
G1, G2 = '202612062300-aaaaaaa', '202612062340-bbbbbbb'


def _build(tmp: Path, name: str, sha: str, edit=None) -> Path:
    ec = tmp / name / 'explore-code'
    ec.mkdir(parents=True)
    (ec / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    inj.sync_pilot(ec, {})
    (ec / 'pilot' / 'build.json').write_text(json.dumps({'sha': sha, 'built_utc': '2026-12-06T23:00:00Z'}))
    if edit:
        edit(ec / 'pilot')
    return ec


@pytest.fixture(scope='module')
def site():
    tmp = Path(tempfile.mkdtemp(prefix='pilot-seal-'))
    one = _build(tmp, 'one', SHA_A)
    df.publish(one, None, None, SHA_A, '2026-12-06T23:00:00Z')

    def edit(p):
        f = p / 'pilot-ticker.js'; f.write_bytes(f.read_bytes() + b'\n/* GV1 test: second generation */\n')
    two = _build(tmp, 'two', SHA_B, edit)
    df.publish(two, one, None, SHA_B, '2026-12-06T23:40:00Z')
    root = tmp / 'served'
    shutil.copytree(two, root / 'explore-code')
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{srv.server_address[1]}/explore-code'

    def deploy(n, ptr):   # one more deploy (same commit as G2) with the pointer; the served site becomes its output
        ec = _build(tmp, f'd{n}', SHA_B, edit)
        r = df.publish(ec, root / 'explore-code', ptr, SHA_B, f'2026-12-07T0{n}:00:00Z')
        shutil.rmtree(root / 'explore-code'); shutil.copytree(ec, root / 'explore-code')
        return r
    yield {'base': base, 'root': root, 'tmp': tmp, 'deploy': deploy}
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


_WEBKIT = {}


def _need(engine):
    """Skip (never error) when this engine cannot start here; asked once per engine, at test time, not collection."""
    if engine not in _WEBKIT:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                getattr(p, engine).launch(**({'executable_path': CH} if CH and engine == 'chromium' else {})).close()
            _WEBKIT[engine] = ''
        except Exception as e:   # noqa: BLE001
            _WEBKIT[engine] = str(e).splitlines()[0][:120] if str(e) else type(e).__name__
    if _WEBKIT[engine]:
        pytest.skip(f'no {engine} in this Playwright install ({_WEBKIT[engine]}); IG5 runs it on GitHub')


ENGINES = ['chromium', 'webkit']


@pytest.mark.parametrize('engine', ENGINES)
def test_each_preview_starts_sealed_on_a_phone(site, engine):
    _need(engine)
    for gen in (G1, G2):
        rec = dp.check(site['base'], gen, (engine,), query='offline=1', shots=SHOTS, executable=CH, local_only=True)
        r = rec[dp.KEYS[engine]]
        assert r['result'] == 'pass', r
        raw = (site['root'] / 'explore-code' / f'pilot-{gen}' / 'manifest.json').read_bytes()
        assert rec['manifest_sha256'] == ds.sha256(raw)


@pytest.mark.parametrize('engine', ENGINES)
def test_live_link_follows_the_pointer_and_rolls_back(site, engine):
    _need(engine)
    from playwright.sync_api import sync_playwright
    ec = site['root'] / 'explore-code'
    ptr = site['tmp'] / f'pilot-live-{engine}.json'
    recs = {}
    for gen in (G1, G2):   # both checked on the phone first: the record is what lets the pointer name them
        recs[gen] = dp.check(site['base'], gen, ('chromium',), query='offline=1', executable=CH, local_only=True)
        recs[gen]['webkit'] = {'result': 'waived', 'by': 'test', 'why': 'this case checks the pointer, not the engine'}
    ds.move(ptr, G1, str(ec), recs[G1])
    seen = []
    with sync_playwright() as p:
        b = getattr(p, engine).launch(**({'executable_path': CH} if CH and engine == 'chromium' else {}))
        for step in ('live', 'rollback'):
            if step == 'live':
                site['deploy'](1, ptr)                 # pointer names G1: the live link serves G1 though G2 is newer
            else:
                ds.move(ptr, G2, str(ec), recs[G2]); ds.move(ptr, None, str(ec))   # G2 live, then roll back
                site['deploy'](2, ptr)
            ctx = b.new_context(**dp.PHONE)
            pg = ctx.new_page()
            pg.route('**/*', lambda r: r.continue_() if '127.0.0.1' in r.request.url else r.abort())
            pg.goto(site['base'] + '/pilot/index.html?offline=1', wait_until='load')
            pg.wait_for_function('document.documentElement.getAttribute("data-dv-seal") === "ok" && !!window.PILOT')
            seen.append(pg.evaluate('document.querySelector(\'meta[name="pilot-generation"]\').content'))
            ctx.close()
        b.close()
    assert seen == [G1, G1], seen   # live G1; then G2 went live and was rolled back to G1
    p = ds.read_pointer(ptr)
    assert (p['generation'], p['previous_generation']) == (G1, G2)
    assert ds.gate(ptr, site['root'] / 'explore-code') == []


@pytest.mark.parametrize('engine', ENGINES)
def test_a_changed_module_is_refused_on_screen(site, engine):
    _need(engine)
    from playwright.sync_api import sync_playwright
    bad = site['tmp'] / f'tampered-{engine}'
    shutil.copytree(site['root'], bad)
    f = bad / 'explore-code' / f'pilot-{G2}' / 'pilot-grid.js'
    f.write_bytes(f.read_bytes().replace(b'(function', b'(function /*x*/', 1))
    assert any('pilot-grid.js: SHA-256 mismatch' in x for x in ds.verify(f.parent))
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(bad))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = getattr(p, engine).launch(**({'executable_path': CH} if CH and engine == 'chromium' else {}))
            ctx = b.new_context(**dp.PHONE); pg = ctx.new_page()
            pg.route('**/*', lambda r: r.continue_() if '127.0.0.1' in r.request.url else r.abort())
            pg.goto(f'http://127.0.0.1:{srv.server_address[1]}/explore-code/pilot-{G2}/index.html?offline=1', wait_until='load')
            pg.wait_for_function('document.documentElement.getAttribute("data-dv-seal") === "failed"', timeout=20000)
            st = pg.evaluate('''() => { const f = document.getElementById('dv-seal-fail'), r = f && f.getBoundingClientRect();
                return { text: f ? f.textContent : '', shown: !!r && r.width > 200 && r.height > 20,
                         link: f && f.querySelector('a') ? f.querySelector('a').getAttribute('href') : '',
                         failed: document.documentElement.getAttribute('data-dv-failed'),
                         gridRan: !!(window.PILOT && window.PILOT.modules && PILOT.modules().some(m => m.name === 'grid')) }; }''')
            SHOTS.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(SHOTS / f'refused-{engine}.png'))
            b.close()
    finally:
        srv.shutdown()
    assert st['failed'] == 'pilot-grid.js' and 'pilot-grid.js' in st['text'] and st['shown'], st
    assert st['link'] == f'../pilot-{G1}/index.html' and not st['gridRan'], st
