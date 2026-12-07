"""B14: what a phone downloads. No browser.

  1. The served copy (pilot_strip.py, written by inject.py) is the same program as the source: acorn, an independent
     parser, reads both as the same tokens; line numbers are kept; vendored files and licence notices are byte for byte.
  2. pilot-need.js: tagged first among the modules; a module named in a pilot-lazy meta is not tagged, and the
     headless checks (headless/test_need.mjs) show it stays out high, comes in on the way down and draws the same.
Run: python3 -m pytest -q tools/explore/theme/test_pilot_need.py
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def _mod(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


S = _mod('pilot_strip_t', 'pilot_strip.py')
JS = sorted(p for p in HERE.glob('pilot*.js'))
CSS = sorted(p for p in HERE.glob('pilot*.css'))
PAGE = (HERE / 'pilot.html').read_text(encoding='utf-8')
LAZY = re.findall(r'<meta name="pilot-lazy" content="(pilot-([a-z0-9]+)\.js) (below|above) (\d+)">', PAGE)


# ---------------------------------------------------------------- 1. the served copy
def test_served_scripts_are_the_same_program():
    if not shutil.which('node'):
        pytest.skip('node not installed')
    tmp = Path(tempfile.mkdtemp(prefix='pilot-strip-'))
    try:
        args = []
        for p in JS:
            o = tmp / p.name; o.write_bytes(S.served(p)); args += [str(p), str(o)]
        r = subprocess.run(['node', str(HERE / 'strip_check.mjs'), *args], capture_output=True, text=True, timeout=240)
        if r.returncode == 2:
            pytest.skip(r.stdout.strip())
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
        assert f'{len(JS)} passed, 0 failed' in r.stdout, r.stdout[-2000:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_line_numbers_kept():
    for p in JS + CSS:
        assert S.served(p).count(b'\n') == p.read_bytes().count(b'\n'), p.name


def test_vendored_files_served_whole():
    whole = S.vendored_whole(HERE)
    for name in ('pilot-estate.js', 'pilot-compass.js', 'pilot-stick.js', 'pilot-dark.js', 'pilot-vicinity.js', 'pilot-lightning.js'):
        if (HERE / name).is_file():
            assert name in whole, f'{name} holds code vendored verbatim (LICENSE-MANIFEST.md) and must be served whole'
    if (HERE / 'pilot-pylons.js').is_file():
        assert 'pilot-pylons.js' in whole
    for name in whole:
        p = HERE / name
        if p.is_file():
            assert S.served(p) == p.read_bytes(), name


def test_licence_notices_kept_byte_for_byte():
    for p in JS + CSS:
        src, out = p.read_text(encoding='utf-8'), S.served(p).decode('utf-8')
        for c in re.findall(r'/\*.*?\*/', src, flags=re.S):
            if S.KEEP_RE.search(c):   # a block comment carrying a notice
                assert c in out, f'{p.name}: a licence or copyright comment was not kept: {c[:80]!r}'


def test_served_style_sheets_keep_every_rule():
    norm = lambda s: re.sub(r'\s+', ' ', re.sub(r'/\*.*?\*/', ' ', s, flags=re.S)).strip()
    for p in CSS:
        assert norm(S.served(p).decode('utf-8')) == norm(p.read_text(encoding='utf-8')), p.name


@pytest.mark.parametrize('src,want', [
    ('a = b / c; // x\nd = /\\/\\/[/*]/g.test(e) /* y */ ;', 'a = b / c;\nd = /\\/\\/[/*]/g.test(e) ;'),
    ("var s = '/* not */', t = \"// not\";", "var s = '/* not */', t = \"// not\";"),
    ('x = `a ${ /* c */ y + `/* ${z} */` } //b`; // c', 'x = `a ${ y + `/* ${z} */` } //b`;'),
    ('if (a) return /re/.source;\n  f(a) / 2 / g', 'if (a) return /re/.source;\nf(a) / 2 / g'),
    ('a\n/* one\n two */\n++b', 'a\n\n\n++b'),
    ('/*! keep */\n/* Licence: Apache-2.0 */ x', '/*! keep */\n/* Licence: Apache-2.0 */ x'),
])
def test_tokenizer_cases(src, want):
    assert S.strip_js(src) == want


def test_unfollowable_source_is_served_whole(tmp_path):
    p = tmp_path / 'pilot-bad.js'; p.write_text('var a = "open\n// rest\n')
    assert S.served(p, tmp_path) == p.read_bytes()


def test_page_comments_out_markers_kept():
    out = S.strip_html(PAGE)
    assert '<!--pilot-module-css-->' in out and '<!--pilot-module-js-->' in out
    assert re.sub(r'<!--pilot-module-(css|js)-->', '', out).count('<!--') == 0


# ---------------------------------------------------------------- 2. the loader
def test_need_loads_right_after_budget():
    # pilot-budget.js first (its fetch gate wraps every module: test_pilot_hwy_perf.py), then the loader, before any
    # other module, so PILOT.need exists for all of them
    i = PAGE.index('<script src="pilot-budget.js"></script>')
    assert PAGE[i:].split('\n')[1] == '<script src="pilot-need.js"></script>'
    assert PAGE.count('pilot-need.js') == 1


def test_lazy_modules_are_files_and_not_tagged():
    for js, name, how, m in LAZY:
        assert (HERE / js).is_file(), js
        assert f'<script src="{js}"></script>' not in PAGE, f'{js} is named lazy but also tagged'
        if name == 'pylons':   # its towers first show below 2,500 m (pilot.js lodOf: level 1); fetched before that
            assert how == 'below' and int(m) >= 2500


def test_lazy_modules_not_in_the_served_page_tags():
    inj = _mod('inject_need', 'inject.py')
    page = inj.pilot_module_html(PAGE, HERE)
    for js, name, how, m in LAZY:
        assert f'src="{js}' not in page
        assert re.search(rf'<meta name="pilot-lazy" content="{re.escape(js)} {how} {m}" data-js="{re.escape(js)}\?v=[0-9a-f]{{10}}"', page)


def test_offline_pack_keeps_lazy_modules():
    js = (HERE / 'pilot-offline.js').read_text(encoding='utf-8')
    assert 'P.need.urls()' in js, "pilot-offline.js shellURLs() must add PILOT.need.urls() (B14's hunk for WP36's file)"


def test_headless_lazy_path():
    if not shutil.which('node'):
        pytest.skip('node not installed')
    env = dict(os.environ, PILOT_THEME=str(HERE), HEADLESS_QUIET='1')
    r = subprocess.run(['node', str(HERE / 'headless' / 'test_need.mjs')], capture_output=True, text=True, timeout=400, env=env)
    if r.returncode == 3:
        pytest.skip(r.stdout.strip())
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    print(r.stdout.strip().split('\n')[-1])


SEAL_PROBE = r"""
const vm = require('vm'), fs = require('fs');
const src = fs.readFileSync(process.argv[process.argv.length - 1], 'utf8');
function el(tag) { const a = {}; return { tagName: tag.toUpperCase(), attrs: a, parentNode: null,
  setAttribute(k, v) { a[k] = String(v); }, getAttribute(k) { return k in a ? a[k] : null }, addEventListener() {} }; }
