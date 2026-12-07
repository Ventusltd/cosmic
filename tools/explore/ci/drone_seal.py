#!/usr/bin/env python3
"""Drone View release seal (GV1, PROTECT-1): a SHA-256 manifest per generation, a page that checks it, and the pointer gate.

GridAtlas keeps its application safe with an immutable shell, cartridges each pinned by SHA-256, and a separate release
pointer. Drone View now does the same on top of IG6's generations (drone_fast.py publish):

  * Generation  explore-code/pilot-<YYYYMMDDHHMM>-<sha7>/ (IG6's folder), never edited after it is published. Its own link
                is the preview.
  * Manifest    pilot-<id>/manifest.json, written once when the generation is published: the SHA-256 of every file in the
                folder; the shell (index.html and the core: pilot.js, pilot.css, gridnav-core.js) with a shell id; every
                module (cartridge: pilot-*.js / pilot-*.css) in page order, eager or on demand; and the preservation
                record against the generation it was cut from (inherited, changed, added, removed; IG13's boundary
                manifest where the commit has one).
  * Seal        the generation's index.html carries integrity="sha256-..." on every core and module tag, taken from the
                manifest, so the browser itself refuses a file whose bytes differ. A small guard at the top of the page
                makes a refusal visible: a red line names the file and links the previous generation, and
                <html data-dv-seal> reads "failed" (else "ok" once the page has loaded). Never a silent half-page.
  * Pointer     tools/explore/theme/pilot-live.json is Drone View's atlas/current.json: the live composition. It names
                the generation and the one before it (the way back), the shell id, every module in order with its
                SHA-256, the SHA-256 of the generation's manifest, and the preview check of each generation it named.
                explore-code/pilot/ is a copy of the generation it names. Going live and rolling back are each one
                commit of this file and pilot-state.md (its generated STATE), nothing else.
  * Gate        a pointer may only name a generation that passed the phone-size preview check (drone_preview.py:
                Chromium 390x844 with touch, and WebKit; a WebKit waiver must say who and why); at deploy time
                (drone_fast.py publish) the generation must exist, be intact, and match every digest the pointer pins.
                Every carried generation is re-verified file by file against its own manifest; any difference stops
                the deploy.
  * Shell change (SHELL-1 c; owner addendum 65) a pointer that moves to a generation whose shell id differs from the
                shell that was live is refused unless it carries a "shell change" record: from, to, the reason and the
                ruling (by the coordinator or the owner). Cartridge changes stay routine. A rollback to the generation
                that was live just before writes its own record (kind "rollback"): it returns to a shell that already
                passed this gate.

    drone_seal.py verify   GEN_DIR [GEN_DIR ...]     every file against manifest.json; the page's seal
    drone_seal.py gate     [--pointer F] [--site SITE/explore-code]
                                                      pointer shape, digests and checks; with --site the generation too
    drone_seal.py live     --generation ID [--from SITE|URL] [--check RECORD]    go live (composition from its manifest)
                           [--shell-change REASON --ruling-by WHO [--ruling-note TEXT]]   when the shell id changes
    drone_seal.py rollback [--from SITE|URL]          generation <- previous_generation
    drone_seal.py state    [--write | --check]        STATE (pilot-state.md) from the pointer; --check is the lint
    drone_seal.py audit    --site SITE/explore-code   each generation: LIVE, ROLLBACK, CHECKED or PREVIEW; intact?

Standard library only. Tests: python3 -m pytest -q tools/explore/ci/test_drone_seal.py (and the browser proof
tools/explore/theme/test_pilot_seal_browser.py).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html as htmllib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

MANIFEST = 'manifest.json'
MANIFEST_SCHEMA = 'drone-view.generation-manifest.v1'
POINTER_SCHEMA = 'drone-view.current.v1'
POINTER_REL = 'tools/explore/theme/pilot-live.json'
STATE_REL = 'tools/explore/theme/pilot-state.md'
ARCHITECTURE = 'IMMUTABLE_SHELL_PLUS_HASHED_CARTRIDGES'
CORE = ('pilot.js', 'pilot.css', 'gridnav-core.js')
CARTRIDGE_RE = re.compile(r'^pilot-[a-z0-9]+\.(?:js|css)$')
GEN_ID_RE = re.compile(r'^\d{12}-[0-9a-f]{7}$')
HEX64 = re.compile(r'^[0-9a-f]{64}$')
GEN_PREFIX = 'pilot-'
BOUNDARY_REL = 'DRONE-VIEW-MANIFEST.json'   # IG13's hand-kept boundary, in tools/explore/theme/ when present
# local script and style tags of the page (a bare file name, an optional ?v=), as inject.py writes them
SCRIPT_RE = re.compile(r'<script\b([^>]*?)\bsrc="([A-Za-z0-9_.-]+)(\?v=[0-9a-f]+)?"([^>]*)></script>')
LINK_RE = re.compile(r'<link\b([^>]*?)\brel="stylesheet"([^>]*?)\bhref="([A-Za-z0-9_.-]+)(\?v=[0-9a-f]+)?"([^>]*)>')
LAZY_RE = re.compile(r'<meta name="pilot-lazy"([^>]*)>')
GUARD_RE = re.compile(r'<script data-dv-guard>.*?</script>|<meta name="pilot-generation"[^>]*>', re.S)
ANCHORS = (re.compile(r'<meta name="pilot-estate"[^>]*>'), re.compile(r'<meta name="pilot-build"[^>]*>'),
           re.compile(r'<meta\s+charset=[^>]*>', re.I), re.compile(r'<head(?:\s[^>]*)?>', re.I))   # guard goes after the first found
# browsers whose pass a pointer move needs; "waived" must say who and why, and is kept in git with the pointer
CHECK_ENGINES = ('chromium_mobile', 'webkit')


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sri(hex64: str) -> str:
    return 'sha256-' + base64.b64encode(bytes.fromhex(hex64)).decode('ascii')


def _files(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): sha256(p.read_bytes())
            for p in sorted(folder.rglob('*')) if p.is_file() and p.relative_to(folder).as_posix() != MANIFEST}


def _guard(generation: str, shell_id: str, previous: str | None) -> str:
    """The visible-failure guard: first script of the page, before any sealed tag."""
    prev = json.dumps(f'../{GEN_PREFIX}{previous}/index.html' if previous else '')
    return ('<meta name="pilot-generation" content="%s" data-shell="%s">' % (generation, shell_id) +
            '<script data-dv-guard>(function(){var D=document,E=D.documentElement,bad=[],P=' + prev + ';'
            'E.setAttribute("data-dv-seal","checking");'
            'function show(f){if(bad.indexOf(f)<0)bad.push(f);E.setAttribute("data-dv-seal","failed");E.setAttribute("data-dv-failed",bad.join(" "));'
            'var p=D.getElementById("dv-seal-fail");if(!p){p=D.createElement("p");p.id="dv-seal-fail";p.setAttribute("role","alert");'
            'p.style.cssText="position:fixed;left:8px;right:8px;top:8px;z-index:2147483647;margin:0;padding:12px;background:#400;color:#fff;'
            'border:2px solid #f55;border-radius:6px;font:15px/1.4 system-ui,sans-serif";(D.body||E).appendChild(p);}'
            'p.textContent="Drone View stopped a file that does not match this release ("+bad.join(", ")+"); it was not run. ";'
            'if(P){var a=D.createElement("a");a.href=P;a.style.color="#fff";a.textContent="Open the previous release";p.appendChild(a);}}'
            'addEventListener("error",function(e){var t=e.target;if(t&&t.getAttribute&&t.getAttribute("data-dv-file"))show(t.getAttribute("data-dv-file"));},true);'
            'addEventListener("load",function(){if(!bad.length)E.setAttribute("data-dv-seal","ok");});})();</script>')


def _boundary(theme: Path | None) -> dict | None:
    """IG13's DRONE-VIEW-MANIFEST.json, when the commit has it: its digest, its on-demand set and its file classes."""
    if not theme or not (theme / BOUNDARY_REL).is_file():
        return None
    raw = (theme / BOUNDARY_REL).read_bytes()
    try:
        j = json.loads(raw)
    except ValueError:
        return {'file': BOUNDARY_REL, 'sha256': sha256(raw), 'error': 'does not parse'}
    return {'file': BOUNDARY_REL, 'sha256': sha256(raw), 'schema': j.get('schema'),
            'on_demand': sorted(str(x.get('file')) for x in j.get('on_demand', []) if isinstance(x, dict)),
            'classes': {k: (v or {}).get('class') for k, v in (j.get('files') or {}).items() if isinstance(v, dict)}}


