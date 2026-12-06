"""Static tests for the Pilot / Drone View page and its modules (Pilot-200, W10 CAPSTAN-41).

Module contract: theme/pilot.js exposes window.PILOT; each workstream ships theme/pilot-<name>.js (+ optional .css),
tagged into pilot/index.html by inject.py (pilot_modules / pilot_module_html). These checks need no browser.
Run: python3 -m pytest -q tools/explore/theme/test_pilot_static.py
"""
from __future__ import annotations

import importlib.util, re, shutil, subprocess, tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
PILOT_HTML, PILOT_JS = HERE / 'pilot.html', HERE / 'pilot.js'
MOD_RE = re.compile(r'^pilot-([a-z0-9]+)\.(js|css)$')
MODULES = sorted(p for p in HERE.iterdir() if MOD_RE.match(p.name))
MOD_JS = [p for p in MODULES if p.suffix == '.js']
MOD_CSS = [p for p in MODULES if p.suffix == '.css']
ALL_JS = [PILOT_JS] + MOD_JS

# Every external host the Pilot page may contact, with why. A new host must be reviewed and added here.
ALLOWED_HOSTS = {
    'server.arcgisonline.com': 'Esri World Imagery (SAT mode)',
    'doi.org': 'citation in a comment only (WMM2025 report, vendored SatNav compass); never fetched',
    's3.amazonaws.com': 'AWS Terrain Tiles (elevation)',
    'api.postcodes.io': 'postcode / place search (GridAtlas geocoder lane 1)',
    'nominatim.openstreetmap.org': 'address search (GridAtlas geocoder lane 2)',
    'tile.openstreetmap.org': 'OpenStreetMap standard tiles (GO overview map only; no longer a Map style, owner addendum 8)',
    'www.openstreetmap.org': 'OpenStreetMap copyright link (attribution)',
    'ventusltd.github.io': 'GridAtlas published data (photon rule: stream, never copy)',
    'gridatlas.globalgrid2050.com': 'GridAtlas on its own domain (same published data)',
    'raw.githubusercontent.com': 'estate published data files',
    'basemaps.cartocdn.com': 'CARTO basemap: Map Dark = dark_all as GridAtlas uses it (map-view.mjs), Map Light = light_all for comparison (owner addenda 6 and 8)',
    'router.project-osrm.org': 'OSRM public router (SatNav road routing, as the simulator uses)',
    'opendata.arcgis.com': 'ArcGIS open-data hosting (credit links)',
    'ukpowernetworks.opendatasoft.com': 'UKPN Open Data (credit link)',
    'www.gov.uk': 'REPD source (credit link)',
    'creativecommons.org': 'licence link (credit)',
    'www.esri.com': 'Esri credit link',
    'github.com': 'source links',
    'globalgrid2050.com': 'Pipeline News site link (estate homepage domain)',
    'code.globalgrid2050.com': 'Explore Code itself (section links), cosmic custom domain',
    'carto.com': 'CARTO attributions link',
    'www.arcgis.com': 'Esri World Imagery item page (credit link)',
    'registry.opendata.aws': 'AWS Terrain Tiles registry page (credit link)',
}
RELIGIOUS = re.compile(r'\b(god|gods|goddess|holy|divine|sacred|temple|church|prayer|pray|blessed|heaven|hell|deity|worship|scripture)\b', re.I)
MAX_FILE_BYTES = 300_000  # photon rule: no bundled datasets in cosmic


def _inject():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def _lazy(html: str) -> set[str]:
    return set(re.findall(r'<meta name="pilot-lazy" content="pilot-([a-z0-9]+)\.js', html))


def _strip_comments(js: str) -> str:
    return re.sub(r'/\*.*?\*/', '', js, flags=re.S)


# ---------------------------------------------------------------- page wiring
def test_page_has_module_markers_once_in_contract_order():
    html = PILOT_HTML.read_text()
    assert html.count('<!--pilot-module-css-->') == 1 and html.count('<!--pilot-module-js-->') == 1
    i_css, i_mcss = html.index('href="pilot.css"'), html.index('<!--pilot-module-css-->')
    i_js, i_mjs = html.index('src="pilot.js"'), html.index('<!--pilot-module-js-->')
    assert i_css < i_mcss < html.index('</head>') < i_js < i_mjs < html.index('</body>')
    assert not re.search(r'<(script|link)[^>]+(src|href)="https?://', html), 'no external scripts or styles'
    assert not re.search(r'<script[^>]+\b(defer|async|type="module")', html), 'contract: plain script tags'


