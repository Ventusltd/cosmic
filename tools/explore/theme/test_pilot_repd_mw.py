"""D5 (RELAY-2032): REPD megawatts that are not stated read "not stated", never "0 MW" (owner rule: unknown, never zero).

No browser: the pure helpers between the MWPURE markers in pilot-repd.js run in node on 0.0, null, "", "n/a", 0.5 and
49.9 (and a negative and a string number); static checks pin how pack(), the pin size, the capacity order and the
panel words use them. Run: python3 -m pytest -q tools/explore/theme/test_pilot_repd_mw.py
"""
from __future__ import annotations

import json, math, re, shutil, subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SRC = (HERE / 'pilot-repd.js').read_text()


def _node(expr_js):
    if not shutil.which('node'):
        pytest.skip('node not installed')
    m = re.search(r'// MWPURE-BEGIN[^\n]*\n(.*?)\n\s*// MWPURE-END', SRC, re.S)
    assert m, 'MWPURE markers missing'
    js = m.group(1) + '\nconsole.log(JSON.stringify(' + expr_js + ', (k, v) => (typeof v === "number" && v !== v) ? "NaN" : v));'
    r = subprocess.run(['node', '-e', js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


VALUES = [0.0, None, '', 'n/a', 0.5, 49.9, -3, '12.5', '0']


def test_zero_and_blanks_are_not_stated():
    got = _node('%s.map(mwOf)' % json.dumps(VALUES))
    assert got == ['NaN', 'NaN', 'NaN', 'NaN', 0.5, 49.9, 'NaN', 12.5, 'NaN'], got


def test_not_stated_takes_the_smallest_pin():
    got = _node('[mwOf(0), mwOf(null), mwOf(""), mwOf("n/a"), mwOf(0.5), mwOf(49.9)].map(radiusOf)')
    smallest = 3.5
    assert got[:4] == [smallest] * 4, got
    assert got[4] == pytest.approx(max(3.5, 3 + math.sqrt(0.5) * 0.9)) and got[5] == pytest.approx(min(13, 3 + math.sqrt(49.9) * 0.9))
    assert got[5] > got[4] >= smallest


def test_capacity_order_puts_not_stated_last():
    got = _node('[mwOf(0.5), mwOf(0), mwOf(49.9), mwOf("n/a"), mwOf(12)].sort(byMWDesc)')
    assert got == [49.9, 12, 0.5, 'NaN', 'NaN'], got


def test_module_uses_the_helpers_and_says_how_many():
    assert 'MW[i] = mwOf(r.capacity_mw); if (MW[i] !== MW[i]) NOMW++;' in SRC
    assert 'function radius(i) { return radiusOf(MW[i]); }' in SRC
    assert 'list.sort(function (a, c) { return byMWDesc(MW[a], MW[c]); })' in SRC
    assert "' with capacity not stated: smallest pins, left out of any capacity order.'" in SRC
    assert "'not stated'" in SRC and "'MW not stated'" in SRC, 'card and list keep their not-stated words'
    assert '(MW[c] || 0)' not in SRC, 'no reader turns not stated back into 0'
