"""Tests for the TRUSS-47 Big Bang player (STRUCTURE strategy). Run: python3 -m pytest test_TRUSS-47.py"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import describe  # noqa: E402

_spec = importlib.util.spec_from_file_location('truss47', os.path.join(HERE, 'TRUSS-47.py'))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

JS = """
const ctx = document.getElementById('c').getContext('2d');
async function loadPrices() { const r = await fetch('data/prices.json'); return r.json(); }
function computeLayout(rows) { return rows.map(r => r.value * 2); }
function drawBars(rows) { rows.forEach((v, i) => ctx.fillRect(i * 10, 0, 8, v)); }
function formatMm(x) { return x.toFixed(1) + ' mm'; }
async function main() { const rows = await loadPrices(); drawBars(computeLayout(rows)); }
document.addEventListener('DOMContentLoaded', main);
"""
REC_JS = {'title': 'Price Bars', 'kind': 'script', 'path': 'web/prices/bars.js', 'lines': 8,
          'defines': ['loadPrices', 'computeLayout', 'drawBars', 'formatMm', 'main'],
          'folder_hierarchy': ['repo', 'web', 'prices'],
          'ctx': {'readme': ['The prices page shows daily wholesale electricity prices as bars.']}}

PY = '''"""Build the cable table."""
import argparse, json

def load_cables(path):
    with open(path) as fh:
        return json.load(fh)

def voltage_drop(i, r):
    return i * r

def write_table(rows):
    with open('table.csv', 'w') as fh:
        fh.write('x')

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--input')
    rows = load_cables('cables.json'); write_table([voltage_drop(1, 2) for _ in rows])

if __name__ == '__main__':
    main()
'''
REC_PY = {'title': 'Cable Table', 'kind': 'Python CLI', 'path': 'tools/cable_table.py', 'lines': 20,
          'defines': ['load_cables', 'voltage_drop', 'write_table', 'main'], 'folder_hierarchy': ['repo', 'tools']}


def _check(out, src, rec):
    for k in ('title', 'synopsis', 'achieves'):
        assert isinstance(out[k], str)
    for q in re.findall(r'`([^`]+)`', out['synopsis'] + out['achieves']):
        assert q in src, q
    ev = ' '.join([rec['title'], rec['path'], ' '.join(rec['defines'])] + (rec.get('ctx') or {}).get('readme', [])) + src
    assert describe.invented(out['synopsis'] + ' ' + out['achieves'], ev) == []
    n = len(out['synopsis'].split())
    assert 12 <= n <= 40, out['synopsis']
    assert out['achieves'].strip() and out['achieves'] != out['synopsis']


def test_js_structure_sentence():
    out = P.translate(dict(REC_JS), JS)
    _check(out, JS, REC_JS)
    s = out['synopsis']
    assert s.startswith('It reads `prices.json`')
    assert 'computes layout (`computeLayout`)' in s
    assert 'draws on a canvas' in s
    # call order from main(): load before compute before draw
    assert s.index('loadPrices') < s.index('computeLayout') < s.index('drawBars')


def test_js_events_and_context():
    out = P.translate(dict(REC_JS), JS)
    assert 'starts when the page loads' in out['achieves']
    assert 'daily wholesale electricity prices' in out['achieves']


def test_python_cli_reads_and_writes():
    out = P.translate(dict(REC_PY), PY)
    _check(out, PY, REC_PY)
    s = out['synopsis']
    assert s.startswith('From the command line, it reads `cables.json`')
    assert '`table.csv`' in s or '`table.csv`' in out['achieves']
    assert 'voltage drop' in (s + out['achieves'])
    assert '`--input`' in out['achieves']


def test_role_from_body_for_noun_names():
    src = 'function geometry(a, b) { return Math.hypot(a, b); }\nfunction hatch(el) { el.innerHTML = "x"; }\n'
    rec = {'title': 'Shapes', 'kind': 'JavaScript module', 'path': 'lib/shapes.mjs', 'defines': ['geometry', 'hatch'],
           'folder_hierarchy': ['repo', 'lib']}
    out = P.translate(rec, src)
    text = out['synopsis'] + ' ' + out['achieves']
    assert 'geometry maths `geometry`' in text
    assert 'page update `hatch`' in text


def test_workflow():
    src = 'name: Refresh\non:\n  push:\n  workflow_dispatch:\njobs:\n  build:\n    steps:\n      - run: python3 tools/refresh.py\n      - run: git commit -am x && git push\n'
    rec = {'title': 'Refresh Workflow', 'kind': 'workflow', 'path': '.github/workflows/refresh.yml',
           'defines': ['Refresh'], 'folder_hierarchy': ['.github', 'workflows']}
    out = P.translate(rec, src)
    s = out['synopsis']
    assert '`Refresh`' in s and 'on push' in s and 'by hand' in s and '`tools/refresh.py`' in s
    assert 'commits the results back' in s


def test_style_sheet_and_empty():
    out = P.translate({'title': 'Site', 'kind': 'style sheet', 'path': 'site.css', 'defines': []},
                      ':root{--ink:#000}\nbody{color:var(--ink)}\n@media (max-width:600px){body{margin:0}}\n')
    assert 'rule blocks' in out['synopsis'] and 'screen widths' in out['synopsis']
    out = P.translate({}, '')
    assert out['synopsis'] and isinstance(out['achieves'], str)


def test_deterministic_and_no_religious_terms():
    a = P.translate(dict(REC_JS), JS)
    b = P.translate(dict(REC_JS), JS)
    assert a == b
    src = open(os.path.join(HERE, 'TRUSS-47.py')).read().lower()
    for w in ('vedic', 'holy', 'sacred', 'divine', 'god'):
        assert not re.search(r'\b' + w + r'\b', src), w
