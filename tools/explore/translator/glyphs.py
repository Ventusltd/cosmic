"""Pictorial translator: one deterministic pictogram per estate file.

Input is a file record from build_graph.json (schema explore-build-graph-v1) plus the
top-level ``roles`` palette. Output is a small SVG. Every visual property is a pure
function of evidence fields, so the same graph always gives byte-identical pictures.

Encoding (also written out in words by ``LEGEND`` for pages):

    role        -> fill / stroke colour, from build_graph ``roles`` (site palette)
    stage       -> shape: ingest = funnel (down triangle), transform = diamond,
                   output = square, unknown = circle
    size        -> scale, four steps by line count (<50, <200, <800, >=800)
    reach       -> solid shape if reachable from an entry point, outline if not
    uniqueness  -> one shape if unique, two stacked shapes if a copy (duplicate_of set)
    entry point -> white ring around the shape
    links       -> short rays around the edge, one per import or dependent, up to 8

Stdlib only (numpy is allowed by the project brief but is not needed here).
"""
from __future__ import annotations

import math
from typing import NamedTuple

VIEW = 40          # viewBox is 0 0 40 40
CENTRE = 20.0
BASE_R = 11.0      # radius of the largest shape
RING_R = 15.0
RAY_IN, RAY_OUT = 16.6, 19.4
MAX_RAYS = 8
RAY_COLOUR = "#a6adbb"
RING_COLOUR = "#ffffff"
PANEL = "#0b0e14"
FALLBACK_COLOUR = "#4c5a65"

STAGES = ("ingest", "transform", "output", "unknown")
STAGE_SHAPE = {"ingest": "funnel", "transform": "diamond", "output": "square", "unknown": "circle"}

# (upper bound exclusive, step name, scale)
SIZE_STEPS = ((50, "XS", 0.55), (200, "S", 0.70), (800, "M", 0.85), (None, "L", 1.00))


class Glyph(NamedTuple):
    role: str
    colour: str
    stage: str
    shape: str
    size: str
    scale: float
    solid: bool      # reachable
    stacked: bool    # a copy of another file
    ring: bool       # entry point
    rays: int        # links shown (0..MAX_RAYS)
    links: int       # true link count (imports + dependents)


def palette(roles: list[dict]) -> dict[str, str]:
    """role id -> colour, from build_graph ``roles``."""
    return {r["id"]: r["colour"] for r in roles}


def size_step(lines: int) -> tuple[str, float]:
    n = int(lines or 0)
    for bound, name, scale in SIZE_STEPS:
        if bound is None or n < bound:
            return name, scale
    raise AssertionError("unreachable")


def link_count(f: dict) -> int:
    return len(set(f.get("imports") or [])) + len(set(f.get("dependents") or []))


def encode(f: dict, colours: dict[str, str]) -> Glyph:
    role = f.get("role") or "other"
    stage = f.get("stage") if f.get("stage") in STAGE_SHAPE else "unknown"
    size, scale = size_step(f.get("lines", 0))
    links = link_count(f)
    return Glyph(
        role=role,
        colour=colours.get(role, FALLBACK_COLOUR),
        stage=stage,
        shape=STAGE_SHAPE[stage],
        size=size,
        scale=scale,
        solid=bool(f.get("reachable")),
        stacked=f.get("duplicate_of") is not None,
        ring=bool(f.get("entry")),
        rays=min(MAX_RAYS, links),
        links=links,
    )


def key(g: Glyph) -> str:
    """Stable symbol id; equal keys draw identical pictures."""
    return "g-%s-%s%s%s%s%s%d" % (
        g.role, g.stage[0], g.size.lower(), "s" if g.solid else "o",
        "d" if g.stacked else "u", "e" if g.ring else "n", g.rays)


def _fmt(v: float) -> str:
    s = "%.1f" % v
    return s.rstrip("0").rstrip(".") if "." in s else s


