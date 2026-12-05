"""e116 Lv — ELECTRON (primary computation). Grid cell: group 16, period 7, p-block.

Family "16" (unreachable by folder depth); see ../electron/GRID.md for how group, period,
block, Z, electronegativity and valence set the measure and its parameters.
"""
import importlib.util as _u
import os as _os
import sys as _sys

Z = 116
SYMBOL = "Lv"
FAMILY = "16"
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
    """Return {"value", "picture", "detail", "measure", "evidence", ...} for Z=116."""
    return _common().run_element(Z, ctx, xp)