const metas = [el('meta'), el('meta')];
metas[0].setAttribute('name', 'pilot-lazy'); metas[0].setAttribute('content', 'pilot-pylons.js below 5000');
metas[0].setAttribute('data-js', 'pilot-pylons.js?v=0123456789'); metas[0].setAttribute('data-integrity', 'sha256-PYLONSabc=');
metas[1].setAttribute('name', 'pilot-lazy'); metas[1].setAttribute('content', 'pilot-steer.js above 1');
metas[1].setAttribute('data-js', 'pilot-steer.js?v=0123456789'); metas[1].setAttribute('data-css', 'pilot-steer.css?v=0123456789');
metas[1].setAttribute('data-integrity', 'sha256-STEERjs='); metas[1].setAttribute('data-css-integrity', 'sha256-STEERcss=');
const added = [];
const D = { currentScript: null, createElement: el,
  querySelectorAll(q) { return q.indexOf('pilot-lazy') >= 0 ? metas : []; },
  head: { appendChild(n) { added.push(n); n.parentNode = this; } }, body: { appendChild(n) { added.push(n); n.parentNode = this; } } };
const P = { module() {}, on() { return () => {}; }, emit() {}, onFrame() { return () => {}; }, ready() {}, camLL() { return null; } };
const W = { PILOT: P, document: D, performance: { now: () => 0 }, console };
W.window = W; vm.createContext(W); vm.runInContext(src, W);
P.need('pylons'); P.need('steer');
const out = added.map(n => ({ tag: n.tagName, src: n.getAttribute('src') || n.getAttribute('href'), integrity: n.getAttribute('integrity') }));
console.log(JSON.stringify(out));
"""


def test_lazy_modules_carry_the_seal_integrity():
    """GV1's seal (tools/explore/ci/DRONE-SEAL-README.md): a sealed generation puts data-integrity (and data-css-integrity) on each
    <meta name="pilot-lazy">; pilot-need.js copies it onto the script (and style sheet) it creates, so a module fetched when first
    needed (pilot-pylons.js included) is SHA-256 checked by the browser like every tagged one. Without the copy this fails."""
    if not shutil.which('node'):
        pytest.skip('node not installed')
    r = subprocess.run(['node', '-e', SEAL_PROBE, str(HERE / 'pilot-need.js')], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    by = {o['src']: o for o in out}
    assert by['pilot-pylons.js?v=0123456789']['integrity'] == 'sha256-PYLONSabc=', out
    assert by['pilot-steer.js?v=0123456789']['integrity'] == 'sha256-STEERjs=', out
    assert by['pilot-steer.css?v=0123456789']['integrity'] == 'sha256-STEERcss=', out
