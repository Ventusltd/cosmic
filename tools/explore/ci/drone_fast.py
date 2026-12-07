#!/usr/bin/env python3
"""Fast Drone View release (IG6): rebuild only the Drone View page onto the last full Explore Code build.

A full build of this repository's site takes about 17 minutes, because it rebuilds the whole Explore Code estate (every
public repository). A push that changes only Drone View files does not need that: this script lets the workflow take
the last FULL build's site artifact, replace only the Drone View page and its files, and publish it in a few minutes.

Two identities are kept apart and both are written down, so nothing claims a consistency it does not have:
  * the Drone View release: the commit and time of the build that made explore-code/pilot/ (and the copy of this
    repository at the site root);
  * the estate index: the commit, time and run of the last FULL build, which made every other Explore Code page,
    build_graph.json and the search tables. A fast release never touches those.
The full rebuild stays the authority: every change outside Drone View, the nightly schedule and a manual run are full.

    drone_fast.py classify --repo DIR --base SHA --head SHA      # fast or full, with the reason (GITHUB_OUTPUT aware)
    drone_fast.py estate   --site SITE/explore-code --sha SHA --built UTC --run ID [--out FILE]
    drone_fast.py assemble --site SITE --cosmic DIR               # refresh the root copy and pilot/ only
    drone_fast.py stamp    --site SITE/explore-code --mode full|drone-view-fast --sha SHA --built UTC --run ID
                           [--changed FILE]
    drone_fast.py publish  --site SITE/explore-code [--prev PREV/explore-code] [--pointer FILE] --sha SHA --built UTC

Generations (PROTECT-1, with lane GV1): every release, fast or full, is also published as an immutable dated folder
explore-code/pilot-<generation>/ (generation = <YYYYMMDDHHMM>-<sha7> of the Drone View build), and every generation
published before is carried forward byte for byte from the last deployed site and checked against its recorded digest
(a changed or missing generation stops the deploy). explore-code/pilot-generations.json lists them. Which one
explore-code/pilot/ serves is decided by the pointer file tools/explore/theme/pilot-live.json ({"generation": "<id>"})
when it exists (then a new build is a preview at its own link until the pointer moves; moving it back is the rollback);
without the pointer file the newest build is live, as before. Generations sit beside pilot/, one level under
explore-code/, because the page's relative links (../index.html, ../<section page>, ../../lidar/) assume that depth.

Standard library only. Run its tests: python3 -m pytest -q tools/explore/ci/test_drone_fast.py
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True   # loading inject.py must leave no __pycache__ in the checkout that becomes the site root
_spec = importlib.util.spec_from_file_location('drone_seal', Path(__file__).resolve().parent / 'drone_seal.py')
seal = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(seal)   # GV1: manifest, page seal, pointer gate
HERE = Path(__file__).resolve().parent
THEME_REL = 'tools/explore/theme'
# Drone View files: a push that changes only these may take the fast path. Everything else is a full build.
DRONE_RE = re.compile(r'^tools/explore/theme/(?:pilot[^/]*|test_pilot_[^/]*)$')
INJECT_REL = 'tools/explore/theme/inject.py'
# inject.py is shared with Explore Code's play layer. A change to it is fast only when every top-level statement
# outside its Drone View part is unchanged (compared as code, so comments and blank lines do not count).
INJECT_PILOT_NAMES = {'PILOT_FILES', 'PILOT_PAGE', 'PILOT_MODULE_ORDER', 'PILOT_MODULE_RE', 'PILOT_CSS_MARK',
                      'PILOT_JS_MARK', 'DRONE_ALIAS', 'pilot_modules', 'pilot_module_html', 'sync_pilot',
                      'BUILD_META_RE', 'SHA_RE', 'CHARSET_RE', 'HEAD_OPEN_RE', 'UTC_RE', 'pilot_build', 'stamp_build'}
ESTATE_FILE = 'estate-build.json'      # written into explore-code/ by every full build
ESTATE_SCHEMA = 'explore-estate-build-v1'
ESTATE_META_RE = re.compile(r'<meta name="pilot-estate"[^>]*>')
BUILD_META_RE = re.compile(r'<meta name="pilot-build"[^>]*>')
SHA_RE = re.compile(r'[0-9a-f]{40}')
UTC_RE = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?Z')
# Kept from the base artifact at the site root when this repository does not carry its own (the full build writes them).
ROOT_KEEP = ('explore-code', 'robots.txt', '.nojekyll')


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, text=True).stdout


# ------------------------------------------------------------------------------------------------- classify
def _inject_rest(src: str) -> str | None:
    """inject.py with its Drone View part left out, as a comparable dump; None when it does not parse."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    body = tree.body
    if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], 'value', None), ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]   # the module docstring is prose
    keep = []
    for node in body:
        names = set()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names = {node.name}
        elif isinstance(node, ast.Assign):
            names = {t.id for t in node.targets if isinstance(t, ast.Name)}
            for t in node.targets:
                if isinstance(t, ast.Tuple):
                    names |= {e.id for e in t.elts if isinstance(e, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names = {node.target.id}
        if names and names <= INJECT_PILOT_NAMES:
            continue
        keep.append(ast.dump(node, include_attributes=False))
    return '\n'.join(keep)


def inject_change_is_drone_only(old: str | None, new: str | None) -> bool:
    if old is None or new is None:   # added or deleted: not a Drone View-only change
        return False
    a, b = _inject_rest(old), _inject_rest(new)
    return a is not None and b is not None and a == b


def classify(repo: Path, base: str, head: str) -> dict:
    """{'mode': 'fast'|'full', 'reason': str, 'changed': [paths]} for the change from base (last full build) to head."""
    out = {'mode': 'full', 'reason': '', 'changed': [], 'base': base, 'head': head}
    if not SHA_RE.fullmatch(base or '') or not SHA_RE.fullmatch(head or ''):
        out['reason'] = 'no last full build to start from'
        return out
    try:
        _git(repo, 'cat-file', '-e', base + '^{commit}')
        if subprocess.run(['git', '-C', str(repo), 'merge-base', '--is-ancestor', base, head]).returncode != 0:
            out['reason'] = f'the last full build ({base[:7]}) is not an ancestor of {head[:7]}'
            return out
        lines = _git(repo, 'diff', '--no-renames', '--name-only', base, head).split('\n')
    except subprocess.CalledProcessError as e:
        out['reason'] = f'git could not compare {base[:7]}..{head[:7]}: {e.stderr.strip()[:200]}'
        return out
    changed = sorted(p for p in lines if p)
    out['changed'] = changed
    other = []
    for p in changed:
        if DRONE_RE.match(p):
            continue
        if p == INJECT_REL:
            def show(sha):
                r = subprocess.run(['git', '-C', str(repo), 'show', f'{sha}:{p}'], capture_output=True, text=True)
                return r.stdout if r.returncode == 0 else None
            if inject_change_is_drone_only(show(base), show(head)):
                continue
            other.append(p + ' (outside its Drone View part)')
            continue
        other.append(p)
    if other:
        out['reason'] = f'{len(other)} changed file(s) outside Drone View since the last full build, e.g. ' + ', '.join(other[:5])
        return out
    out['mode'] = 'fast'
    out['reason'] = (f'only Drone View files changed since the last full build {base[:7]} ({len(changed)} file(s))'
                     if changed else f'no change since the last full build {base[:7]}')
    return out


# ------------------------------------------------------------------------------------------------- estate identity
def estate_record(site: Path, sha: str, built: str, run: str) -> dict:
    cut = ''
    gp = site / 'build_graph.json'
    if gp.is_file():
        try:
            cut = json.loads(gp.read_text(encoding='utf-8')).get('cut', '')
        except (ValueError, OSError):
            cut = ''
    return {'schema': ESTATE_SCHEMA, 'sha': sha if SHA_RE.fullmatch(sha or '') else 'unknown',
            'built_utc': built if UTC_RE.fullmatch(built or '') else 'unknown', 'run': str(run or 'unknown'),
            'cut': cut,
            'what': 'The commit and time of the full build that made every Explore Code page, build_graph.json and the '
                    'search tables (the estate index). Drone View (pilot/) may be newer: see pilot/build.json.'}


def write_estate(site: Path, sha: str, built: str, run: str, out: Path | None = None) -> dict:
    rec = estate_record(site, sha, built, run)
    body = json.dumps(rec, sort_keys=True, indent=1) + '\n'
    (site / ESTATE_FILE).write_text(body, encoding='utf-8')
    if out:
        out.write_text(body, encoding='utf-8')
    return rec


def read_estate(site: Path) -> dict:
    p = site / ESTATE_FILE
    if not p.is_file():
        raise SystemExit(f'no {ESTATE_FILE} in {site}: the base is not a full build made with the fast path in place')
    rec = json.loads(p.read_text(encoding='utf-8'))
    if rec.get('schema') != ESTATE_SCHEMA or not SHA_RE.fullmatch(rec.get('sha', '')):
        raise SystemExit(f'{p} is not a usable estate identity: {rec!r}')
    return rec


# ------------------------------------------------------------------------------------------------- assemble
def _load_inject(cosmic: Path):
    spec = importlib.util.spec_from_file_location('inject_fast', cosmic / THEME_REL / 'inject.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _copy_tree(src: Path, dst: Path) -> None:
    """The site root is this repository's tree without .git and .github (as the full build's tar step)."""
    for item in src.iterdir():
        if item.name in ('.git', '.github'):
            continue
        target = dst / item.name
        if item.is_symlink():
            target.symlink_to(os.readlink(item))
        elif item.is_dir():
            shutil.copytree(item, target, symlinks=True, ignore=shutil.ignore_patterns('.git'))
        else:
            shutil.copy2(item, target)


def assemble(site: Path, cosmic: Path) -> dict:
    """Refresh, in place, only what a Drone View-only change can alter: the root copy of this repository and
    explore-code/pilot/ (with the drone/ short link). Every other explore-code file stays byte for byte."""
    ec = site / 'explore-code'
    if not (ec / 'index.html').is_file():
        raise SystemExit(f'not a full site (no explore-code/index.html): {site}')
    estate = read_estate(ec)
    keep_root = {n for n in ROOT_KEEP if not (cosmic / n).exists() or n == 'explore-code'}
    for item in list(site.iterdir()):
        if item.name in keep_root:
            continue
        shutil.rmtree(item) if item.is_dir() and not item.is_symlink() else item.unlink()
    _copy_tree(cosmic, site)
    inj = _load_inject(cosmic)
    shutil.rmtree(ec / 'pilot', ignore_errors=True)
    alias = ec / inj.DRONE_ALIAS[0]
    if alias.exists():
        alias.unlink()
    inj.sync_pilot(ec, {})   # the Pilot page gets no play tags (page_tags returns '' for it), so no versions are needed
    if (ec / 'pilot' / 'index.html').is_file():
        alias.parent.mkdir(parents=True, exist_ok=True)
        alias.write_text(inj.DRONE_ALIAS[1], encoding='utf-8')
    return {'estate': estate['sha'], 'pilot_files': sorted(p.name for p in (ec / 'pilot').iterdir())}


# ------------------------------------------------------------------------------------------------- stamp
def stamp(site: Path, mode: str, sha: str, built: str, run: str, changed: list[str]) -> dict:
    """Write both identities into pilot/build.json and the page: <meta name="pilot-estate"> beside pilot-build."""
    estate = read_estate(site)
    pilot = site / 'pilot'
    page, bj = pilot / 'index.html', pilot / 'build.json'
    if not page.is_file():
        raise SystemExit(f'no Drone View page at {page}')
    sha = sha if SHA_RE.fullmatch(sha or '') else 'unknown'
    consistent = sha != 'unknown' and sha == estate['sha']
    build = json.loads(bj.read_text(encoding='utf-8')) if bj.is_file() else {}
    build.update({
        'sha': sha, 'built_utc': built if UTC_RE.fullmatch(built or '') else build.get('built_utc', 'unknown'),
        'release': {'mode': mode, 'run': str(run or 'unknown')},
        'estate': {k: estate[k] for k in ('sha', 'built_utc', 'run', 'cut')},
        'consistent_with_estate': consistent,
        'changed_since_estate': [] if consistent else changed,
        'note': ('Drone View and the Explore Code estate index come from the same commit.' if consistent else
                 f'Drone View was released at {sha[:7]} on its own; the Explore Code pages and index are from the last '
                 f'full build at {estate["sha"][:7]} ({estate["built_utc"]}). Only the files in changed_since_estate differ.'),
    })
    bj.write_text(json.dumps(build, sort_keys=True) + '\n', encoding='utf-8')
    html = ESTATE_META_RE.sub('', page.read_text(encoding='utf-8'))
    tag = (f'<meta name="pilot-estate" content="{estate["sha"]}" data-built="{estate["built_utc"]}" '
           f'data-release="{mode}" data-consistent="{"true" if consistent else "false"}">')
    m = BUILD_META_RE.search(html)
    if m:
        html = html[:m.end()] + tag + html[m.end():]
    else:
        i = html.find('</head>')
        html = html if i < 0 else html[:i] + tag + html[i:]
    page.write_text(html, encoding='utf-8')
    return build


# ------------------------------------------------------------------------------------------------- generations
GEN_INDEX = 'pilot-generations.json'
GEN_SCHEMA = 'explore-pilot-generations-v1'
GEN_PREFIX = 'pilot-'
GEN_ID_RE = re.compile(r'^\d{12}-[0-9a-f]{7}$')
POINTER_REL = 'tools/explore/theme/pilot-live.json'


def _digest(folder: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in folder.rglob('*') if p.is_file()):
        h.update(f.relative_to(folder).as_posix().encode() + b'\0' + hashlib.sha256(f.read_bytes()).hexdigest().encode() + b'\n')
    return h.hexdigest()


def _gen_dirs(ec: Path) -> dict[str, Path]:
    return {d.name[len(GEN_PREFIX):]: d for d in ec.iterdir()
            if d.is_dir() and d.name.startswith(GEN_PREFIX) and GEN_ID_RE.match(d.name[len(GEN_PREFIX):])}


def read_pointer(path: Path | None) -> str | None:
    if not path or not path.is_file():
        return None
    gen = str(json.loads(path.read_text(encoding='utf-8')).get('generation', '')).strip()
    if not GEN_ID_RE.match(gen):
        raise SystemExit(f'{path}: "generation" must look like 202612062330-abcdef1, got {gen!r}')
    return gen


def publish(ec: Path, prev: Path | None, pointer: Path | None, sha: str, built: str, theme: Path | None = None) -> dict:
    """Carry every earlier generation forward unchanged, add this build as a new generation (or reuse the one already
    made from the same commit), and serve the generation the pointer names (or the newest when there is no pointer)."""
    pilot = ec / 'pilot'
    if not (pilot / 'index.html').is_file():
        raise SystemExit(f'no Drone View page at {pilot}')
    problems, chain = [], 'continued'
    old_index = {'generations': []}
    if prev and (prev / GEN_INDEX).is_file():
        old_index = json.loads((prev / GEN_INDEX).read_text(encoding='utf-8'))
        for g in old_index.get('generations', []):
            src, dst = prev / (GEN_PREFIX + g['id']), ec / (GEN_PREFIX + g['id'])
            if not src.is_dir():
                problems.append(f"generation {g['id']} is listed but missing from the last deployed site")
                continue
            if dst.exists():
                if _digest(dst) != _digest(src):
                    problems.append(f"generation {g['id']} differs between the base and the last deployed site")
                continue
            shutil.copytree(src, dst, symlinks=True)
            if (dst / seal.MANIFEST).is_file():   # sealed (GV1): every file against the generation's own manifest
                problems += seal.verify(dst)
    else:
        chain = ('started: no earlier generation list was available' + (f' ({prev})' if prev else '') +
                 '; generations published before this, if any, can be rebuilt from their commits')
    gens = []
    for g in old_index.get('generations', []):
        d = ec / (GEN_PREFIX + g['id'])
        if d.is_dir() and _digest(d) != g['digest']:
            problems.append(f"generation {g['id']} was edited after it was published (digest differs)")
        gens.append(g)
    if problems:
        raise SystemExit('drone_fast publish REFUSED:\n  ' + '\n  '.join(problems))
    sha = sha if SHA_RE.fullmatch(sha or '') else 'unknown'
    same = [g for g in gens if g.get('sha') == sha and sha != 'unknown']
    if same:
        new_id, created = same[-1]['id'], False
    else:
        stamp_ = re.sub(r'\D', '', built)[:12] if UTC_RE.fullmatch(built or '') else '000000000000'
        new_id, created = f'{stamp_}-{sha[:7] if sha != "unknown" else "0000000"}', True
        dst = ec / (GEN_PREFIX + new_id)
        if dst.exists():
            raise SystemExit(f'drone_fast publish REFUSED: {dst.name} exists already and is not in the list')
        # GV1: seal the build as this generation (SHA-256 manifest, integrity on every module tag, visible-failure
        # guard), compared with the generation it was cut from (the live one), before it becomes immutable
        base_gen = read_pointer(pointer) or (gens[-1]['id'] if gens else None)
        base_manifest = seal.read_manifest(ec / (GEN_PREFIX + base_gen)) if base_gen else None
        seal.seal(pilot, new_id, base_manifest, theme or HERE.parent / 'theme')
        shutil.copytree(pilot, dst, symlinks=True)
        bj = json.loads((dst / 'build.json').read_text(encoding='utf-8')) if (dst / 'build.json').is_file() else {}
        gens.append({'id': new_id, 'sha': sha, 'built_utc': built, 'digest': _digest(dst),
                     'release': bj.get('release', {}), 'estate_sha': (bj.get('estate') or {}).get('sha', 'unknown')})
    want = read_pointer(pointer)
    live = want or new_id
    if live not in {g['id'] for g in gens}:
        raise SystemExit(f'drone_fast publish REFUSED: the pointer names generation {live}, which was never published')
    if want:   # GV1: the pointer is the live composition; it must be checked and match the generation byte for byte
        bad = seal.gate(pointer, ec)
        if bad:
            raise SystemExit('drone_fast publish REFUSED (pointer gate):\n  ' + '\n  '.join(bad))
    # pilot/ is always a copy of the live generation (sealed), never the bare build; a new build that is not live stays
    # a preview at its own link
    shutil.rmtree(pilot)
    shutil.copytree(ec / (GEN_PREFIX + live), pilot, symlinks=True)
    index = {'schema': GEN_SCHEMA, 'live': live,
             'live_decided_by': POINTER_REL if want else 'no pointer file: the newest build is live',
             'preview': None if live == new_id else new_id, 'chain': chain,
             'layout': 'explore-code/pilot-<id>/ is generation <id>, never edited after it is published; '
                       'explore-code/pilot/ is a copy of the live one',
             'generations': gens}
    (ec / GEN_INDEX).write_text(json.dumps(index, sort_keys=True, indent=1) + '\n', encoding='utf-8')
    return {'live': live, 'new': new_id, 'created': created, 'count': len(gens), 'chain': chain}


# ------------------------------------------------------------------------------------------------- cli
def _gh_output(pairs: dict) -> None:
    path = os.environ.get('GITHUB_OUTPUT')
    if not path:
        return
    with open(path, 'a', encoding='utf-8') as f:
        for k, v in pairs.items():
            f.write(f'{k}={v}\n')


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('classify')
    c.add_argument('--repo', type=Path, required=True)
    c.add_argument('--base', default='')
    c.add_argument('--head', required=True)
    c.add_argument('--changed-out', type=Path)
    e = sub.add_parser('estate')
    e.add_argument('--site', type=Path, required=True)
    e.add_argument('--sha', required=True)
    e.add_argument('--built', required=True)
    e.add_argument('--run', required=True)
    e.add_argument('--out', type=Path)
    a = sub.add_parser('assemble')
    a.add_argument('--site', type=Path, required=True)
    a.add_argument('--cosmic', type=Path, required=True)
    s = sub.add_parser('stamp')
    s.add_argument('--site', type=Path, required=True)
    s.add_argument('--mode', choices=('full', 'drone-view-fast'), required=True)
    s.add_argument('--sha', required=True)
    s.add_argument('--built', required=True)
    s.add_argument('--run', required=True)
    s.add_argument('--changed', type=Path)
    g = sub.add_parser('publish')
    g.add_argument('--site', type=Path, required=True)
    g.add_argument('--prev', type=Path)
    g.add_argument('--pointer', type=Path)
    g.add_argument('--sha', required=True)
    g.add_argument('--built', required=True)
    o = ap.parse_args(argv)
    if o.cmd == 'classify':
        r = classify(o.repo, o.base.strip(), o.head.strip())
        if o.changed_out:
            o.changed_out.write_text(''.join(p + '\n' for p in r['changed']), encoding='utf-8')
        print(f"drone_fast classify: {r['mode']}: {r['reason']}")
        _gh_output({'mode': r['mode'], 'reason': r['reason'].replace('\n', ' ')})
    elif o.cmd == 'estate':
        r = write_estate(o.site, o.sha, o.built, o.run, o.out)
        print(f"drone_fast estate: {r['sha'][:7]} {r['built_utc']} run {r['run']}")
    elif o.cmd == 'assemble':
        r = assemble(o.site, o.cosmic)
        print(f"drone_fast assemble: Drone View refreshed onto the estate of {r['estate'][:7]} ({len(r['pilot_files'])} files)")
    elif o.cmd == 'publish':
        prev = o.prev if o.prev and o.prev.is_dir() else None
        r = publish(o.site, prev, o.pointer, o.sha, o.built)
        print(f"drone_fast publish: generation {r['new']} {'published' if r['created'] else 'already published'}; "
              f"live {r['live']}{' (preview ' + r['new'] + ')' if r['live'] != r['new'] else ''}; {r['count']} generations; chain {r['chain']}")
    else:
        changed = [l for l in o.changed.read_text(encoding='utf-8').split('\n') if l] if o.changed and o.changed.is_file() else []
        r = stamp(o.site, o.mode, o.sha, o.built, o.run, changed)
        print(f"drone_fast stamp: Drone View {r['sha'][:7]} on estate {r['estate']['sha'][:7]} "
              f"({'consistent' if r['consistent_with_estate'] else 'not the same commit'})")
    return 0


if __name__ == '__main__':
    sys.exit(main())
