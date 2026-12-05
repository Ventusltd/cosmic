"""POSITRON p74 (ANTIPODE-26): independent second computation for Z=74; see positron_core.py and electron/GRID.md."""
from positron_core import run_element

EVIDENCE = ["build_graph.json:edges", "build_graph.json:files[]", "electron/GRID.md"]


def run(ctx, xp):
    return run_element(74, ctx, xp)
