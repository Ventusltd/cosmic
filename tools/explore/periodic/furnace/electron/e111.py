"""e111 Rg — ELECTRON (primary computation). Grid cell: group 11, period 7, d-block.

Family "11" (duplication share by role); see ../electron/GRID.md for how group, period,
block, Z, electronegativity and valence set the measure and its parameters.
"""
import importlib.util as _u
import os as _os
import sys as _sys

Z = 111
SYMBOL = "Rg"
FAMILY = "11"
TOL = {"rtol": 1e-9, "atol": 1e-9}


def _common():
    name = "furnace_electron_common"
    if name not in _sys.modules:
        path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "common.py")
        spec = _u.spec_from_file_location(name, path)
        mod = _u.module_from_spec(spec)
        _sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return _sys.modules[name]


def run(ctx, xp):
    """Return {"value", "picture", "detail", "measure", "evidence", ...} for Z=111."""
    return _common().run_element(Z, ctx, xp)
