#!/usr/bin/env python3
"""clean/ci.py: produce the clean manifest on the build machine, from the build's own outputs (no /tmp inputs).

    python tools/explore/clean/ci.py --graph _site/explore-code/build_graph.json --src clones \
        --work _work/clean --out _work/clean/manifest.json

Steps (each a subprocess with its own timeout; outputs stay under --work):
  noise      clean/noise.py                                  REQUIRED
  identity   identity/genome.py --lite (keys only)            REQUIRED for families
  families   clean/families.py                               REQUIRED
  units      vedic-/fingerprints/extract.py + clean/units.py  optional: skipped with a warning when the fingerprint
             units cannot be made here (no vedic- clone, extract fails or times out)
  apply      clean/apply.py --approve                        REQUIRED

Fail-safe: if a required step fails, or the manifest fails its sanity check (every file accounted for, at most
--max-share of files set aside), no manifest is written and the script exits 1, so the site is published without
the cleaned view. Nothing is deleted anywhere: the manifest only says which files leave the main view, and why.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EXPLORE = os.path.dirname(HERE)


def warn(msg):
    print('[clean] WARNING: %s' % msg, file=sys.stderr)
    if os.environ.get('GITHUB_ACTIONS'):
        print('::warning::clean: %s' % msg)


def run(name, argv, timeout):
    t = time.time()
    print('[clean] %s: %s' % (name, ' '.join(argv[1:])), flush=True)
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        warn('%s timed out after %d s' % (name, timeout))
        return False
    if p.returncode != 0:
        tail = (p.stderr or p.stdout or '').strip().splitlines()[-4:]
        warn('%s exited %d: %s' % (name, p.returncode, ' | '.join(tail)))
        return False
    print('[clean] %s: ok (%.1f s) %s' % (name, time.time() - t, (p.stdout or '').strip().splitlines()[-1:]), flush=True)
    return True


def sane(manifest_path, graph_path, max_share):
    """Why the manifest must not be used, or None when it is fine."""
    try:
        man = json.load(open(manifest_path, encoding='utf-8'))
        n = len(json.load(open(graph_path, encoding='utf-8'))['files'])
    except (OSError, ValueError, KeyError) as e:
        return 'unreadable (%s)' % e
    if man.get('schema') != 'clean-manifest-v1':
        return 'schema is %r' % man.get('schema')
    kept, aside = len(man.get('main_view') or []), len(man.get('set_aside') or [])
    if kept + aside != n:
        return 'main view %d + set aside %d != %d files' % (kept, aside, n)
    if aside > max_share * n:
        return '%d of %d files set aside, above the %.0f%% limit' % (aside, n, max_share * 100)
    if any(not r.get('reason') for r in man['set_aside']):
        return 'a set-aside file has no reason'
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--graph', required=True)
    ap.add_argument('--src', required=True, help='folder with one clone per public repository')
    ap.add_argument('--work', required=True, help='scratch folder for proposals (not published)')
    ap.add_argument('--out', required=True, help='manifest path, written only when every required step passed')
    ap.add_argument('--fingerprints', default='', help='vedic-/fingerprints (default <src>/vedic-/fingerprints)')
    ap.add_argument('--max-share', type=float, default=0.25)
    ap.add_argument('--timeout', type=int, default=900)
    a = ap.parse_args(argv)
    py = sys.executable
    work, props = os.path.abspath(a.work), os.path.join(os.path.abspath(a.work), 'proposals')
    os.makedirs(props, exist_ok=True)
    if os.path.exists(a.out):
        os.remove(a.out)
    for stale in ('noise.json', 'families.json', 'units.json'):
        if os.path.exists(os.path.join(props, stale)):
            os.remove(os.path.join(props, stale))
    ok = run('noise', [py, os.path.join(HERE, 'noise.py'), '--graph', a.graph, '--src', a.src,
                       '--out', os.path.join(props, 'noise.json'), '--copy', ''], a.timeout)
    ok = ok and run('identity', [py, os.path.join(EXPLORE, 'identity', 'genome.py'), '--lite', '--graph', a.graph,
                                 '--src', a.src, '--out', os.path.join(work, 'identity')], a.timeout)
    ok = ok and run('families', [py, os.path.join(HERE, 'families.py'), '--graph', a.graph, '--src', a.src,
                                 '--identity', os.path.join(work, 'identity', 'identity-files.json'),
                                 '--out', work], a.timeout)
    if not ok:
        warn('a required cleaning step failed; the site is published without the cleaned view')
        return 1
    fp = a.fingerprints or os.path.join(a.src, 'vedic-', 'fingerprints')
    if os.path.isfile(os.path.join(fp, 'extract.py')):
        units = os.path.join(work, 'fingerprints', 'units.parquet')
        if run('fingerprints', [py, os.path.join(fp, 'extract.py'), '--src', a.src,
                                '--out', os.path.dirname(units)], a.timeout) and os.path.isfile(units):
            rules = os.path.join(fp, 'rules.json')
            if not run('units', [py, os.path.join(HERE, 'units.py'), '--graph', a.graph, '--units', units,
                                 '--src', a.src, '--out', os.path.join(props, 'units.json'),
                                 '--shares', os.path.join(work, 'unit-shares.json')]
                       + (['--rules', rules] if os.path.isfile(rules) else []), a.timeout):
                warn('units skipped; the manifest uses noise and families only')
        else:
            warn('fingerprint units not made; units skipped')
    else:
        warn('no %s/extract.py; units skipped' % fp)
    tmp = a.out + '.tmp'
    if not run('apply', [py, os.path.join(HERE, 'apply.py'), '--graph', a.graph, '--proposals', props,
                         '--src', a.src, '--out', tmp, '--approve'], a.timeout):
        warn('apply.py failed; the site is published without the cleaned view')
        return 1
    why = sane(tmp, a.graph, a.max_share)
    if why:
        warn('manifest refused: %s; the site is published without the cleaned view' % why)
        return 1
    os.replace(tmp, a.out)
    man = json.load(open(a.out, encoding='utf-8'))
    print('[clean] manifest: %d files, %d in the main view, %d set aside %s' % (
        man['counts']['files'], man['counts']['main_view'], man['counts']['set_aside'],
        json.dumps(man['counts'].get('by_category', {}))), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