def _shape(shape: str, cx: float, cy: float, r: float, attrs: str) -> str:
    if shape == "circle":
        return '<circle cx="%s" cy="%s" r="%s"%s/>' % (_fmt(cx), _fmt(cy), _fmt(r * 0.92), attrs)
    if shape == "square":
        h = r * 0.82
        return '<rect x="%s" y="%s" width="%s" height="%s"%s/>' % (
            _fmt(cx - h), _fmt(cy - h), _fmt(2 * h), _fmt(2 * h), attrs)
    if shape == "diamond":
        pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    elif shape == "funnel":   # triangle pointing down: things pour in
        pts = [(cx - r, cy - r * 0.72), (cx + r, cy - r * 0.72), (cx, cy + r)]
    else:
        raise ValueError(shape)
    return '<polygon points="%s"%s/>' % (" ".join("%s,%s" % (_fmt(x), _fmt(y)) for x, y in pts), attrs)


def body(g: Glyph) -> str:
    """Inner SVG markup (no outer <svg>), in a 40x40 box."""
    out = []
    r = BASE_R * g.scale
    if g.solid:
        front = ' fill="%s"' % g.colour
    else:
        front = ' fill="none" stroke="%s" stroke-width="2.2"' % g.colour
    if g.stacked:
        d = 3.2
        back = ' fill="%s" stroke="%s" stroke-width="1.6"' % (PANEL, g.colour)
        out.append(_shape(g.shape, CENTRE + d, CENTRE - d, r, back))
        cx, cy = CENTRE - d * 0.5, CENTRE + d * 0.5
        if g.solid:
            front += ' stroke="%s" stroke-width="1.6"' % PANEL
    else:
        cx = cy = CENTRE
    out.append(_shape(g.shape, cx, cy, r, front))
    if g.ring:
        out.append('<circle cx="20" cy="20" r="%s" fill="none" stroke="%s" stroke-width="1.4"/>'
                   % (_fmt(RING_R), RING_COLOUR))
    if g.rays:
        d = []
        for i in range(g.rays):
            a = -math.pi / 2 + 2 * math.pi * i / g.rays
            c, s = math.cos(a), math.sin(a)
            d.append("M%s %sL%s %s" % (_fmt(CENTRE + RAY_IN * c), _fmt(CENTRE + RAY_IN * s),
                                        _fmt(CENTRE + RAY_OUT * c), _fmt(CENTRE + RAY_OUT * s)))
        out.append('<path class="rays" d="%s" stroke="%s" stroke-width="1.6" stroke-linecap="round" data-n="%d"/>'
                   % ("".join(d), RAY_COLOUR, g.rays))
    return "".join(out)


def svg(g: Glyph, size: int = 40, title: str | None = None) -> str:
    """Stand-alone SVG for one glyph."""
    t = "<title>%s</title>" % _esc(title) if title else ""
    hidden = "" if title else ' aria-hidden="true"'
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40" width="%d" height="%d"%s>%s%s</svg>'
            % (size, size, hidden, t, body(g)))


def symbol(g: Glyph) -> str:
    return '<symbol id="%s" viewBox="0 0 40 40">%s</symbol>' % (key(g), body(g))


def sprite(glyphs) -> str:
    """Hidden SVG sprite holding one <symbol> per distinct key (sorted, deterministic)."""
    seen = {}
    for g in glyphs:
        seen.setdefault(key(g), g)
    syms = "".join(symbol(seen[k]) for k in sorted(seen))
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" style="position:absolute" '
            'aria-hidden="true" focusable="false">%s</svg>' % syms)


def _esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def describe(g: Glyph, roles_title: dict[str, str] | None = None) -> str:
    """The glyph in words (for tooltips / accessible names)."""
    rt = (roles_title or {}).get(g.role, g.role)
    bits = [rt, "stage " + g.stage, "size " + g.size,
            "reachable" if g.solid else "not reached",
            "copy" if g.stacked else "unique"]
    if g.ring:
        bits.append("entry point")
    bits.append("%d link%s" % (g.links, "" if g.links == 1 else "s"))
    return ", ".join(bits)


LEGEND = [
    ("Colour", "what the file does (its role), using the site palette below."),
    ("Shape", "its stage: funnel = brings data in (ingest), diamond = converts or calculates (transform), "
              "square = draws or writes output, circle = stage not known."),
    ("Size", "how long it is: four steps, under 50 lines, under 200, under 800, 800 or more."),
    ("Solid or outline", "solid = reachable from some entry point; outline = nothing that runs reaches it."),
    ("Single or stacked", "one shape = unique code; two stacked shapes = a copy of another file."),
    ("White ring", "an entry point: a web page, workflow, command-line tool or loaded script."),
    ("Rays", "one short line per link to or from another file (imports plus users), up to 8."),
]
