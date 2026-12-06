#!/usr/bin/env python3
"""Post-build step: add the Explore Code play layer to every built HTML page.

    python tools/explore/theme/inject.py --site <out>/explore-code

What it does, and nothing more:
  1. copies theme/play.css and theme/play.js (and theme/ide.css / ide.js when they exist) to <site>/theme/,
     and, when theme/pilot.html exists, the Pilot page files to <site>/pilot/ (index.html, pilot.css, pilot.js, places.json);
  2. writes <site>/theme/play-index.json, a compact view of <site>/build_graph.json (no new facts);
  3. adds, just before </head> of every *.html page, one <link> and one deferred <script> for play
     (and for ide on s/*.html section pages), each tagged data-ec-theme="...".

Idempotent: earlier tags carrying data-ec-theme are removed before the new ones go in, so a second run
gives byte-identical files. The page body, its text, ids and anchors are never touched. No external hosts.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAG_RE = re.compile(r'<(?:link|script)\b[^>]*\bdata-ec-theme="[^"]*"[^>]*>(?:</script>)?')
HEAD_END = '</head>'
IDE_GLOB = re.compile(r'^s/[^/]+\.html$')  # pages that also get the IDE layer (owned by bonus agent B)
# The Pilot page (owned by bonus agent B, HOTBAR-36): byte copies when the sources exist.
PILOT_FILES = (('pilot.css', 'pilot/pilot.css'), ('pilot.js', 'pilot/pilot.js'), ('pilot-places.json', 'pilot/places.json'),
               ('pilot-graph.json', 'pilot/graph.json'),   # Grid Highway network graph (derived cache; build_graph.py)
               ('gridnav-core.js', 'pilot/gridnav-core.js'),   # Grid Highway: shared navigate core, vendored verbatim (NAVIGATE-CONTRACT.md)
               ('sw.js', 'pilot/sw.js'),   # Grid Highway OFFLINE: scoped service worker (explore-code/pilot/ only), registered on request by pilot-offline.js
               ('pilot.webmanifest', 'pilot/manifest.webmanifest'),   # Drone View UI v2: home-screen launches run full screen
               # home-screen icons (FIRSTSCREEN lane): apple-touch-icon for iOS, 192/512 + maskable for the manifest
               ('pilot-icon-180.png', 'pilot/apple-touch-icon.png'), ('pilot-icon-192.png', 'pilot/icon-192.png'),
               ('pilot-icon-512.png', 'pilot/icon-512.png'), ('pilot-icon-maskable-512.png', 'pilot/icon-maskable-512.png'))
PILOT_PAGE = ('pilot.html', 'pilot/index.html')
# Pilot-200 modules (W10 CAPSTAN-41): every theme/pilot-<name>.js / .css is copied to pilot/ and tagged into the page
# at the markers below, in contract order (CONTRACT.md section 1: plain tags, no defer). Absent modules get no tag.
PILOT_MODULE_ORDER = ('budget', 'need', 'sheet', 'estate', 'goto', 'modes', 'ukpn', 'grid', 'graph', 'lines3d', 'pylons', 'repd', 'vicinity', 'lightning', 'nav', 'lidar', 'horizon', 'dark', 'darkfx', 'highway', 'view', 'ticker', 'subfind', 'stick', 'opening', 'zoomout', 'inspect', 'hyperjump', 'legible')   # legible last: the token/type/focus layer (UI2 LEGIBILITY)
PILOT_MODULE_RE = re.compile(r'^pilot-([a-z0-9]+)\.(js|css)$')
PILOT_CSS_MARK, PILOT_JS_MARK = '<!--pilot-module-css-->', '<!--pilot-module-js-->'
DRONE_ALIAS = ('drone/index.html', '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Drone View</title>'
               '<meta http-equiv="refresh" content="0; url=../pilot/index.html"><link rel="canonical" href="../pilot/index.html"></head>'
               '<body><p><a href="../pilot/index.html">Open Drone View</a></p><script>location.replace("../pilot/index.html"+location.search+location.hash)</script></body></html>')


# What a phone downloads (B14, INDEX 52): Drone View's scripts, style sheets and page are written without their comments
# (pilot_strip.py: a tokenizer; licence notices and files with code vendored verbatim are kept byte for byte). The
# repository keeps every file as written. Without pilot_strip.py beside this file the copies are byte for byte, as before.
def _strip():
    if not hasattr(_strip, 'mod'):
        f = HERE / 'pilot_strip.py'
        _strip.mod = None
        if f.is_file():
            spec = importlib.util.spec_from_file_location('pilot_strip', f)
            m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
            _strip.mod = m
    return _strip.mod


def served_bytes(path: Path) -> bytes:
    """The bytes written to the site for this theme file."""
    m = _strip()
    return m.served(path, path.parent) if m and path.name.startswith('pilot') and path.suffix in ('.js', '.css', '.html') else path.read_bytes()


def _ver(path: Path) -> str:
    return hashlib.sha256(served_bytes(path)).hexdigest()[:10]


def copy_assets(site: Path, ide: bool = True) -> dict[str, str]:
    """Copy theme assets into <site>/theme/ and return {name: version}."""
    out = site / 'theme'
    out.mkdir(parents=True, exist_ok=True)
    vers = {}
    for name in ('play.css', 'play.js') + (('ide.css', 'ide.js') if ide else ()):
        src = HERE / name
        if src.is_file():
            dst = out / name
            if not dst.exists() or dst.read_bytes() != src.read_bytes():
                shutil.copyfile(src, dst)
            vers[name] = _ver(src)
    return vers


def pilot_modules(here: Path = HERE) -> list[tuple[str, str]]:
    """[(name, ext)] of shipped Pilot modules, contract order first, then any others by name."""
    found = {}
    for f in here.iterdir():
        m = PILOT_MODULE_RE.match(f.name)
        if m and f.is_file():
            found.setdefault(m.group(1), set()).add(m.group(2))
    rank = {n: i for i, n in enumerate(PILOT_MODULE_ORDER)}
    names = sorted(found, key=lambda n: (rank.get(n, len(rank)), n))
    return [(n, e) for n in names for e in ('css', 'js') if e in found[n]]


LAZY_TAG_RE = re.compile(r'<meta name="pilot-lazy" content="pilot-[a-z0-9]+\.js[^"]*"[^>]*>')
LAZY_RE = re.compile(r'<meta name="pilot-lazy" content="pilot-([a-z0-9]+)\.js')


def lazy_modules(page: str) -> set[str]:
    """Modules the page loads when first needed (pilot-need.js), not at first paint."""
    return set(LAZY_RE.findall(page))


def pilot_module_html(page: str, here: Path = HERE) -> str:
    """Cache-bust the module tags written literally in pilot.html (so Explore Code's build sees the edges), drop a
    tag whose file is missing, and add after the markers only modules found on disk but not tagged. Also versions
    pilot.css / pilot.js. A module named in a <meta name="pilot-lazy"> (B14) gets no tag: pilot-need.js fetches it when
    it is first needed; its meta gets data-js / data-css with the same ?v= keys (a meta whose file is missing is dropped)."""
    mods = pilot_modules(here)
    lazy = lazy_modules(page)
    have = {(n, e) for n, e in mods if n not in lazy}

    def lazy_meta(m):
        n = LAZY_RE.match(m.group(0)).group(1)
        if not (here / f'pilot-{n}.js').is_file():
            return ''
        css = f' data-css="pilot-{n}.css?v={_ver(here / f"pilot-{n}.css")}"' if (here / f'pilot-{n}.css').is_file() else ''
        return m.group(0)[:-1].rstrip('/').rstrip() + f' data-js="pilot-{n}.js?v={_ver(here / f"pilot-{n}.js")}"{css}>'
    page = LAZY_TAG_RE.sub(lazy_meta, page)
    tag_re = re.compile(r'<link rel="stylesheet" href="pilot-([a-z0-9]+)\.css">|<script src="pilot-([a-z0-9]+)\.js"></script>\n?')
    tagged = set()

    def bust(m):
        n, e = (m.group(1), 'css') if m.group(1) else (m.group(2), 'js')
        if (n, e) not in have:
            return ''
        tagged.add((n, e))
        v = _ver(here / f'pilot-{n}.{e}')
        return (f'<link rel="stylesheet" href="pilot-{n}.css?v={v}">' if e == 'css'
                else f'<script src="pilot-{n}.js?v={v}"></script>' + ('\n' if m.group(0).endswith('\n') else ''))
    page = tag_re.sub(bust, page)
    css = ''.join(f'<link rel="stylesheet" href="pilot-{n}.css?v={_ver(here / f"pilot-{n}.css")}">' for n, e in mods if e == 'css' and (n, e) in have and (n, e) not in tagged)
    js = ''.join(f'<script src="pilot-{n}.js?v={_ver(here / f"pilot-{n}.js")}"></script>' for n, e in mods if e == 'js' and (n, e) in have and (n, e) not in tagged)
    if css:
        page = page.replace(PILOT_CSS_MARK, PILOT_CSS_MARK + css, 1)
    if js:
        page = page.replace(PILOT_JS_MARK, PILOT_JS_MARK + js, 1)
    for core in ('pilot.css', 'pilot.js', 'gridnav-core.js'):
        if (here / core).is_file():
            page = re.sub(r'((?:href|src)=")' + re.escape(core) + '"', r'\g<1>' + core + '?v=' + _ver(here / core) + '"', page, count=1)
    return page


# Build stamp (B09, review R8 item 2): which build a phone is flying. The workflow passes the commit (GITHUB_SHA, or
# PILOT_BUILD_SHA) and one UTC time for the run (PILOT_BUILT_UTC); a local build has neither and says "unknown" (unknown,
# never zero). Both go into pilot/build.json (fetched with no-store by pilot-stamp.js to spot a newer live build) and into
# the page as <meta name="pilot-build"> (the build this page is). No clock is read here, so a re-run is byte-identical.
BUILD_META_RE = re.compile(r'<meta name="pilot-build"[^>]*>')
SHA_RE = re.compile(r'[0-9a-f]{40}')
CHARSET_RE = re.compile(r'<meta\s+charset=[^>]*>', re.I)
HEAD_OPEN_RE = re.compile(r'<head(?:\s[^>]*)?>', re.I)
UTC_RE = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?Z')


def pilot_build(env=None) -> dict[str, str]:
    env = os.environ if env is None else env
    sha = (env.get('PILOT_BUILD_SHA') or env.get('GITHUB_SHA') or '').strip().lower()
    built = (env.get('PILOT_BUILT_UTC') or '').strip()
    return {'sha': sha if SHA_RE.fullmatch(sha) else 'unknown', 'built_utc': built if UTC_RE.fullmatch(built) else 'unknown'}


def stamp_build(html: str, build: dict[str, str]) -> str:
    """One <meta name="pilot-build"> at the top of <head> (after the charset tag when there is one). Never before </head>:
    the play tags go there and are re-placed on every pass, so a stamp beside them would move on a second run."""
    tag = f'<meta name="pilot-build" content="{build["sha"]}" data-built="{build["built_utc"]}">'
    html = BUILD_META_RE.sub('', html)
    m = CHARSET_RE.search(html) or HEAD_OPEN_RE.search(html)
    return html if not m else html[:m.end()] + tag + html[m.end():]


def sync_pilot(site: Path, vers: dict[str, str]) -> None:
    """Copy the Pilot page files; the page itself gets no play tags (owner addenda 38 and 39), only the build stamp."""
    src_page = HERE / PILOT_PAGE[0]
    if not src_page.is_file():
        return
    files = list(PILOT_FILES) + [(f'pilot-{n}.{e}', f'pilot/pilot-{n}.{e}') for n, e in pilot_modules(HERE)]
    for src_name, dst_rel in files:
        src = HERE / src_name
        if src.is_file():
            dst = site / dst_rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            body = served_bytes(src)
            if not dst.exists() or dst.read_bytes() != body:
                dst.write_bytes(body)
    dst = site / PILOT_PAGE[1]
    dst.parent.mkdir(parents=True, exist_ok=True)
    build = pilot_build()
    page = src_page.read_text(encoding='utf-8')
    if _strip():
        page = _strip().strip_html(page)
    new = stamp_build(inject_html(pilot_module_html(page, HERE), page_tags(PILOT_PAGE[1], '../', vers)), build)
    if not dst.exists() or dst.read_text(encoding='utf-8') != new:
        dst.write_text(new, encoding='utf-8')
    bj = dst.parent / 'build.json'
    body = json.dumps(build, sort_keys=True) + '\n'
    if not bj.exists() or bj.read_text(encoding='utf-8') != body:
        bj.write_text(body, encoding='utf-8')


def build_index(site: Path) -> dict | None:
    """A compact, read-only digest of build_graph.json for the game layer. Every value is copied from it."""
    gp = site / 'build_graph.json'
    if not gp.is_file():
        return None
    g = json.loads(gp.read_text(encoding='utf-8'))
    roles = [r['id'] for r in g.get('roles', [])]
    role_ix = {r: i for i, r in enumerate(roles)}
    topics = g.get('topics', [])
    topic_ix = {t['id']: i for i, t in enumerate(topics)}
    sections = sorted(g.get('sections', []), key=lambda s: s['section'])
    sec_topic = {s['section']: s.get('topic') for s in sections}
    patterns: list[str] = []
    pat_ix: dict[str, int] = {}
    urls: list[str] = []
    url_ix: dict[str, int] = {}
    langs: list[str] = []
    lang_ix: dict[str, int] = {}
    files = []
    role_by_topic = [[0] * len(roles) for _ in topics]
    pat_files: dict[int, list[int]] = {}
    for f in g.get('files', []):
        p = f.get('pattern') or ''
        pi = -1
        if p:
            if p not in pat_ix:
                pat_ix[p] = len(patterns)
                patterns.append(p)
            pi = pat_ix[p]
        u = f.get('published') or ''
        ui = -1
        if u.startswith('https://'):
            if u not in url_ix:
                url_ix[u] = len(urls)
                urls.append(u)
            ui = url_ix[u]
        lang = f.get('lang') or ''
        if lang not in lang_ix:
            lang_ix[lang] = len(langs)
            langs.append(lang)
        crs = 1 if (f.get('data_contracts') or {}).get('crs') else 0
        ri = role_ix.get(f.get('role'), -1)
        t = sec_topic.get(f.get('section'))
        if t in topic_ix and ri >= 0:
            role_by_topic[topic_ix[t]][ri] += 1
        # [id, section, block, pattern, crs, published, role, lang, title, repo]
        files.append([f['id'], f.get('section', 0), f.get('block', 0), pi, crs, ui, ri, lang_ix[lang],
                      f.get('title', ''), f.get('repo', '')])
        if pi >= 0:
            pat_files.setdefault(pi, []).append(f['id'])
    by_id = {r[0]: r for r in files}
    hunts = []
    for pi, ids in pat_files.items():
        secs = {by_id[i][1] for i in ids}
        if 3 <= len(ids) <= 8 and len(secs) >= 2:
            hunts.append(pi)
    hunts.sort(key=lambda i: patterns[i])
    return {
        'schema': 'explore-play-index-v1',
        'source': 'build_graph.json',
        'cut': g.get('cut', ''),
        'roles': [[r['id'], r.get('title', ''), r.get('colour', '')] for r in g.get('roles', [])],
        'topics': [[t['id'], t.get('title', ''), t.get('sections', 0), role_by_topic[i]] for i, t in enumerate(topics)],
        'sections': [[s['section'], s.get('url', ''), topic_ix.get(s.get('topic'), -1), s.get('title', '')] for s in sections],
        'files': files,
        'patterns': patterns,
        'urls': urls,
        'langs': langs,
        'hunts': hunts,
    }


def page_tags(rel: str, root: str, vers: dict[str, str]) -> str:
    if rel == PILOT_PAGE[1]:
        # Drone View carries no play layer: no badges, streaks or praise toasts (owner addenda 38 and 39, 6 December 2026:
        # keep the app professional and neutral). Tags left by an earlier build are still removed by inject_html.
        return ''
    tags = []
    if 'play.css' in vers:
        tags.append(f'<link rel="stylesheet" href="{root}theme/play.css?v={vers["play.css"]}" data-ec-theme="play">')
    if IDE_GLOB.match(rel) and 'ide.css' in vers:
        tags.append(f'<link rel="stylesheet" href="{root}theme/ide.css?v={vers["ide.css"]}" data-ec-theme="ide">')
    if 'play.js' in vers:
        tags.append(f'<script defer src="{root}theme/play.js?v={vers["play.js"]}" data-ec-theme="play"></script>')
    if IDE_GLOB.match(rel) and 'ide.js' in vers:
        tags.append(f'<script defer src="{root}theme/ide.js?v={vers["ide.js"]}" data-ec-theme="ide"></script>')
    return ''.join(tags)


def inject_html(html: str, tags: str) -> str:
    head_end = html.find(HEAD_END)
    if head_end < 0:
        return html
    head = TAG_RE.sub('', html[:head_end])
    return head + tags + html[head_end:]


def run(site: Path, quiet: bool = False, ide: bool = True) -> dict:
    site = site.resolve()
    if not (site / 'index.html').is_file():
        raise SystemExit(f'not an explore-code site (no index.html): {site}')
    vers = copy_assets(site, ide)
    if ide:
        sync_pilot(site, vers)
    idx = build_index(site)
    if idx is not None:
        data = json.dumps(idx, ensure_ascii=False, separators=(',', ':'))
        ip = site / 'theme' / 'play-index.json'
        if not ip.exists() or ip.read_text(encoding='utf-8') != data:
            ip.write_text(data, encoding='utf-8')
    changed = total = 0
    for p in sorted(site.rglob('*.html')):
        rel = p.relative_to(site).as_posix()
        if rel.startswith('theme/') or rel == DRONE_ALIAS[0]:
            continue
        total += 1
        depth = rel.count('/')
        root = '../' * depth
        old = p.read_text(encoding='utf-8')
        new = inject_html(old, page_tags(rel, root, vers))
        if new != old:
            p.write_text(new, encoding='utf-8')
            changed += 1
    if ide and (site / 'pilot' / 'index.html').is_file():   # Drone View: a short link to the Pilot page
        a = site / DRONE_ALIAS[0]
        if not a.exists() or a.read_text(encoding='utf-8') != DRONE_ALIAS[1]:
            a.parent.mkdir(parents=True, exist_ok=True); a.write_text(DRONE_ALIAS[1], encoding='utf-8')
    stats = {'pages': total, 'changed': changed, 'assets': sorted(vers), 'index': idx is not None}
    if not quiet:
        print(json.dumps(stats))
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--site', required=True, type=Path, help='the built explore-code folder')
    ap.add_argument('--quiet', action='store_true')
    ap.add_argument('--no-ide', action='store_true', help='leave out theme/ide.* and the Pilot page even when present')
    a = ap.parse_args(argv)
    run(a.site, a.quiet, not a.no_ide)
    return 0


if __name__ == '__main__':
    sys.exit(main())