def test_source_page_tags_each_module_literally_once_in_order():
    """Literal tags give Explore Code's build the pilot.html -> module edges (SPLICE-73 M1)."""
    inj = _inject()
    html = PILOT_HTML.read_text()
    lazy = _lazy(html)
    for p in MODULES:
        if p.stem[6:] in lazy:   # loaded when first needed (B14): named once in a pilot-lazy meta, never tagged
            assert html.count(f'<meta name="pilot-lazy" content="{p.stem}.js') == 1 and f'"{p.name}"' not in html, p.name
            continue
        pat = rf'<script src="{p.name}"></script>' if p.suffix == '.js' else rf'<link rel="stylesheet" href="{p.name}">'
        assert html.count(pat) == 1, f'{p.name} must be tagged exactly once in pilot.html'
    for ext in ('css', 'js'):
        names = re.findall(rf'(?:href|src)="pilot-([a-z0-9]+)\.{ext}"', html)
        rank = {k: i for i, k in enumerate(inj.PILOT_MODULE_ORDER)}
        assert names == sorted(names, key=lambda k: (rank.get(k, 99), k)), names


def test_inject_tags_every_shipped_module_in_order_and_is_idempotent():
    inj = _inject()
    mods = inj.pilot_modules(HERE)
    names = [n for n, e in mods if e == 'js']
    rank = {n: i for i, n in enumerate(inj.PILOT_MODULE_ORDER)}
    assert names == sorted(names, key=lambda n: (rank.get(n, 99), n))
    assert {p.stem[6:] for p in MOD_JS} == set(names)
    lazy = _lazy(PILOT_HTML.read_text())
    page = inj.pilot_module_html(PILOT_HTML.read_text(), HERE)
    for n in lazy:   # B14: no tag; the meta carries the versioned file pilot-need.js fetches
        assert f'src="pilot-{n}.js' not in page and re.search(rf'<meta name="pilot-lazy" content="pilot-{n}\.js[^"]*" data-js="pilot-{n}\.js\?v=[0-9a-f]{{10}}"', page), n
    names = [n for n in names if n not in lazy]
    for n in names:
        assert re.search(rf'<script src="pilot-{n}\.js\?v=[0-9a-f]{{10}}"></script>', page), n
    pos = [page.index(f'src="pilot-{n}.js') for n in names]
    assert pos == sorted(pos) and all(p > page.index('src="pilot.js') for p in pos)
    for p in MOD_CSS:
        if p.stem[6:] not in lazy:
            assert f'href="{p.name}?v=' in page
    assert 'src="pilot.js?v=' in page and 'href="pilot.css?v=' in page


def test_inject_with_no_modules_and_absent_files(tmp_path):
    inj = _inject()
    (tmp_path / 'pilot.html').write_text(PILOT_HTML.read_text())
    (tmp_path / 'pilot.js').write_text('//p')
    page = inj.pilot_module_html((tmp_path / 'pilot.html').read_text(), tmp_path)
    assert 'pilot-' not in re.sub(r'<!--pilot-module-(css|js)-->', '', page).replace('places.json', '')
    (tmp_path / 'pilot-zeta.js').write_text('//z'); (tmp_path / 'pilot-goto.js').write_text('//g'); (tmp_path / 'pilot-goto.css').write_text('')
    assert inj.pilot_modules(tmp_path) == [('goto', 'css'), ('goto', 'js'), ('zeta', 'js')]


def test_sync_pilot_copies_modules(tmp_path):
    inj = _inject()
    site = tmp_path / 'site'; site.mkdir()
    vers = inj.copy_assets(site)
    inj.sync_pilot(site, vers)
    for p in MODULES:   # B14: the served copy is the source without its comments (pilot_strip.py), never another program
        assert (site / 'pilot' / p.name).read_bytes() == inj.served_bytes(p)
    first = (site / 'pilot' / 'index.html').read_text()
    inj.sync_pilot(site, vers)
    assert (site / 'pilot' / 'index.html').read_text() == first


