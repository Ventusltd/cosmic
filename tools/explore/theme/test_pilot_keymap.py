"""Keymap tests for the Pilot / Drone View page (DECLUTTER KEYMAP lane, KEYSTONE-64; UI2 KEYMAP lane, KEYWAY-64).

One registry in core pilot.js, PILOT.key(keys, label, fn, opts), owns every keyboard shortcut. Modules register through it;
core keeps the only document keydown/keyup listeners, throws on a double binding in tests, writes the #keys help line and
sets aria-keyshortcuts from the registry. Regression covered: goto used to swallow M in the capture phase, so the modes
"M cycles views" never ran. The overview picker is now O. Esc stays one binding; modules add back steps with PILOT.back.
UI2: one entry point per feature (DUPLICATES.md): no HUD Go to / Map pills, SAT badge, SS, floating Find substations,
(c) credits button, always-on UKPN / grid / modes status lines or grid Nearest pane. Keys label the command-layer
triggers ([data-p-panel=...]) through aria-keyshortcuts instead.
Static checks run everywhere; browser checks skip without Playwright/Chromium. Builds pilot/ the way inject.py publishes it.
Run: python3 -m pytest -q tools/explore/theme/test_pilot_keymap.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
JS = sorted(HERE.glob('pilot*.js'))
# every module key, with its owner and the element that must carry aria-keyshortcuts (None: no single control)
EXPECT = {
    'g': ('goto', '[data-p-panel="goto"]'), 'o': ('goto', '.p-goto-mapbtn'), 'm': ('modes', '.p-modes-bar'), 'k': ('dark', '.p-dark-btn'),
    'b': ('subfind', '[data-p-panel="subfind"]'), 'u': ('ukpn', '[data-p-panel="ukpn"]'), 'j': ('ukpn', None),
    'n': ('core', '#b-next'), ']': ('core', '#b-next'), 'p': ('core', '#b-prev'), '[': ('core', '#b-prev'),
    'f': ('core', '#p-fast'), 'h': ('core', '#b-card'), 'i': ('core', '#b-hudx'), 'escape': ('core', None),
    'w': ('core', None), 's': ('core', None), 'a': ('core', None), 'd': ('core', None), 'q': ('core', None), 'e': ('core', None),
    'space': ('core', None), 'shift': ('core', None), 'arrowup': ('core', None), 'arrowdown': ('core', None),
    'arrowleft': ('core', None), 'arrowright': ('core', None),
}


# ---------------------------------------------------------------- static (no browser)
def test_one_document_key_listener_only_in_core():
    pat = re.compile(r"\b(?:D|document|W\.document)\.addEventListener\(\s*['\"]key(?:down|up|press)['\"]")
    hits = {p.name: len(pat.findall(p.read_text(encoding='utf-8'))) for p in JS}
    hits = {k: v for k, v in hits.items() if v}
    assert hits == {'pilot.js': 2}, f'document key listeners outside the core keymap (or missing keydown/keyup in core): {hits}'


def test_no_capture_phase_key_swallowing():
    # document / window capture listeners would run before the keymap and could swallow its keys (the old goto M bug).
    # A capture listener on a module's own element (a sheet catching Esc before its own fields) is allowed.
    pat = re.compile(r"\b(?:D|document|W|window)\.addEventListener\(\s*['\"]key(?:down|up|press)['\"](?:[^()]|\([^()]*\))*?,\s*(?:true|\{[^}]*capture\s*:\s*true)")
    for p in JS:
        s = p.read_text(encoding='utf-8')
        assert not pat.search(s), f'{p.name}: capture-phase document/window key listener'


def test_help_line_and_labels_are_not_hand_written():
    html = (HERE / 'pilot.html').read_text(encoding='utf-8')
    m = re.search(r'<p id="keys"[^>]*>(.*?)</p>', html, re.S)
    assert m is not None and m.group(1).strip() == '', '#keys must be empty in pilot.html: pilot.js generates it'
    for p in JS + [HERE / 'pilot.html']:
        s = p.read_text(encoding='utf-8')
        assert not re.search(r"\((?:[A-Z]|Shift\+[A-Z])\)[\"']", s), f'{p.name}: hard-coded key hint "(X)" in a label; use aria-keyshortcuts from PILOT.key'


def _src(name):
    return (HERE / name).read_text(encoding='utf-8')


def test_duplicate_entry_points_are_gone_at_source():
    """DUPLICATES.md: each feature keeps one entry point; the command layer (sheet / categories) lists the panels."""
    gone = {
        'pilot-goto.js': ["'top:goto'", 'p-goto-open', 'class="pbtn p-goto-map"'],           # HUD Go to + Map pill
        'pilot-subfind.js': ["'top:subfind'", 'p-subfind-hudbtn'],                          # floating Find substations
        'pilot-subfind.css': ['p-subfind-hudbtn'],
        'pilot-ukpn.js': ["'right:ukpn'", 'p-ukpn-hudbtn', 'Nearest UKPN secondary <b>'],    # SS + always-on nearest line
        'pilot-ukpn.css': ['p-ukpn-hudbtn'],
        'pilot-modes.js': ['p-modes-cr"', 'data-p-credits'],                                   # (c) button: Credits is one panel
        'pilot.html': ['id="h-sat"'], 'pilot.css': ['#h-sat'], 'pilot.js': ["$('h-sat')"],   # SAT badge
        'pilot-grid.js': ["'near:Nearest'", 'p-grid-nres', '<span>Grid: '],                  # grid Nearest pane + nearest line
    }
    left = {f: [t for t in toks if t in _src(f)] for f, toks in gone.items()}
    left = {f: t for f, t in left.items() if t}
    assert not left, f'duplicate entry points still in the source: {left}'
    assert "P.hud('status:ukpn', esc(t))" in _src('pilot-ukpn.js'), 'the UKPN status slot keeps its load error'
    assert "PILOT.panel('credits'" in _src('pilot-modes.js'), 'Credits stays one panel'
    assert "CREDIT.off" in _src('pilot.js'), 'a SAT failure still speaks (credit line "Imagery offline", not a badge)'


def test_every_module_key_is_registered_through_the_keymap():
    calls = {p.name: re.findall(r"\bP(?:ILOT)?\.key\(\s*(\[[^\]]*\]|'[^']*')", p.read_text(encoding='utf-8')) for p in JS}
    keys = set()
    for v in calls.values():
        for a in v:
            keys.update(k.lower() for k in re.findall(r"'([^']+)'", a))
    for k in ('g', 'o', 'm', 'k', 'b', 'u', 'j', 'i', 'escape'):
        assert k in keys, f'{k!r} is not bound through PILOT.key'


# ---------------------------------------------------------------- browser
def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
browser_only = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-keymap-'))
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


@pytest.fixture()
def page(served, browser):
    ctx = browser.new_context(viewport={'width': 1366, 'height': 768})
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    # the goto overview fetches OSM tiles even with ?offline=1 (pre-existing, outside this lane): answer them locally
    pg.route(lambda u: not u.startswith(('http://127.0.0.1', 'data:', 'blob:')), lambda r: r.fulfill(status=204, body=''))
    pg.goto(served + '?offline=1', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.keys && PILOT.modules().length > 0')
    pg.wait_for_timeout(800)
    yield pg, errs
    ctx.close()


@browser_only
def test_registry_has_every_key_once_with_its_owner(page):
    pg, errs = page
    reg = pg.evaluate('PILOT.keys()')
    owner = {}
    for b in reg:
        for k in b['keys']:
            assert k not in owner, f'{k!r} bound twice'
            owner[k] = b['owner']
    assert pg.evaluate('PILOT.keys.conflicts()') == []
    for k, (who, _) in EXPECT.items():
        assert owner.get(k) == who, f'key {k!r}: owner {owner.get(k)!r}, want {who!r}'
    assert not errs, errs


@browser_only
def test_double_binding_throws_in_tests_and_warns_otherwise(page):
    pg, errs = page
    assert pg.evaluate('navigator.webdriver') is True
    msg = pg.evaluate("(() => { try { PILOT.key('m', 'clash', () => 0, {owner: 'test'}); return null; } catch (e) { return String(e.message); } })()")
    assert msg and '"m"' in msg and 'modes' in msg and 'test' in msg, msg
    # same-call duplicates are a conflict too
    assert pg.evaluate("(() => { try { PILOT.key(['x', 'x'], 'dup', () => 0); return false; } catch (e) { return true; } })()")
    # non-strict (production): first binding wins, the clash is listed, nothing throws
    pg.evaluate("PILOT.key.strict = false; window.__hit = 0; PILOT.key('k', 'clash', () => { window.__hit++; }, {owner: 'test'}); PILOT.key.strict = null")
    assert any('"k"' in c for c in pg.evaluate('PILOT.keys.conflicts()'))
    assert [b['owner'] for b in pg.evaluate('PILOT.keys()') if 'k' in b['keys']] == ['dark']
    pg.keyboard.press('k')
    assert pg.evaluate('window.__hit') == 0
    assert not errs, errs


@browser_only
def test_m_cycles_views_and_o_opens_the_overview(page):
    pg, errs = page
    before = pg.evaluate('PILOT.mode()')
    pg.keyboard.press('m')
    after = pg.evaluate('PILOT.mode()')
    assert after != before, f'M must cycle the views (was swallowed by goto): {before} -> {after}'
    ov = pg.locator('.p-goto-ov')
    assert ov.count() == 0 or ov.first.is_hidden(), 'M must not open the overview picker any more'
    pg.keyboard.press('o')
    assert pg.locator('.p-goto-ov').first.is_visible(), 'O opens the overview picker'
    mode = pg.evaluate('PILOT.mode()')
    pg.keyboard.press('m')                       # global keys stay quiet while the modal overview has focus
    assert pg.evaluate('PILOT.mode()') == mode
    pg.keyboard.press('Escape')                  # Esc closes only the overview; core Esc must not also leave the page
    pg.wait_for_timeout(200)
    assert pg.locator('.p-goto-ov').first.is_hidden()
    assert pg.url.split('?')[0].endswith('/pilot/index.html'), f'Esc in the overview navigated away: {pg.url}'
    assert not errs, errs


@browser_only
def test_escape_runs_module_back_steps_first(page):
    pg, errs = page
    pg.evaluate("(() => { window.__b = []; window.__off = PILOT.back(function () { window.__b.push(1); return true; }); })()")
    pg.evaluate('PILOT.openPanel("credits")'); pg.wait_for_timeout(100)
    pg.keyboard.press('Escape')
    assert pg.evaluate('__b.length') == 1 and pg.evaluate('PILOT.openPanelName()') == 'credits', 'a back step that returns true stops core Esc'
    pg.evaluate('__off()')
    pg.keyboard.press('Escape'); pg.wait_for_timeout(100)
    assert pg.evaluate('__b.length') == 1 and pg.evaluate('PILOT.openPanelName()') is None, 'removed back step: core Esc closes the panel'
    assert pg.url.split('?')[0].endswith('/pilot/index.html')
    assert not errs, errs


@browser_only
def test_no_duplicate_controls_or_status_lines_at_rest(page):
    pg, errs = page
    pg.wait_for_timeout(1200)
    r = pg.evaluate('''(() => ({
      dup: [...document.querySelectorAll('.p-goto-open, .p-goto-map, #h-sat, .p-subfind-hudbtn, .p-ukpn-hudbtn, .p-modes-cr, [data-p-credits]')].map(e => e.className || e.id),
      rows: [...document.querySelectorAll('.p-hud-sub[data-key]')].filter(e => !e.hidden && e.textContent.trim()).map(e => [e.getAttribute('data-key'), e.textContent.trim()]),
      credits: PILOT.panels().filter(p => p.name === 'credits').length }))()''')
    assert not r['dup'], f"duplicate controls on the page: {r['dup']}"
    rows = dict(r['rows'])
    assert 'ukpn' not in rows and 'subfind' not in rows, f'nearest / button rows at rest: {rows}'   # core #h-near is the one nearest line
    assert 'Grid:' not in rows.get('grid', ''), rows
    assert not re.search(r'\bz\d+\b|loading', rows.get('modes', '')), rows                     # view status only when it matters
    assert r['credits'] == 1, 'Credits is one panel, listed by the command layer'
    assert not errs, errs


@browser_only
def test_keys_are_ignored_while_typing(page):
    pg, errs = page
    pg.keyboard.press('g')
    q = pg.locator('#p-goto-q')
    q.wait_for(state='visible')
    pg.wait_for_timeout(100)
    before = pg.evaluate('PILOT.mode()')
    q.focus(); pg.keyboard.type('mkbu')
    assert q.input_value().endswith('mkbu')
    assert pg.evaluate('PILOT.mode()') == before
    assert not errs, errs


@browser_only
def test_help_line_and_aria_keyshortcuts_come_from_the_registry(page):
    pg, errs = page
    txt = pg.evaluate("document.getElementById('keys').textContent")
    want = pg.evaluate("PILOT.keys().filter(b => b.help && b.label).map(b => b.caps + ' ' + b.label)")
    for part in want:
        assert part in txt, f'#keys is missing {part!r}: {txt!r}'
    for cap in ('G go to', 'O overview map', 'M cycle views', 'K dark grid', 'B find substations', 'U UKPN secondaries', 'J next nearest', 'I flight details', 'Esc back'):
        assert cap in txt, f'#keys is missing {cap!r}'
    for k, (_, sel) in EXPECT.items():
        if not sel:
            continue
        got = pg.evaluate(f"(() => {{ const e = document.querySelector({sel!r}); return e && e.getAttribute('aria-keyshortcuts'); }})()")
        if got is None and pg.locator(sel).count() == 0:
            continue                             # control not built in this layout; the registry still binds the key
        aria = k.upper() if len(k) == 1 else k
        assert got and aria in got.split(' '), f'{sel}: aria-keyshortcuts {got!r} lacks {aria!r}'
    assert not errs, errs