def seal(folder: Path, generation: str, previous: dict | None = None, theme: Path | None = None) -> dict:
    """Seal a built pilot/ folder as generation <generation>, in place: integrity on every local core and module tag,
    the guard, then manifest.json. <previous> is the manifest of the generation it was cut from (or None)."""
    if not GEN_ID_RE.match(generation):
        raise SystemExit(f'drone_seal: generation must look like 202612062330-abcdef1, got {generation!r}')
    page = folder / 'index.html'
    if not page.is_file():
        raise SystemExit(f'drone_seal: no Drone View page at {page}')
    if (folder / MANIFEST).exists():
        raise SystemExit(f'drone_seal REFUSED: {folder} already carries a manifest (a generation is sealed once)')
    html = GUARD_RE.sub('', page.read_text(encoding='utf-8'))
    order, missing = [], []

    def digest_of(name):
        f = folder / name
        if not f.is_file():
            missing.append(name)
            return None
        return sha256(f.read_bytes())

    def script(m):
        pre, name, v, post = m.groups()
        h = digest_of(name)
        if h is None:
            return m.group(0)
        order.append((name, 'js', 'eager', h))
        return f'<script{pre}src="{name}{v or ""}"{post} integrity="{sri(h)}" data-dv-file="{name}"></script>'

    def link(m):
        a, b, name, v, post = m.groups()
        h = digest_of(name)
        if h is None:
            return m.group(0)
        order.append((name, 'css', 'eager', h))
        return f'<link{a}rel="stylesheet"{b}href="{name}{v or ""}"{post} integrity="{sri(h)}" data-dv-file="{name}">'

    def lazy(m):
        attrs = m.group(1)
        c = re.search(r'\bcontent="([^"]*)"', attrs)
        name = (c.group(1).split() or [''])[0] if c else ''
        if not CARTRIDGE_RE.match(name):
            return m.group(0)
        h = digest_of(name)
        if h is None:
            return m.group(0)
        order.append((name, 'js', 'on-demand', h))
        extra = f' data-integrity="{sri(h)}"'
        css = name[:-3] + '.css'
        if (folder / css).is_file():
            hc = sha256((folder / css).read_bytes())
            order.append((css, 'css', 'on-demand', hc))
            extra += f' data-css-integrity="{sri(hc)}"'
        attrs = re.sub(r'\sdata-(?:css-)?integrity="[^"]*"', '', attrs)
        return f'<meta name="pilot-lazy"{attrs}{extra}>'

    html = SCRIPT_RE.sub(script, html)
    html = LINK_RE.sub(link, html)
    html = LAZY_RE.sub(lazy, html)
    order[:] = [e for _, e in sorted(enumerate(order), key=lambda ie: (
        html.find(f'data-dv-file="{ie[1][0]}"') if ie[1][2] == 'eager' else len(html) + ie[0]))]   # page order
    if missing:
        raise SystemExit('drone_seal REFUSED: the page names files the build did not make: ' + ', '.join(sorted(set(missing))))
    core = {n: sha256((folder / n).read_bytes()) for n in CORE if (folder / n).is_file()}
    shell_id = sha256(''.join(f'{n}\0{h}\n' for n, h in sorted(core.items())).encode())[:16]
    prev_id = previous.get('generation') if previous else None
    m = next((x for x in (a.search(html) for a in ANCHORS) if x), None)
    guard = _guard(generation, shell_id, prev_id)
    html = html[:m.end()] + guard + html[m.end():] if m else guard + html
    page.write_text(html, encoding='utf-8')

    cartridges = [{'file': n, 'kind': k, 'load': ld, 'sha256': h, 'integrity': sri(h)}
                  for n, k, ld, h in order if n not in CORE]
    files = _files(folder)
    shell = {'id': shell_id, 'index': {'file': 'index.html', 'sha256': files['index.html']},
             'core': [{'file': n, 'sha256': h, 'integrity': sri(h)} for n, h in sorted(core.items())]}
    mine = {c['file']: c['sha256'] for c in cartridges} | {c: h for c, h in core.items()}
    theirs = {}
    if previous:
        theirs = {c['file']: c['sha256'] for c in previous.get('cartridges', [])} | \
                 {c['file']: c['sha256'] for c in previous.get('shell', {}).get('core', [])}
    changes = {
        'inherits': prev_id,
        'shell_changed': bool(previous) and previous.get('shell', {}).get('id') != shell_id,
        'inherited': sorted(n for n in mine if theirs.get(n) == mine[n]),
        'changed': sorted(n for n in mine if n in theirs and theirs[n] != mine[n]),
        'added': sorted(n for n in mine if n not in theirs) if previous else [],
        'removed': sorted(n for n in theirs if n not in mine),
        'note': ('first sealed generation: nothing to compare with' if not previous else
                 'compared file by file with the generation it was cut from; "improved" is a person\'s word and goes in '
                 'the pointer commit that takes this generation live'),
    }
    bound = _boundary(theme)
    if bound and 'classes' in bound:
        bound['not_listed'] = sorted(n for n in mine if n not in bound['classes'])
        bound['on_demand_here'] = sorted(c['file'] for c in cartridges if c['load'] == 'on-demand')
        del bound['classes']
    bj = {}
    if (folder / 'build.json').is_file():
        try:
            bj = json.loads((folder / 'build.json').read_text(encoding='utf-8'))
        except ValueError:
            bj = {}
    manifest = {
        'schema': MANIFEST_SCHEMA, 'architecture': ARCHITECTURE, 'generation': generation,
        'commit': bj.get('sha', 'unknown'), 'built_utc': bj.get('built_utc', 'unknown'),
        'immutable': 'published once; never edited, moved or deleted (drone_fast.py publish re-verifies every file on every deploy)',
        'shell': shell, 'cartridges': cartridges, 'changes': changes, 'boundary': bound,
        'files': files,
    }
    (folder / MANIFEST).write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    return manifest


