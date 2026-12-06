#!/usr/bin/env python3
"""Shared pins (Drone View <-> GridAtlas): every shared file is checked by hash on both sides (review R7 item 4).

Standard library only. Reads tools/explore/live/shared_pins.json (schema drone-view.shared-pins.v1).

Pin kinds:
  identical  the cosmic copy and the GridAtlas copy are the same bytes: sha256 of each must equal the pin.
  contains   the cosmic file and the GridAtlas file both contain every listed value (a tile URL and its credit).
             The GridAtlas file's own sha256 is information: a change upstream WARNs, a missing value FAILs.
  vendored   code copied from GridAtlas at a fixed commit, not byte-identical: each origin file is pinned by its git
             blob id at source_ref, and the cosmic file's header must name source_ref and every one of those ids.
  raw-commit a raw.githubusercontent.com fallback base in a cosmic file is pinned to one 40-hex commit (B09, review R8
             item 4): the file must hold prefix + commit + suffix. Still the unpinned form (prefix + main + suffix) with a
             'pending' note: WARN naming the package whose hunk pins it. Any other ref: FAIL. Remote: a probe file at that
             commit must answer, with the pinned sha256 (a commit's files never change). The 40-hex rule itself is
             B09's test (rule_test); this check says which commit.

Modes:
  --local    (default) the cosmic side only. No network. Runs in the pilot-gate CI job before every build.
  --remote   also the GridAtlas side, fetched from raw.githubusercontent.com (gridatlas.ref, default main; vendored
             files at their source_ref). A file that is not there (404) is UNKNOWN "not published", never PASS.
             A refused connection (this machine's proxy, no network) is UNKNOWN "not reachable".
  --gridatlas-dir DIR   read the GridAtlas side from a local clone instead of the network (at --gridatlas-rev, default
             the working tree; vendored files always at their source_ref through git).

Row results: PASS, WARN, FAIL, UNKNOWN. Exit codes: 0 = no FAIL (UNKNOWN rows are listed, and are never a pass),
1 = at least one FAIL, 2 = could not run (pins file unreadable, or --remote and no GridAtlas copy could be reached at
all). The table goes to stdout and to $GITHUB_STEP_SUMMARY; --out writes JSON.

--self-test flips one byte in a temporary copy of a pinned file and checks that the result FAILs naming that file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                 # the cosmic tree: tools/explore/live -> repo root
PINS = HERE / 'shared_pins.json'
UA = 'gridatlas-shared-pins-check/1 (+https://github.com/Ventusltd/cosmic)'
SCHEMA = 'drone-view.shared-pins.v1'
KINDS = ('identical', 'contains', 'vendored', 'raw-commit')


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_blob(b: bytes) -> str:
    return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()


def load(path: Path) -> dict:
    doc = json.loads(path.read_text(encoding='utf-8'))
    if doc.get('schema') != SCHEMA:
        raise ValueError(f'schema is {doc.get("schema")!r}, want {SCHEMA}')
    ids = set()
    for p in doc.get('pins') or []:
        if p.get('kind') not in KINDS:
            raise ValueError(f'pin {p.get("id")!r}: kind {p.get("kind")!r} not one of {KINDS}')
        if not p.get('id') or p['id'] in ids:
            raise ValueError(f'pin id {p.get("id")!r} missing or repeated')
        ids.add(p['id'])
        if not p.get('cosmic'):
            raise ValueError(f'pin {p["id"]}: no cosmic path')
    if not ids:
        raise ValueError('no pins')
    return doc


# ---------------------------------------------------------------- the cosmic side (no network)
def check_local(pin: dict, root: Path) -> dict:
    f = root / pin['cosmic']
    row = {'id': pin['id'], 'side': 'cosmic', 'file': pin['cosmic']}
    if not f.is_file():
        return dict(row, status='FAIL', reason=f'{pin["cosmic"]} is missing')
    b = f.read_bytes()
    k = pin['kind']
    if k == 'identical':
        got = sha256(b)
        if got != pin['sha256']:
            return dict(row, status='FAIL', reason=f'{pin["cosmic"]} sha256 {got[:12]}... is not the pinned '
                        f'{pin["sha256"][:12]}... (change the shared file on both sides and the pin together)', sha256=got)
        return dict(row, status='PASS', reason=f'sha256 {got[:12]}... as pinned', sha256=got)
    t = b.decode('utf-8', 'replace')
    if k == 'raw-commit':
        want = pin['prefix'] + pin['commit'] + pin['suffix']
        if want in t:
            return dict(row, status='PASS', reason=f'fallback pinned at {pin["commit"][:12]}')
        if pin.get('pending') and pin['prefix'] + pin.get('unpinned', 'main') + pin['suffix'] in t:
            return dict(row, status='WARN', reason=f'still {pin.get("unpinned", "main")}, not {pin["commit"][:12]}: pending {pin["pending"]}')
        return dict(row, status='FAIL', reason=f'{pin["cosmic"]} does not hold {want}')
    if k == 'contains':
        miss = [v for v in pin['values'] if v not in t]
        if miss:
            return dict(row, status='FAIL', reason=f'{pin["cosmic"]} lacks {miss}')
        return dict(row, status='PASS', reason=f'contains all {len(pin["values"])} pinned values')
    # vendored: the header names the source commit and every origin blob id in the pins
    miss = [x['path'] for x in pin['blobs'] if x['git_blob'] not in t or x['path'] not in t]
    if pin['source_ref'] not in t:
        return dict(row, status='FAIL', reason=f'{pin["cosmic"]} does not name the source commit {pin["source_ref"][:12]}')
    if miss:
        return dict(row, status='FAIL', reason=f'{pin["cosmic"]} header does not name the pinned blob of {miss}')
    return dict(row, status='PASS', reason=f'header names {pin["source_ref"][:12]} and all {len(pin["blobs"])} origin blobs')


# ---------------------------------------------------------------- the GridAtlas side
class Source:
    """Reads GridAtlas files from raw.githubusercontent.com or from a local clone. get() returns bytes, or
    ('missing', why) for a file that is not there, or ('unreachable', why) when nothing can be said."""

    def __init__(self, doc: dict, gdir: str | None, grev: str | None, timeout: float):
        g = doc.get('gridatlas') or {}
        self.raw = (g.get('raw') or 'https://raw.githubusercontent.com/Ventusltd/gridatlas/').rstrip('/') + '/'
        self.ref = g.get('ref') or 'main'
        self.dir = Path(gdir) if gdir else None
        self.rev = grev
        self.timeout = timeout

    def where(self, ref: str | None = None) -> str:
        if self.dir:
            return f'{self.dir}@{ref or self.rev or "worktree"}'
        return f'{self.raw}{ref or self.ref}/'

    def get(self, path: str, ref: str | None = None):
        if self.dir:
            rev = ref or self.rev
            if rev:
                r = subprocess.run(['git', '-C', str(self.dir), 'show', f'{rev}:{path}'], capture_output=True)
                if r.returncode == 0:
                    return r.stdout
                err = r.stderr.decode('utf-8', 'replace').strip()
                if 'unknown revision' in err or 'bad revision' in err or 'invalid object' in err:
                    return ('unreachable', f'{rev[:12]} not in {self.dir}')
                return ('missing', f'not at {rev[:12]}')
            f = self.dir / path
            return f.read_bytes() if f.is_file() else ('missing', 'not in the clone')
        return self.fetch(self.raw + (ref or self.ref) + '/' + path, ref or self.ref)

    def fetch(self, url: str, ref: str = ''):
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*', 'Cache-Control': 'no-cache'})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.read()
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                return ('missing', f'404 at {ref[:12] if ref else url}')
            if ex.code in (403, 407) and os.environ.get('https_proxy', os.environ.get('HTTPS_PROXY')):
                return ('unreachable', f'HTTP {ex.code} (proxy?)')
            return ('error', f'HTTP {ex.code}')
        except (urllib.error.URLError, OSError) as ex:
            return ('unreachable', str(getattr(ex, 'reason', ex)))


def check_remote(pin: dict, src: Source) -> dict:
    k = pin['kind']
    row = {'id': pin['id'], 'side': 'gridatlas'}
    if k == 'vendored':
        bad, unknown, ok = [], [], 0
        for x in pin['blobs']:
            b = src.get(x['path'], pin['source_ref'])
            if isinstance(b, tuple):
                unknown.append(f'{x["path"]} ({b[1]})')
            elif git_blob(b) != x['git_blob']:
                bad.append(x['path'])
            else:
                ok += 1
        row['file'] = f'{len(pin["blobs"])} origin files at {pin["source_ref"][:12]}'
        if bad:
            return dict(row, status='FAIL', reason=f'blob id differs from the pin for {bad}')
        if unknown:
            return dict(row, status='UNKNOWN', reason=f'unknown: {ok} match, {len(unknown)} not readable: {unknown[:3]}',
                        reachable=ok > 0)
        return dict(row, status='PASS', reason=f'all {ok} origin blobs match at {pin["source_ref"][:12]}')
    if k == 'raw-commit':
        row['side'] = pin['prefix'].rstrip('/').rsplit('/', 1)[-1]   # gridatlas or pipelinenews
        row['file'] = pin['prefix'].split('githubusercontent.com/')[-1] + pin['commit'][:12] + '/' + pin['probe']
        url = pin['prefix'] + pin['commit'] + '/' + pin['probe']
        b = src.fetch(url) if not src.dir or 'Ventusltd/gridatlas/' not in pin['prefix'] else src.get(pin['probe'], pin['commit'])
        if isinstance(b, tuple):
            kind, why = b
            if kind == 'missing':
                return dict(row, status='FAIL', reason=f'the pinned commit does not hold {pin["probe"]} ({why})')
            return dict(row, status='UNKNOWN', reason=f'unknown: not reachable from this machine ({why})', reachable=False)
        got = sha256(b)
        if pin.get('probe_sha256') and got != pin['probe_sha256']:
            return dict(row, status='FAIL', reason=f'{pin["probe"]} at {pin["commit"][:12]} sha256 {got[:12]}... is not the pinned {pin["probe_sha256"][:12]}...')
        return dict(row, status='PASS', reason=f'probe answers at {pin["commit"][:12]}, sha256 as pinned', sha256=got)
    path = pin.get('gridatlas')
    row['file'] = path
    if not path:
        return dict(row, status='UNKNOWN', reason='unknown: no GridAtlas path pinned', reachable=False)
    b = src.get(path)
    if isinstance(b, tuple):
        kind, why = b
        if kind == 'missing':
            return dict(row, status='UNKNOWN', reason=f'unknown: not published ({why})', reachable=True)
        if kind == 'unreachable':
            return dict(row, status='UNKNOWN', reason=f'unknown: not reachable from this machine ({why})', reachable=False)
        return dict(row, status='FAIL', reason=f'{why} from {src.where()}')
    if k == 'identical':
        got = sha256(b)
        if got != pin['sha256']:
            return dict(row, status='FAIL', reason=f'GridAtlas {path} sha256 {got[:12]}... is not the pinned {pin["sha256"][:12]}...', sha256=got)
        return dict(row, status='PASS', reason=f'sha256 {got[:12]}... as pinned', sha256=got)
    t = b.decode('utf-8', 'replace')
    miss = [v for v in pin['values'] if v not in t]
    if miss:
        return dict(row, status='FAIL', reason=f'GridAtlas {path} no longer contains {miss}')
    got = sha256(b)
    if pin.get('gridatlas_sha256') and got != pin['gridatlas_sha256']:
        return dict(row, status='WARN', reason=f'values present; the file changed upstream (sha256 {got[:12]}..., pinned '
                    f'{pin["gridatlas_sha256"][:12]}...): look and update the pin', sha256=got)
    return dict(row, status='PASS', reason='values present; file as pinned', sha256=got)


# ---------------------------------------------------------------- run
def run(pins_path: Path, root: Path, remote: bool, gdir: str | None, grev: str | None, timeout: float) -> tuple[int, list[dict], str]:
    doc = load(pins_path)
    rows = [check_local(p, root) for p in doc['pins']]
    if remote or gdir:
        src = Source(doc, gdir, grev, timeout)
        rows += [check_remote(p, src) for p in doc['pins']]
    fails = [r for r in rows if r['status'] == 'FAIL']
    unknown = [r for r in rows if r['status'] == 'UNKNOWN']
    far = [r for r in rows if r['side'] != 'cosmic']
    if fails:
        return 1, rows, f'FAIL: {len(fails)} of {len(rows)} pin checks' + (f'; {len(unknown)} unknown' if unknown else '')
    if far and all(r['status'] == 'UNKNOWN' and not r.get('reachable') for r in far):
        return 2, rows, 'COULD NOT RUN: no GridAtlas copy could be reached from this machine (unknown, not a pass)'
    side = 'cosmic and GridAtlas' if far else 'cosmic side only (--local)'
    v = f'PASS: {sum(r["status"] == "PASS" for r in rows)} of {len(rows)} pin checks, {side}'
    if unknown:
        v += f'; {len(unknown)} unknown, not a pass: ' + ', '.join(f'{r["id"]} ({r["reason"]})' for r in unknown)
    warns = [r for r in rows if r['status'] == 'WARN']
    if warns:
        v += f'; {len(warns)} warning(s)'
    return 0, rows, v


def table(rows: list[dict], verdict: str) -> str:
    out = ['### Shared pins (Drone View and GridAtlas)', '', '| Pin | Side | File | Result | Why |', '|---|---|---|---|---|']
    for r in rows:
        out.append(f'| {r["id"]} | {r["side"]} | `{r.get("file", "")}` | {r["status"]} | {r["reason"]} |')
    return '\n'.join(out) + f'\n\n**{verdict}**\n'


def self_test() -> int:
    """Flip one byte in a temporary copy of each identical pin's cosmic file: the check must FAIL naming that file."""
    doc = load(PINS)
    ok = True
    for pin in doc['pins']:
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            for p in doc['pins']:
                s = ROOT / p['cosmic']
                d = t / p['cosmic']
                d.parent.mkdir(parents=True, exist_ok=True)
                if s.is_file():
                    shutil.copyfile(s, d)
            f = t / pin['cosmic']
            b = bytearray(f.read_bytes())
            if pin['kind'] == 'identical':
                b[len(b) // 2] ^= 0x01
            elif pin['kind'] == 'contains':
                b = bytearray(bytes(b).replace(pin['values'][0].encode(), b'https://example.invalid/{z}/{x}/{y}.png'))
            elif pin['kind'] == 'raw-commit':
                good_url = pin['prefix'] + pin['commit'] + pin['suffix']
                if good_url.encode() not in b:   # this tree still has the unpinned form: write the pinned one first
                    b = bytearray(bytes(b).replace((pin['prefix'] + pin.get('unpinned', 'main') + pin['suffix']).encode(), good_url.encode()))
                b = bytearray(bytes(b).replace(good_url.encode(), (pin['prefix'] + 'c' * 40 + pin['suffix']).encode()))
            else:
                x = pin['blobs'][0]['git_blob']
                b = bytearray(bytes(b).replace(x.encode(), ('0' * 40).encode()))
            f.write_bytes(bytes(b))
            code, rows, verdict = run(PINS, t, False, None, None, 5)
            named = [r for r in rows if r['status'] == 'FAIL' and r['id'] == pin['id'] and pin['cosmic'] in r['reason']]
            good = code == 1 and len(named) == 1 and sum(r['status'] == 'FAIL' for r in rows) == 1
            print(f'self-test {pin["id"]} ({pin["kind"]}, one change in {pin["cosmic"]}): '
                  f'{"ok" if good else "WRONG"}: exit {code}; {verdict}')
            ok &= good
    code, rows, verdict = run(PINS, ROOT, False, None, None, 5)
    print(f'self-test this tree: {"ok" if code == 0 else "WRONG"}: {verdict}')
    ok &= code == 0
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--pins', default=str(PINS))
    ap.add_argument('--root', default=str(ROOT), help='the cosmic tree (default: the tree this file sits in)')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--local', action='store_true', help='cosmic side only (default)')
    g.add_argument('--remote', action='store_true', help='also fetch the GridAtlas copies from raw.githubusercontent.com')
    ap.add_argument('--gridatlas-dir', default=None, help='read the GridAtlas side from this clone instead')
    ap.add_argument('--gridatlas-rev', default=None, help='with --gridatlas-dir: a git revision (default: the working tree)')
    ap.add_argument('--timeout', type=float, default=30.0)
    ap.add_argument('--out', default='', help='JSON report path')
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    gha = os.environ.get('GITHUB_ACTIONS') == 'true'
    try:
        code, rows, verdict = run(Path(a.pins), Path(a.root), a.remote, a.gridatlas_dir, a.gridatlas_rev, a.timeout)
    except (OSError, ValueError, KeyError) as ex:
        print(f'could not run: {a.pins}: {ex}', file=sys.stderr)
        if gha:
            print(f'::error::shared pins check could not run: {ex}')
        return 2
    md = table(rows, verdict)
    print(md)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write(md + '\n')
    if gha:
        for r in rows:
            if r['status'] == 'FAIL':
                print(f'::error::shared pin FAIL {r["id"]} ({r["side"]}): {r["reason"]}')
            elif r['status'] in ('WARN', 'UNKNOWN'):
                print(f'::warning::shared pin {r["status"]} {r["id"]} ({r["side"]}): {r["reason"]}')
    if a.out:
        Path(a.out).write_text(json.dumps({'verdict': verdict, 'exit': code, 'rows': rows}, indent=1), encoding='utf-8')
    return code


if __name__ == '__main__':
    sys.exit(main())
