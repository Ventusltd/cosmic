"""The headless draw harness under pytest: each headless/test_*.mjs is one case, run with node. No browser, no slot.

    python3 -m pytest -q tools/explore/theme/headless/test_headless.py
Skipped with a plain message when node is not installed. PILOT_THEME tests another tree; HEADLESS_STRICT=1 makes a
check of a feature the tree does not have yet a failure instead of xfail."""
from __future__ import annotations

import os, shutil, subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
FILES = sorted(p.name for p in HERE.glob('test_*.mjs'))


@pytest.mark.skipif(not shutil.which('node'), reason='node is not installed: the headless draw tests were not run')
@pytest.mark.parametrize('name', FILES)
def test_headless(name):
    r = subprocess.run(['node', str(HERE / name)], capture_output=True, text=True, timeout=300, env=dict(os.environ, HEADLESS_QUIET='1'))
    tail = (r.stdout or '').strip().splitlines()[-1:] or ['']
    print(tail[0])
    assert r.returncode == 0, (r.stdout[-3000:] + '\n' + r.stderr[-3000:])
    assert tail[0].startswith('headless '), tail