def read_manifest(folder: Path) -> dict | None:
    f = folder / MANIFEST
    return json.loads(f.read_text(encoding='utf-8')) if f.is_file() else None


def verify(folder: Path) -> list[str]:
    """Problems with a sealed generation (empty list = intact): every file against the manifest, nothing extra, nothing
    missing, and every tag of the page sealed with the manifest's digest."""
    name = folder.name
    m = read_manifest(folder)
    if m is None:
        return [f'{name}: no {MANIFEST}']
    out = []
    if m.get('schema') != MANIFEST_SCHEMA:
        out.append(f'{name}: manifest schema {m.get("schema")!r}')
    have = _files(folder)
    want = m.get('files') or {}
    for f, h in sorted(want.items()):
        if f not in have:
            out.append(f'{name}/{f}: missing')
        elif have[f] != h:
            out.append(f'{name}/{f}: SHA-256 mismatch (recorded {h[:12]}, now {have[f][:12]})')
    for f in sorted(set(have) - set(want)):
        out.append(f'{name}/{f}: not in the manifest (added after publishing)')
    page = folder / 'index.html'
    if page.is_file():
        html = page.read_text(encoding='utf-8')
        listed = {c['file']: c['sha256'] for c in m.get('cartridges', [])} | \
                 {c['file']: c['sha256'] for c in m.get('shell', {}).get('core', [])}
        for mm in list(SCRIPT_RE.finditer(html)) + list(LINK_RE.finditer(html)):
            tag = mm.group(0)
            fn = mm.group(2) if tag.startswith('<script') else mm.group(3)
            ig = re.search(r'\bintegrity="([^"]+)"', tag)
            if fn not in listed:
                out.append(f'{name}/index.html: {fn} is on the page but not in the manifest')
            elif not ig or ig.group(1) != sri(listed[fn]):
                out.append(f'{name}/index.html: {fn} is not sealed with its recorded SHA-256')
        if 'data-dv-guard' not in html:
            out.append(f'{name}/index.html: the guard is missing (a refusal would be silent)')
    return out


