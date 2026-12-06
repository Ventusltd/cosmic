"""Browser tests for the Pilot command sheet (theme/pilot-sheet.js + .css, declutter lane SHEET, GANGWAY-46).

Drone View UI v2 (UI2-LEAD): one bottom row of five category buttons, GO | VIEW | SUBS | GRID | MORE (GridAtlas mobile
row style). Each opens the one sheet showing its own groups: GO search with Go to merged in and Places (previous/card/next),
VIEW (MAP/SAT/STREET, RELIEF, DARK + chips), SUBS (Find substations with the UKPN switch and site list inside it, UKPN),
GRID (Grid, Vicinity, REPD sites, Lightning), MORE (other panels, Credits). Only one panel is open at a time; Escape steps
back to the category view, then closes and returns focus to the category button.

Builds pilot/ the way inject.py publishes it into a temp site, serves it on 127.0.0.1 with ?offline=1 and aborts every
non-local request. Needs the SHEET core patch in pilot.js (PILOT.panelTabs / hudRoute / panels). Skips without
Playwright/Chromium or without pilot-sheet.js. Screenshots: $PILOT_SHOTS (default /tmp/vk/declutter/build/sheet/shots).
Theme dir: this file's folder when it holds inject.py, else $PILOT_THEME.
Run: python3 -m pytest -q tools/explore/theme/test_pilot_sheet.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, os, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/home/claude/cosmic/tools/explore/theme'))
SHOTS = Path(os.environ.get('PILOT_SHOTS', '/tmp/vk/declutter/build/sheet/shots'))
SIZES = [(390, 844), (1366, 768)]
IDS = ['390x844', '1366x768']
TAP = 43.5


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
READY = (THEME / 'pilot-sheet.js').is_file() and 'panelTabs' in (THEME / 'pilot.js').read_text(encoding='utf-8')
pytestmark = pytest.mark.skipif(CH is None or not READY, reason='Playwright, pilot-sheet.js or the SHEET core patch unavailable')


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject_sheet', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-sheet-test-'))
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


JS = r'''window.__ps = {
  vis: e => { if (!e) return false; const s = getComputedStyle(e), r = e.getBoundingClientRect();
    return s.display !== 'none' && s.visibility !== 'hidden' && +s.opacity > 0 && r.width > 0 && r.height > 0 && !e.closest('[hidden]'); },
  box: e => e.getBoundingClientRect(),
  ctrls: (root) => [...(root || document).querySelectorAll('button, a[href], input, select, [role=button]')].filter(__ps.vis),
  id: e => e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).join('.') : '') + (e.textContent ? '[' + e.textContent.trim().slice(0, 18) + ']' : ''),
  top: e => { const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; const t = document.elementFromPoint(x, y); return !!t && (t === e || e.contains(t)); },
};'''


def _open(browser, url, w, h, reduced=True):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900,
                              reduced_motion='reduce' if reduced else 'no-preference')
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(url + '?offline=1', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.sheet && document.getElementById("p-cat-go")')
    pg.wait_for_timeout(400)
    pg.evaluate(JS)
    return ctx, pg, errs


def _shot(pg, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(SHOTS / f'{name}.png'))


CATS = ['go', 'view', 'subs', 'grid', 'more']


def _toggle(pg, cat='go'):
    pg.click(f'#p-cat-{cat}'); pg.wait_for_timeout(200)


def _row(pg, name):
    pg.click(f'#p-sheet [data-p-panel="{name}"]:visible'); pg.wait_for_timeout(200)


def _shown_bodies(pg):
    return pg.evaluate('[...document.querySelectorAll("#p-sheet .p-pbody")].filter(b => !b.hidden).length')


# ---------------------------------------------------------------- at rest: one button, no rows of commands

@pytest.mark.parametrize('w,h', SIZES, ids=IDS)
def test_rest_one_category_row_no_command_rows(served, browser, w, h):
    ctx, pg, errs = _open(browser, served, w, h)
    _shot(pg, f'rest-{w}x{h}')
    r = pg.evaluate('''(() => { const A = __ps, v = s => [...document.querySelectorAll(s)].filter(A.vis).map(A.id);
      const cats = [...document.querySelectorAll('[data-p-cat]')];
      return { tabs: v('#p-tabs .pbtn'), gone: v('.p-subfind-hudbtn, .p-ukpn-hudbtn, .p-goto-open, .p-goto-map, .p-modes-bar, .p-dark-row, #b-prev, #b-next, #b-card'),
        cats: cats.map(t => { const b = A.box(t); return { id: t.getAttribute('data-p-cat'), zone: t.closest('[data-p-zone]') && t.closest('[data-p-zone]').getAttribute('data-p-zone'),
          ctl: t.getAttribute('aria-controls'), exp: t.getAttribute('aria-expanded'), text: t.textContent, size: [b.width, b.height],
          inView: b.right <= innerWidth && b.bottom <= innerHeight && b.left >= 0, onTop: A.top(t), y: Math.round(b.top) }; }),
        tabbed: PILOT.panels().filter(p => p.tab).map(p => p.name), panels: PILOT.panels().map(p => p.name), layers: v('[data-p-sheet-toggle]').filter(i => /LAYERS/.test(i)) }; })()''')
    assert not r['tabs'] and not r['tabbed'], f'panel tab row still drawn: {r["tabs"]} {r["tabbed"]}'
    assert not r['gone'], f'commands still floating over the map at rest: {r["gone"]}'
    assert [c['id'] for c in r['cats']] == CATS, r['cats']
    assert len({c['y'] for c in r['cats']}) == 1, f'the categories sit in one row: {r["cats"]}'
    for c in r['cats']:
        assert c['zone'] == 'br' and c['ctl'] == 'p-sheet' and c['exp'] == 'false' and c['text'] == c['id'].upper(), c
        assert min(c['size']) >= TAP and c['inView'] and c['onTop'], c
    for n in ('menu', 'goto', 'subfind', 'grid', 'vicinity', 'repd', 'lightning', 'ukpn'):
        assert n in r['panels'], (n, r['panels'])
    hit = pg.evaluate('''(() => { const A = __ps, row = document.getElementById('p-sheet-dock'), t = A.box(row);
      return A.ctrls().filter(e => !row.contains(e)).filter(e => { const b = A.box(e); return b.left < t.right && b.right > t.left && b.top < t.bottom && b.bottom > t.top; }).map(A.id); })()''')
    assert not hit, f'the category row overlaps {hit}'
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- open: every group in one sheet

@pytest.mark.parametrize('w,h', SIZES, ids=IDS)
def test_sheet_holds_every_group(served, browser, w, h):
    ctx, pg, errs = _open(browser, served, w, h)
    seen = {}
    for i, cat in enumerate(CATS):
        tog = pg.locator(f'#p-cat-{cat}'); tog.focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(250)
        _shot(pg, f'sheet-{cat}-{w}x{h}')
        r = pg.evaluate('''(cat) => { const A = __ps, s = document.getElementById('p-sheet'), b = A.box(s), t = document.getElementById('p-cat-' + cat), tb = A.box(t);
          const q = document.getElementById('p-sheet-q');
          const has = sel => [...s.querySelectorAll(sel)].some(A.vis);
          return { vis: A.vis(s), role: s.getAttribute('role'), title: document.getElementById('p-sheet-t').textContent, focusIn: s.contains(document.activeElement),
            exp: [...document.querySelectorAll('[data-p-cat]')].filter(x => x.getAttribute('aria-expanded') === 'true').map(x => x.getAttribute('data-p-cat')),
            toggleClear: tb.top >= b.bottom - 0.5 || tb.right <= b.left + 0.5, toggleTop: A.top(t),
            inView: b.top >= 0 && b.bottom <= innerHeight + 0.5 && b.left >= -0.5 && b.right <= innerWidth + 0.5,
            qFont: parseFloat(getComputedStyle(q).fontSize), qVis: A.vis(q),
            groups: { map: has('[data-p-view="map"]'), sat: has('[data-p-view="sat"]'), highway: has('[data-p-view="highway"]'), relief: !!s.querySelector('[data-p-relief]'),
              dark: has('.p-dark-btn'), find: has('[data-p-panel="subfind"]') || PILOT.openPanelName() === 'subfind', grid: has('[data-p-panel="grid"]'), vicinity: has('[data-p-panel="vicinity"]'),
              repd: has('[data-p-panel="repd"]'), lightning: has('[data-p-panel="lightning"]'), prev: has('#b-prev'), card: has('#b-card'), next: has('#b-next'),
              places: has('[data-p-places]'), credits: has('[data-p-panel="credits"]'), go: has('.p-sheet-go'), subs: has('[data-p-sheet-subs]') },
            dupCopyright: A.vis(s.querySelector('[data-p-credits]')), hide: [...document.querySelectorAll('button')].filter(A.vis).filter(x => /HIDE/.test(x.textContent)).length,
            small: A.ctrls(s).filter(e => Math.min(A.box(e).width, A.box(e).height) < 43.5).map(A.id),
            covered: A.ctrls().filter(e => !s.contains(e) && !e.closest('#p-sheet-dock') && !A.top(e)).map(A.id),
            joy: A.vis(document.getElementById('joy')), fast: A.vis(document.getElementById('p-fast')) }; }''', cat)
        # SUBS opens straight on the nearest list (Find substations), every other category on its home view (B02)
        assert r['vis'] and r['role'] == 'region' and r['title'] == ('Find substations' if cat == 'subs' else cat.upper()) and r['focusIn'], (cat, r)
        assert r['exp'] == [cat] and r['toggleClear'] and r['toggleTop'], (cat, r)
        assert r['inView'], f'{cat}: sheet leaves the viewport'
        assert not r['hide'], 'no separate HIDE control: the category button and the sheet x close it'
        if cat == 'go':
            assert r['qVis'] and r['qFont'] >= 16, r
        assert not r['dupCopyright'], 'the © in the view row duplicates More > Credits'
        assert not r['small'], f'{cat}: controls under 44 px in the sheet: {r["small"]}'
        assert not r['covered'], f'{cat}: controls half-covered by the sheet: {r["covered"]}'
        if w < 900:
            assert not r['joy'] and not r['fast'], 'stick and FAST step aside while the sheet is open on a phone'
        for k, v in r['groups'].items():
            seen[k] = seen.get(k) or v
    missing = [k for k, v in seen.items() if not v]
    assert not missing, f'groups missing from every category: {missing}'
    # owner addendum 8: the OpenStreetMap Street view is gone; VIEW offers Satellite | Grid Highway | Map only
    assert pg.evaluate('''[...document.querySelectorAll('[data-p-view="street"], [data-p-mode="street"]')].filter(__ps.vis).length''') == 0
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- one panel at a time, back, Escape, focus

@pytest.mark.parametrize('w,h', SIZES, ids=IDS)
def test_one_panel_at_a_time_back_and_escape(served, browser, w, h):
    ctx, pg, errs = _open(browser, served, w, h)
    for name, title in (('grid', 'Grid'), ('vicinity', 'Vicinity'), ('repd', 'REPD sites'), ('lightning', 'Lightning')):
        if pg.evaluate('PILOT.openPanelName()') is None:
            _toggle(pg, 'subs' if name == 'vicinity' else 'grid')
        elif name == 'vicinity':
            _toggle(pg, 'subs')
        _row(pg, name)
        st = pg.evaluate('({ t: document.getElementById("p-sheet-t").textContent, open: PILOT.openPanelName(), back: __ps.vis(document.querySelector(".p-sheet-back")) })')
        assert st['open'] == name and st['t'] == title and st['back'], (name, st)
        assert _shown_bodies(pg) == 1, f'{name}: more than one panel body shown'
        if name == 'grid':
            _shot(pg, f'sheet-grid-{w}x{h}')
        pg.click('.p-sheet-back'); pg.wait_for_timeout(150)
        assert pg.evaluate('PILOT.openPanelName()') == 'menu'
        if name == 'vicinity':
            assert pg.get_attribute('#p-cat-subs', 'aria-expanded') == 'true', 'Vicinity lives under SUBS'
            _toggle(pg, 'grid')
    _row(pg, 'repd')
    pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
    assert pg.evaluate('PILOT.openPanelName()') == 'menu', 'Escape from a panel steps back to the home view first'
    pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
    assert pg.evaluate('PILOT.openPanelName()') is None
    assert pg.get_attribute('#p-cat-grid', 'aria-expanded') == 'false'
    assert pg.evaluate('document.activeElement && document.activeElement.id') == 'p-cat-grid', 'focus returns to the category button'
    # the category button closes whatever of its own is open; another category switches the sheet
    _toggle(pg, 'grid'); _row(pg, 'grid'); _toggle(pg, 'grid')
    assert pg.evaluate('PILOT.openPanelName()') is None
    _toggle(pg, 'grid'); _toggle(pg, 'view')
    assert pg.evaluate('PILOT.openPanelName()') == 'menu' and pg.get_attribute('#p-cat-view', 'aria-expanded') == 'true'
    assert pg.get_attribute('#p-cat-grid', 'aria-expanded') == 'false'
    pg.mouse.click(w // 2, int(h * 0.3)); pg.wait_for_timeout(200)
    assert pg.evaluate('PILOT.openPanelName()') is None
    assert not errs, errs
    ctx.close()


def test_panel_opened_from_outside_closes_straight_to_map(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844)
    pg.mouse.click(200, 400)                      # focus the page, outside the sheet
    pg.keyboard.press('b'); pg.wait_for_timeout(200)
    assert pg.evaluate('PILOT.openPanelName()') == 'subfind'
    assert pg.get_attribute('#p-cat-subs', 'aria-expanded') == 'true', 'SUBS shows its sheet is open whatever opened it'
    pg.locator('#p-sheet-t').focus(); pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
    assert pg.evaluate('PILOT.openPanelName()') is None
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- Find substations: UKPN inside it

@pytest.mark.parametrize('w,h', SIZES, ids=IDS)
def test_find_substations_holds_ukpn_switch_and_list(served, browser, w, h):
    ctx, pg, errs = _open(browser, served, w, h)
    _toggle(pg, 'subs')                                  # SUBS opens Find substations itself (B02)
    pg.wait_for_function('PILOT.openPanelName() === "subfind"', timeout=3000)
    _shot(pg, f'sheet-find-{w}x{h}')
    r = pg.evaluate('''(() => { const A = __ps, x = document.querySelector('#p-sheet .p-sheet-find-x'), u = x && x.querySelector('[data-p-sheet-ukpn]');
      return { title: document.getElementById('p-sheet-t').textContent, x: !!x && A.vis(x), u: !!u && A.vis(u), pressed: u && u.getAttribute('aria-pressed'),
        layer: PILOT.layer('ukpn') ? PILOT.layer('ukpn').visible !== false : null, list: A.vis(x && x.querySelector('[data-p-panel="ukpn"]')),
        form: A.vis(document.getElementById('p-subfind-q')), qFont: parseFloat(getComputedStyle(document.getElementById('p-subfind-q')).fontSize),
        kv: [...document.querySelectorAll('[data-p-subfind-kv]')].filter(A.vis).length, radius: [...document.querySelectorAll('[data-p-subfind-r]')].filter(A.vis).length,
        filt: A.vis(document.querySelector('[data-p-subfind-act="filters"]')), focus: document.activeElement && document.activeElement.id }; })()''')
    assert r['title'] == 'Find substations' and r['x'] and r['u'] and r['list'] and r['form'], r
    assert r['kv'] >= 3 and (r['radius'] >= 2 or r['filt']) and r['qFont'] >= 16, r   # phones fold the radius chips behind Filter
    assert r['focus'] != 'p-subfind-q', 'SUBS must not raise the phone keyboard'
    assert r['pressed'] == ('true' if r['layer'] else 'false'), r
    pg.click('#p-sheet [data-p-sheet-ukpn]'); pg.wait_for_timeout(150)
    r2 = pg.evaluate('({ layer: PILOT.layer("ukpn").visible !== false, pressed: document.querySelector("[data-p-sheet-ukpn]").getAttribute("aria-pressed"), own: (document.querySelector(".p-ukpn-acts [aria-pressed]") || {}).getAttribute && document.querySelector(".p-ukpn-acts [aria-pressed]").getAttribute("aria-pressed") })')
    assert r2['layer'] != r['layer'] and r2['pressed'] == ('true' if r2['layer'] else 'false'), (r, r2)
    assert r2['own'] in (None, r2['pressed']), 'the UKPN panel\'s own "On map" switch must agree'
    pg.click('#p-sheet .p-sheet-find-x [data-p-panel="ukpn"]'); pg.wait_for_timeout(200)
    assert pg.evaluate('PILOT.openPanelName()') == 'ukpn' and _shown_bodies(pg) == 1
    pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
    assert pg.evaluate('PILOT.openPanelName()') == 'menu'
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- View: the modules' own controls, moved in

def test_view_group_drives_modes_and_dark(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844)
    _toggle(pg, 'view')
    pg.click('#p-sheet [data-p-view="map"]'); pg.wait_for_timeout(150)      # the one view control (WP13)
    assert pg.evaluate('PILOT.mode()') == 'map'
    pg.click('#p-sheet [data-p-view="sat"]'); pg.wait_for_timeout(150)
    assert pg.evaluate('PILOT.mode()') == 'sat'
    pg.click('#p-sheet .p-dark-btn'); pg.wait_for_timeout(200)
    r = pg.evaluate('''({ on: document.documentElement.classList.contains('p-dark-on'), chips: [...document.querySelectorAll('#p-sheet .p-dark-chip')].filter(__ps.vis).length,
        top: [...document.querySelectorAll('#p-hud-top .p-dark-row, #p-hud-top .p-modes-bar')].length, open: PILOT.openPanelName() })''')
    _shot(pg, 'sheet-dark-390x844')
    assert r['on'] and r['chips'] >= 4, r           # 1 / 2 / 5 / 10 km + WIRE, re-rendered inside the sheet
    assert r['top'] == 0, 'DARK re-render must stay in the sheet, not come back to the HUD'
    assert r['open'] == 'menu', 'a View choice keeps the sheet open'
    pg.click('#p-sheet .p-dark-btn'); pg.wait_for_timeout(150)
    assert not pg.evaluate("document.documentElement.classList.contains('p-dark-on')")
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- search: Go to merged in

def test_search_goes_to_a_coordinate_and_subs_finds_nearest(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844)
    _toggle(pg)
    pg.fill('#p-sheet-q', '51.5, -0.12'); pg.click('.p-sheet-go'); pg.wait_for_timeout(600)
    r = pg.evaluate('({ open: PILOT.openPanelName(), goto: (document.getElementById("p-goto-q") || {}).value, st: (document.querySelector(".p-goto-status") || {}).textContent })')
    assert r['goto'] == '51.5, -0.12', r
    assert r['open'] is None or r['open'] == 'goto', r          # a direct hit flies and closes; otherwise results show in Go to
    _toggle(pg) if pg.evaluate('PILOT.openPanelName()') is None else None
    if pg.evaluate('PILOT.openPanelName()') != 'menu':
        pg.click('.p-sheet-back'); pg.wait_for_timeout(150)
    pg.fill('#p-sheet-q', ''); pg.click('[data-p-sheet-subs]'); pg.wait_for_timeout(300)
    r = pg.evaluate('({ open: PILOT.openPanelName(), q: document.getElementById("p-subfind-q").value, near: PILOT.subfind.state().near })')
    # empty SUBS lists the nearest round the view, and never types the view's raw coordinates into the box (F03, B02)
    assert r['open'] == 'subfind' and r['q'] == '' and r['near'] is True, f'empty SUBS lists nearest to the view: {r}'
    assert not errs, errs
    ctx.close()


def test_pick_on_map_and_typing_never_flies(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844)
    _toggle(pg)
    pg.fill('#p-sheet-q', 'wasd qe'); pg.wait_for_timeout(100)
    assert pg.evaluate('PILOT.openPanelName()') == 'menu', 'typing letters in the search must not trigger flight or module keys'
    # "Pick on map" has one home: the Go to panel (no HUD "Map" pill, UI2 KEYMAP / DUPLICATES.md #2)
    assert pg.locator('.p-goto-map').count() == 0
    pg.evaluate('PILOT.openPanel("goto")'); pg.wait_for_timeout(150)
    assert pg.inner_text('#p-sheet .p-goto-mapbtn') == 'Pick on map'
    pg.click('#p-sheet .p-goto-mapbtn'); pg.wait_for_timeout(200)
    assert pg.evaluate('PILOT.openPanelName()') is None, 'Pick on map closes the sheet for the overview picker'
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- Places and Credits

def test_places_prev_next_card_and_credits(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844)
    if not pg.evaluate('PILOT.places().length > 1'):
        pytest.skip('fewer than two places in places.json')
    assert pg.evaluate("document.body.classList.contains('p-card-off')"), 'the place card is hidden at rest'
    _toggle(pg)
    a = pg.evaluate('document.getElementById("c-name").textContent')
    pg.click('#p-sheet #b-next'); pg.wait_for_timeout(300)
    b = pg.evaluate('document.getElementById("c-name").textContent')
    assert a != b, 'Next place moves on'
    assert pg.evaluate('PILOT.openPanelName()') == 'menu'
    assert pg.inner_text('[data-p-sheet-place]') == b
    pg.evaluate('document.getElementById("card").classList.add("min")')
    pg.click('#p-sheet #b-card'); pg.wait_for_timeout(150)
    assert pg.evaluate('PILOT.openPanelName()') is None and not pg.evaluate('document.getElementById("card").classList.contains("min")'), 'Card shows the card and closes the sheet'
    assert pg.evaluate("!document.body.classList.contains('p-card-off') && __ps.vis(document.getElementById('card'))")
    pg.click('#c-close'); pg.wait_for_timeout(100)
    assert not pg.evaluate("__ps.vis(document.getElementById('card'))"), 'the card closes with its x'
    _toggle(pg, 'more'); _row(pg, 'credits')
    assert pg.evaluate('PILOT.openPanelName()') == 'credits' and _shown_bodies(pg) == 1
    assert 'Terrain' in pg.inner_text('#p-sheet')
    assert not errs, errs
    ctx.close()


def test_reduced_motion_no_running_animations(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, reduced=True)
    _toggle(pg)
    r = pg.evaluate('document.getAnimations().filter(a => a.playState === "running" && a.effect && a.effect.target && a.effect.target.closest && a.effect.target.closest("#p-sheet, #p-sheet-dock")).length')
    assert r == 0
    assert not errs, errs
    ctx.close()