# ---------------------------------------------------------------- module contract
@pytest.mark.parametrize('path', ALL_JS, ids=lambda p: p.name)
def test_js_parses(path):
    if not shutil.which('node'):
        pytest.skip('node not installed')
    r = subprocess.run(['node', '--check', str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize('path', MOD_JS, ids=lambda p: p.name)
def test_module_shell_follows_contract(path):
    name = path.stem[len('pilot-'):]
    js = _strip_comments(path.read_text())
    head = js.lstrip()[:400]
    assert re.match(r"\(function\s*\(\)\s*\{", head) or head.startswith('(() =>'), 'module must be an IIFE'
    reg = re.search(rf"""\.module\(\s*['"]{name}['"]""", js)
    assert reg, f"registers PILOT.module('{name}', ...)"
    names = set(re.findall(r'(\w+)\s*=\s*(?:\w+\.)?PILOT\b', js)) | {'window.PILOT', r'\w+\.PILOT'}
    alt = '|'.join(n if '\\' in n else re.escape(n) for n in names)
    guard = re.search(rf'if\s*\((?:[^()]*\|\|)?\s*!\s*(?:{alt})\s*\)\s*return', js)
    assert guard and guard.start() < reg.start(), 'returns early when window.PILOT is missing, before registering'
    assert not re.search(r'^\s*(var|let|const|function)\s', js.split('\n', 1)[0]), 'no top-level globals'
    assert 'document.write' not in js and 'eval(' not in js
    assert not re.search(r'<script[^>]+src=|import\s*\(|\bimport\s+[\w{]', js), 'no libraries, CDN or ES modules'


@pytest.mark.parametrize('path', MOD_CSS, ids=lambda p: p.name)
def test_module_css_is_prefixed(path):
    name = path.stem[len('pilot-'):]
    css = re.sub(r'/\*.*?\*/', '', path.read_text(), flags=re.S)
    core = set(re.findall(r'\bid="([\w-]+)"', PILOT_HTML.read_text())) | set(re.findall(r'\bclass="([\w -]+)"', PILOT_HTML.read_text()))
    core = {c for v in core for c in v.split()}
    for sel in re.findall(r'([^{}@;]+)\{', css):
        for tok in re.findall(r'[.#]([a-zA-Z][\w-]*)', re.sub(r'url\([^)]*\)|\d+\.\d+', '', sel)):
            assert tok.startswith(f'p-{name}-') or tok.startswith('p-') or tok in core, f'{path.name}: unprefixed {tok}'


# ---------------------------------------------------------------- rules: hosts, attribution, photon, words, motion
def test_external_hosts_are_allow_listed():
    seen = {}
    for p in ALL_JS + [PILOT_HTML]:
        for h in re.findall(r'https://([a-z0-9.-]+\.[a-z]{2,})', p.read_text()):
            h = re.sub(r'^\{?[a-z]\}?\.', '', h) if h.startswith(('a.', 'b.', 'c.', 'd.')) else h
            seen.setdefault(h, set()).add(p.name)
    bad = {h: sorted(f) for h, f in seen.items() if h not in ALLOWED_HOSTS and not h.endswith('.basemaps.cartocdn.com')}
    assert not bad, f'review and allow-list these hosts: {bad}'


def test_imagery_and_data_hosts_carry_attribution():
    blob = '\n'.join(p.read_text() for p in ALL_JS)
    if 'server.arcgisonline.com' in blob:
        assert 'Esri' in blob
    if 'tile.openstreetmap.org' in blob or 'nominatim.openstreetmap.org' in blob:
        assert 'OpenStreetMap' in blob
    if 'basemaps.cartocdn.com' in blob:
        assert 'CARTO' in blob
    if 'api.postcodes.io' in blob:
        assert re.search(r'postcodes\.io|Ordnance Survey|ONS', blob.replace('https://api.postcodes.io', ''))
    for p in MOD_JS:
        js = p.read_text()
        if 'addLayer(' in js and re.search(r'data\.GA\b|ventusltd\.github\.io/gridatlas', js):
            assert re.search(r'credit\s*:', js), f'{p.name}: data layers must set credit (as GridAtlas gives it)'


def first_load(theme: Path = HERE) -> dict:
    """What a phone downloads before the first picture (B14, INDEX 52), measured on the site inject.py writes: the page
    pilot/index.html, then every style sheet and script it names, in the bytes served (pilot.css, pilot.js,
    gridnav-core.js, each tagged pilot-*.css / .js, and any other tag inject.py puts in the page). Not counted: modules named in a pilot-lazy meta (pilot-need.js fetches them when first needed; listed under
    'lazy'), data files (places.json and the GridAtlas files), the manifest and the icons.
    Before B14 the test summed the source files theme/pilot*.js, .css, .html as they are in the repository, every one
    of them, whether the page loaded it or not, and left out gridnav-core.js (and, until 62cdb35, play.css / play.js)."""
    spec = importlib.util.spec_from_file_location('inject_first_load', theme / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-first-load-'))
    try:
        vers = inj.copy_assets(tmp); inj.sync_pilot(tmp, vers)
        page = tmp / 'pilot' / 'index.html'
        html = page.read_text(encoding='utf-8')
        files = {'pilot/index.html': page.stat().st_size}
        for u in re.findall(r'<script\b[^>]*\bsrc="([^"]+)"|<link rel="stylesheet" href="([^"]+)"', html):
            rel = (u[0] or u[1]).split('?')[0]
            f = (page.parent / rel).resolve()
            files[f.relative_to(tmp.resolve()).as_posix()] = f.stat().st_size
        lazy = {}
        for js, css in re.findall(r'<meta name="pilot-lazy"[^>]*?data-js="([^"?]+)[^"]*"(?:\s+data-css="([^"?]+)[^"]*")?', html):
            for rel in (js, css):
                if rel:
                    lazy['pilot/' + rel] = (page.parent / rel).stat().st_size
        source = sum(p.stat().st_size for p in theme.iterdir() if p.name.startswith('pilot') and p.suffix in ('.js', '.css', '.html'))
        return {'total': sum(files.values()), 'files': files, 'lazy': lazy, 'source_total': source}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_photon_rule_file_sizes():
    for p in HERE.iterdir():
        if p.name.startswith('pilot') and p.is_file():
            if p.name == 'pilot-places.json':   # code places index (pilot.py), pre-existing; capped separately
                assert p.stat().st_size <= 600_000; continue
            assert p.stat().st_size <= MAX_FILE_BYTES, f'{p.name} is {p.stat().st_size} bytes; stream big data from GridAtlas'
    fl = first_load()
    total = fl['total']
    print(f"first load {total} bytes in {len(fl['files'])} files; loaded when needed {sum(fl['lazy'].values())}; sources {fl['source_total']}")
    assert total <= 1_200_000, f'first-load code budget exceeded: {total} (the files: {sorted(fl["files"].items(), key=lambda x: -x[1])[:8]})'


def test_no_religious_terms():
    for p in ALL_JS + MOD_CSS + [PILOT_HTML, HERE / 'pilot.css']:
        m = RELIGIOUS.search(p.read_text())
        assert not m, f'{p.name}: {m.group(0)!r}'


def test_modules_escape_fetched_text():
    for p in MOD_JS:
        js = p.read_text()
        if ('fetchJSON(' in js or 'fetchText(' in js or 'fetch(' in js) and ('innerHTML' in js or 'html:' in js or '.hud(' in js or '.panel(' in js):
            assert re.search(r'\besc\(|\.esc\b|textContent', js), f'{p.name}: fetched text shown as HTML must go through PILOT.esc'


def test_modules_respect_offline_flag():
    for p in MOD_JS:
        js = p.read_text()
        if re.search(r'fetchJSON\(|fetchText\(|\bfetch\(', js):
            assert 'offline' in js, f'{p.name}: must honour PILOT.offline (?offline=1)'


# ---------------------------------------------------------------- places cache clipping (review round 2, item 3)
def _pilot_py():
    spec = importlib.util.spec_from_file_location('pilot_places', HERE / 'pilot.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def test_clip_runs_cuts_each_segment_at_the_radius():
    m = _pilot_py(); c = (52.0, 0.0)
    km = lambda q: m.km(c, (q[1], q[0]))
    # a straight line through the circle with no vertex inside is kept, ending on the circle at both sides
    (run,) = m.clip_runs([[-0.5, 52.0], [0.5, 52.0]], c, 6.0)
    assert len(run) == 2 and all(abs(km(q) - 6.0) < 0.05 for q in run)
    # leaving and re-entering gives two runs, never a chord across the gap
    runs = m.clip_runs([[0, 52], [0.01, 52], [0.5, 52], [0.02, 52.001], [0.03, 52.001]], c, 6.0)
    assert len(runs) == 2 and runs[0][:2] == [[0, 52], [0.01, 52]] and runs[1][-2:] == [[0.02, 52.001], [0.03, 52.001]]
    # fully inside: unchanged; fully outside: nothing
    inside = [[0, 52], [0.01, 52.01], [0.02, 52]]
    assert m.clip_runs(inside, c, 6.0) == [inside]
    assert m.clip_runs([[1, 53], [1.1, 53]], c, 6.0) == []


def test_places_cache_declares_exception():
    import json as _j
    d = _j.loads((HERE / 'pilot-places.json').read_text())
    ce = d.get('cache_exception') or {}
    assert 'derived cache' in ce.get('kind', '') and ce.get('source_release', '').startswith('atlas/releases/')


def test_licence_manifest_rows_and_notices():
    md = (HERE / 'LICENSE-MANIFEST.md').read_text()
    rows = [r.split('|')[1:-1] for r in md.splitlines() if r.startswith('| Ventusltd/')]
    assert len(rows) >= 25
    for repo, commit, path, blob, dst, grant in [[c.strip() for c in r] for r in rows]:
        assert re.fullmatch(r'[0-9a-f]{40}', commit) and re.fullmatch(r'[0-9a-f]{40}', blob), (repo, path)
        f = dst.split(' ')[0].rstrip(';')
        assert (HERE / f).exists(), f
        if grant.startswith('MIT'):
            assert 'Permission is hereby granted' in (HERE / f).read_text(), f'{f}: MIT notice missing'
        if 'CERN' in grant:
            assert 'Ventus Ltd additionally licenses this material under Apache-2.0' in (HERE / f).read_text(), f