# ------------------------------------------------------------------------------------------------- pointer
# tools/explore/theme/pilot-live.json is Drone View's atlas/current.json: the live composition, pinned by SHA-256.
# It names the generation, the one before it (the way back), the shell, every module in order with its digest, the
# digest of the generation's manifest, and the phone-size preview check of every generation it has named.
def composition(manifest: dict, manifest_sha: str) -> dict:
    sh = manifest.get('shell', {})
    return {'generation': manifest['generation'], 'manifest_sha256': manifest_sha,
            'generation_route': f'/explore-code/{GEN_PREFIX}{manifest["generation"]}/',
            'commit': manifest.get('commit', 'unknown'),
            'shell': {'id': sh.get('id'), 'index_sha256': (sh.get('index') or {}).get('sha256'),
                      'core': {c['file']: c['sha256'] for c in sh.get('core', [])}},
            'cartridge_order': [c['file'] for c in manifest.get('cartridges', [])],
            'cartridges': {c['file']: {'sha256': c['sha256'], 'load': c['load']} for c in manifest.get('cartridges', [])}}


def read_pointer(path: Path) -> dict:
    p = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(p, dict):
        raise SystemExit(f'{path}: not a JSON object')
    return p


def pointer_problems(p: dict) -> list[str]:
    out = []
    if p.get('schema') != POINTER_SCHEMA:
        out.append(f'schema must be {POINTER_SCHEMA!r}')
    if p.get('architecture') != ARCHITECTURE:
        out.append(f'architecture must be {ARCHITECTURE!r}')
    gen, prev = p.get('generation'), p.get('previous_generation')
    if not GEN_ID_RE.match(str(gen or '')):
        out.append(f'generation {gen!r} does not look like 202612062330-abcdef1')
    if prev is not None and not GEN_ID_RE.match(str(prev)):
        out.append(f'previous_generation {prev!r} does not look like 202612062330-abcdef1')
    if prev == gen and gen:
        out.append('previous_generation equals generation')
    if not HEX64.match(str(p.get('manifest_sha256', ''))):
        out.append('manifest_sha256 missing')
    sh = p.get('shell') or {}
    if not sh.get('id') or not HEX64.match(str(sh.get('index_sha256', ''))):
        out.append('shell id or index_sha256 missing')
    for f, h in (sh.get('core') or {}).items():
        if not HEX64.match(str(h)):
            out.append(f'shell core {f}: invalid SHA-256')
    order, carts = p.get('cartridge_order') or [], p.get('cartridges') or {}
    if sorted(order) != sorted(carts) or len(set(order)) != len(order):
        out.append('cartridge_order and cartridges do not name the same modules once each')
    for f, c in carts.items():
        if not CARTRIDGE_RE.match(f) or not HEX64.match(str((c or {}).get('sha256', ''))):
            out.append(f'cartridge {f}: bad name or invalid SHA-256')
    checks = p.get('checks') or {}
    c = checks.get(gen) if isinstance(checks, dict) else None
    if not c:
        out.append(f'no phone-size preview check recorded for {gen} (run drone_preview.py on its preview link)')
    else:
        if c.get('manifest_sha256') != p.get('manifest_sha256'):
            out.append(f'check for {gen} saw manifest {str(c.get("manifest_sha256"))[:12]}, the pointer pins {str(p.get("manifest_sha256"))[:12]}')
        for eng in CHECK_ENGINES:
            e = c.get(eng) or {}
            if e.get('result') == 'waived':
                if not (e.get('by') and e.get('why')):
                    out.append(f'check for {gen}: {eng} waived without "by" and "why"')
            elif e.get('result') != 'pass':
                out.append(f'check for {gen}: {eng} result is {e.get("result")!r}, not pass')
    return out + shell_change_problems(p)


def shell_change_problems(p: dict, previous_shell: str | None = None) -> list[str]:
    """A changed shell needs a record naming the change, its reason and its ruling (SHELL-1 c). <previous_shell> is the
    shell of the generation that was live before; it defaults to what the pointer says (previous_shell)."""
    prev, now = previous_shell or p.get('previous_shell'), (p.get('shell') or {}).get('id')
    if not prev or not now or prev == now:
        return []
    sc = p.get('shell_change') or {}
    if sc.get('from') != prev or sc.get('to') != now:
        return [f'the shell changed ({prev} -> {now}) and no "shell change" record names that change '
                f'(drone_seal.py live --shell-change REASON --ruling-by coordinator|owner)']
    out = []
    if not str(sc.get('reason') or '').strip():
        out.append('the "shell change" record gives no reason')
    if not str((sc.get('ruling') or {}).get('by') or '').strip():
        out.append('the "shell change" record names no ruling (by the coordinator or the owner)')
    return out


def gate(pointer: Path, site: Path | None = None) -> list[str]:
    """Refuse a pointer that is malformed or unchecked; with a site, also one that names a generation that does not
    exist, is not intact, or differs in any digest from what the pointer pins."""
    p = read_pointer(pointer)
    out = pointer_problems(p)
    if site is None or out:
        return out
    gen = p['generation']
    d = site / (GEN_PREFIX + gen)
    if not d.is_dir():
        return out + [f'the pointer names generation {gen}, which was never published']
    out += verify(d)
    mf = d / MANIFEST
    if mf.is_file():
        have = composition(json.loads(mf.read_text(encoding='utf-8')), sha256(mf.read_bytes()))
        for k in ('manifest_sha256', 'shell', 'cartridge_order', 'cartridges'):
            if have[k] != p.get(k):
                out.append(f'generation {gen}: {k} differs from what the pointer pins')
    prev = p.get('previous_generation')
    if prev and not (site / (GEN_PREFIX + prev)).is_dir():
        out.append(f'previous_generation {prev} was never published (no way back)')
    elif prev:
        pshell = ((read_manifest(site / (GEN_PREFIX + prev)) or {}).get('shell') or {}).get('id')
        if pshell and p.get('previous_shell') and p['previous_shell'] != pshell:
            out.append(f'previous_shell {p["previous_shell"]} is not the shell of previous_generation {prev} ({pshell})')
        elif pshell and 'previous_shell' in p:   # written under the rule (move always writes the key, null at first); a
            # pointer written before the rule has no such key and is read as it was made (the deploy that lands it must not stop)
            out += [x for x in shell_change_problems(p, pshell) if x not in out]
    return out


POINTER_KEYS = ('schema', 'architecture', 'generation', 'previous_generation', 'previous_shell', 'shell_change', 'live_route', 'generation_route',
                'commit', 'manifest_sha256', 'about', 'shell', 'cartridge_order', 'cartridges', 'checks')


def write_pointer(path: Path, p: dict) -> None:
    p = dict(p, schema=POINTER_SCHEMA, architecture=ARCHITECTURE, live_route='/explore-code/pilot/',
             about=('Drone View\'s live composition (GV1, PROTECT-1; GridAtlas atlas/current.json). explore-code/pilot/ '
                    'serves the generation named here, and every file must match these SHA-256s or the deploy stops. '
                    'Go live: drone_seal.py live. Roll back: drone_seal.py rollback (or the drone-view-rollback workflow).'))
    path.write_text(json.dumps({k: p.get(k) for k in POINTER_KEYS}, indent=1) + '\n', encoding='utf-8')


def load_manifest(source: str, gen: str) -> tuple[dict, str]:
    """The manifest of generation <gen> from a site folder (SITE/explore-code) or a URL prefix of one."""
    if re.match(r'^https?://', source):
        import urllib.request
        url = source.rstrip('/') + f'/{GEN_PREFIX}{gen}/{MANIFEST}'
        with urllib.request.urlopen(urllib.request.Request(url, headers={'Cache-Control': 'no-cache'}), timeout=30) as r:
            raw = r.read()
    else:
        raw = (Path(source) / (GEN_PREFIX + gen) / MANIFEST).read_bytes()
    m = json.loads(raw)
    if m.get('generation') != gen:
        raise SystemExit(f'drone_seal: the manifest at {source} names {m.get("generation")}, not {gen}')
    return m, sha256(raw)


def move(path: Path, generation: str | None, source: str, check: dict | None = None, shell_reason: str | None = None,
         ruling_by: str | None = None, ruling_note: str | None = None) -> dict:
    """Go live (generation given) or roll back (None: to previous_generation). The composition is rebuilt from the
    target generation's own manifest; the check for it must already be recorded (or be passed in). A move that changes
    the shell needs shell_reason and ruling_by (SHELL-1 c); a rollback to the shell live just before records itself."""
    old = read_pointer(path) if path.is_file() else {}
    rolling_back = generation is None
    checks = dict(old.get('checks') or {})
    if check:
        checks[check['generation']] = {k: v for k, v in check.items() if k != 'generation'}
    if generation is None:
        generation = old.get('previous_generation')
        if not generation:
            raise SystemExit('drone_seal rollback REFUSED: the pointer names no previous generation')
    if generation == old.get('generation'):
        raise SystemExit(f'drone_seal: {generation} is live already')
    m, msha = load_manifest(source, generation)
    p = composition(m, msha) | {'previous_generation': old.get('generation'), 'checks': checks}
    old_shell, new_shell = (old.get('shell') or {}).get('id'), p['shell']['id']
    record = None
    # a pointer written before this rule has no previous_shell key: its previous_generation was still the generation live
    # just before it, so going back to it is a rollback like any other and never needs a ruling
    before_rule = 'previous_shell' not in old
    if old_shell and new_shell != old_shell:
        if rolling_back and (new_shell == old.get('previous_shell') or before_rule):
            record = {'from': old_shell, 'to': new_shell, 'kind': 'rollback',
                      'reason': f'rollback to {generation}, live before {old.get("generation")}; its shell was live then',
                      'ruling': {'by': (ruling_by or '').strip() or 'rollback'}}
        elif (shell_reason or '').strip() and (ruling_by or '').strip():
            record = {'from': old_shell, 'to': new_shell, 'kind': 'change', 'reason': shell_reason.strip(),
                      'ruling': {'by': ruling_by.strip(), **({'note': ruling_note.strip()} if (ruling_note or '').strip() else {})}}
        else:
            raise SystemExit(f'drone_seal REFUSED: generation {generation} changes the shell ({old_shell} -> {new_shell}). '
                             'A shell change is an event: give --shell-change "the reason" and --ruling-by coordinator|owner.')
    p |= {'previous_shell': old_shell, 'shell_change': record}
    probs = pointer_problems(dict(p, schema=POINTER_SCHEMA, architecture=ARCHITECTURE))
    if probs:
        raise SystemExit('drone_seal REFUSED: ' + '; '.join(probs))
    write_pointer(path, p)
    return p


# ------------------------------------------------------------------------------------------------- state and audit
def state_md(p: dict | None) -> str:
    """STATE for Drone View (GridAtlas STATE.md): generated from the pointer alone, so it is checked by a lint."""
    if not p:
        return ('# Drone View durable state\n\n- Pointer: none (tools/explore/theme/pilot-live.json absent): the newest '
                'build is live, as before PROTECT-1.\n\nThis file is generated by `python3 tools/explore/ci/drone_seal.py state --write`.\n')
    sh = p.get('shell') or {}
    lines = ['# Drone View durable state', '',
             f'- Live generation: `{p.get("generation")}` (commit `{str(p.get("commit"))[:7]}`), served at `/explore-code/pilot/`',
             f'- Preview link of the live generation: `{p.get("generation_route")}`',
             f'- Previous generation (rollback target): `{p.get("previous_generation")}`',
             f'- Architecture: `{p.get("architecture")}`',
             f'- Shell: `{sh.get("id")}` (index.html and {", ".join(sorted(sh.get("core") or {}))})',
             *([f'- Shell change: `{p["shell_change"].get("from")}` → `{p["shell_change"].get("to")}` ({p["shell_change"].get("kind")}): '
                f'{p["shell_change"].get("reason")}; ruling by {(p["shell_change"].get("ruling") or {}).get("by")}'] if p.get('shell_change') else []),
             f'- Manifest SHA-256: `{p.get("manifest_sha256")}`',
             f'- Composition: `{" → ".join(p.get("cartridge_order") or [])}`', '',
             '| Generation | Manifest | Chromium phone 390x844 | WebKit |', '|---|---|---|---|']
    for g, c in sorted((p.get('checks') or {}).items()):
        cell = lambda e: (lambda x: f'{x.get("result")} {x.get("utc", "")}'.strip() + (f' (by {x.get("by")}: {x.get("why")})' if x.get('result') == 'waived' else ''))(c.get(e) or {})
        lines.append(f'| {g} | {str(c.get("manifest_sha256"))[:12]} | {cell("chromium_mobile")} | {cell("webkit")} |')
    lines += ['', 'This file is generated deterministically by `python3 tools/explore/ci/drone_seal.py state --write`.', '']
    return '\n'.join(lines)


def audit(site: Path, pointer: dict | None) -> list[dict]:
    """Every published generation and what it is for (GridAtlas tools/cartridges/audit.mjs): LIVE, ROLLBACK (the
    pointer's previous_generation), CHECKED (passed a preview check), PREVIEW (published, never checked); and whether
    it is intact against its own manifest."""
    live, prev = (pointer or {}).get('generation'), (pointer or {}).get('previous_generation')
    checked = set((pointer or {}).get('checks') or {})
    rows = []
    for d in sorted(x for x in site.iterdir() if x.is_dir() and x.name.startswith(GEN_PREFIX) and GEN_ID_RE.match(x.name[len(GEN_PREFIX):])):
        g = d.name[len(GEN_PREFIX):]
        cls = 'LIVE' if g == live else 'ROLLBACK' if g == prev else 'CHECKED' if g in checked else 'PREVIEW'
        m = read_manifest(d) or {}
        rows.append({'generation': g, 'class': cls, 'intact': (not verify(d)) if m else 'unsealed',
                     'shell': (m.get('shell') or {}).get('id'),
                     'modules': len(m.get('cartridges') or []), 'changed': (m.get('changes') or {}).get('changed')})
    return rows




def main(argv=None) -> int:
    root = Path(__file__).resolve().parents[3]
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    v = sub.add_parser('verify'); v.add_argument('dirs', nargs='+', type=Path)
    g = sub.add_parser('gate'); g.add_argument('--pointer', type=Path, default=root / POINTER_REL); g.add_argument('--site', type=Path)
    lv = sub.add_parser('live'); lv.add_argument('--generation', required=True)
    rb = sub.add_parser('rollback')
    for x in (lv, rb):
        x.add_argument('--pointer', type=Path, default=root / POINTER_REL)
        x.add_argument('--from', dest='source', default='https://code.globalgrid2050.com/explore-code',
                       help='where the generations are: a SITE/explore-code folder or its URL (default: the live site)')
        x.add_argument('--check', type=Path, help='the record drone_preview.py wrote (needed for a generation never checked)')
        x.add_argument('--ruling-by', help='who ruled on a shell change: the coordinator or the owner (SHELL-1 c)')
    lv.add_argument('--shell-change', dest='shell_reason', help='why the shell changes (needed when the shell id differs)')
    lv.add_argument('--ruling-note', help='the ruling, in a few words (optional)')
    st = sub.add_parser('state'); st.add_argument('--pointer', type=Path, default=root / POINTER_REL)
    st.add_argument('--out', type=Path, default=root / STATE_REL)
    st.add_argument('--write', action='store_true'); st.add_argument('--check', action='store_true')
    au = sub.add_parser('audit'); au.add_argument('--site', type=Path, required=True); au.add_argument('--pointer', type=Path, default=root / POINTER_REL)
    o = ap.parse_args(argv)
    if o.cmd == 'verify':
        bad = [x for d in o.dirs for x in verify(d)]
        for x in bad:
            print('FAIL ' + x)
        print(f'drone_seal verify: {len(o.dirs)} generation(s), {"intact" if not bad else str(len(bad)) + " problem(s)"}')
        return 1 if bad else 0
    if o.cmd == 'gate':
        if not o.pointer.is_file():
            print(f'drone_seal gate: pass (no pointer at {o.pointer}: the newest build is live)')
            return 0
        bad = gate(o.pointer, o.site)
        for x in bad:
            print('FAIL ' + x)
        print(f'drone_seal gate: {"pass" if not bad else "REFUSED"} ({o.pointer.name})')
        return 1 if bad else 0
    if o.cmd in ('live', 'rollback'):
        chk = json.loads(o.check.read_text(encoding='utf-8')) if o.check else None
        p = move(o.pointer, o.generation if o.cmd == 'live' else None, o.source, chk,
                 getattr(o, 'shell_reason', None), o.ruling_by, getattr(o, 'ruling_note', None))
        print(f'drone_seal {o.cmd}: {p["generation"]} live (previous {p["previous_generation"]}). Now: drone_seal.py state --write, '
              f'and commit {POINTER_REL} with {STATE_REL}, nothing else.')
        return 0
    if o.cmd == 'state':
        text = state_md(read_pointer(o.pointer) if o.pointer.is_file() else None)
        if o.check:
            ok = o.out.is_file() and o.out.read_text(encoding='utf-8') == text
            print(f'drone_seal state: {"matches" if ok else "STALE: run drone_seal.py state --write"} ({o.out.name})')
            return 0 if ok else 1
        if o.write:
            o.out.write_text(text, encoding='utf-8'); print(f'drone_seal state: wrote {o.out}')
        else:
            sys.stdout.write(text)
        return 0
    rows = audit(o.site, read_pointer(o.pointer) if o.pointer.is_file() else None)
    for r in rows:
        word = 'unsealed (published before GV1; IG6 digest only)' if r['intact'] == 'unsealed' else 'intact' if r['intact'] else 'NOT INTACT'
        print(f"{r['class']:<9} {r['generation']}  {word}  shell {r['shell']}  "
              f"{r['modules']} modules  changed {', '.join(r['changed'] or []) or '-'}")
    return 0 if all(r['intact'] for r in rows) else 1   # 'unsealed' is truthy: legacy, not a failure


if __name__ == '__main__':
    sys.exit(main())
