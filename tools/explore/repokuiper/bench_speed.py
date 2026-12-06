#!/usr/bin/env python3
"""bench_speed.py (K5, TACHYON-29): how fast does a person find a file in Kuiper, with "go" versus by hand?

Serves a built explore-code folder over 127.0.0.1 and, in Chromium at 390x844 (phone, touch), times
"find these 5 files", every trial starting on the estate page kuiper/index.html:

  go      tap "go", type the shortest path suffix that puts the file first, tap the result: the galaxy flies
          into the repository's star straight to the file (done when its card is up)
  manual  the best a person could do by hand, executed by machine: tap the repository's star (travelling into its
          group first if needed), tap "open its Kuiper", then tap into each folder on the way and tap the file
          (done when its card is up); every tap is a real touch at the point a person would touch

The five files are the middle file (by path) of each of the five largest repositories: no cherry-picking.
Reports, per file and in total: seconds (wall clock, machine-executed, animations included), taps, typed characters,
and a human estimate from the keystroke-level model (KLM: find-and-tap 1.1 s pointing + 0.2 s touch + 1.35 s
looking for the next target before each manual tap; 0.28 s per typed character; one 1.35 s think before typing).

    python3 bench_speed.py <explore-code folder> [--json out.json]
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import re
import sys
import threading
import time

KLM_TAP, KLM_LOOK, KLM_CHAR = 1.3, 1.35, 0.28

PICK = r"""(target) => {
  // the next touch a person would make to reach body `target` on this page: [x, y, kind] or null when it is visible
  const K = KUIPER, A = K.arr, v = K.view(), safe = K.safeTop + 6;
  const onScreen = (x, y) => x > 8 && x < K.W - 8 && y > safe && y < v.cy + v.h / 2 - 6;
  const f = A.bfo[target];
  const chain = []; for (let g = f; g >= 0; g = A.fpar[g]) chain.unshift(g);
  const k = chain.indexOf(K.focus);
  const vis = K.visibleBodies();
  const bodyClear = (x, y, except) => vis.every((j) => {
    if (j === except) return true;
    const p = K.toScreen(A.bx[j], A.by[j]), r = Math.max(0.9, A.brw[j] * K.cam.s);
    return Math.hypot(p[0] - x, p[1] - y) > Math.max(r + 6, 16) + 2;
  });
  if (f === K.focus || (k >= 0 && !K.collapsed(f))) {
    const p = K.toScreen(A.bx[target], A.by[target]);
    if (onScreen(p[0], p[1])) return [p[0], p[1], 'body'];
  }
  if (k < 0) return [0, 0, 'back'];        // landed off the way (a sibling caught the tap): pull back one level
  const next = k + 1 < chain.length ? chain[k + 1] : f;
  const c = K.toScreen(A.fx[next], A.fy[next]), R = A.fr[next] * K.cam.s;
  // a point inside `next` where no body sits and no deeper folder off the chain would catch the tap
  const deeper = [];
  for (let g = 1; g < K.NF; g++) {
    if (A.fdepth[g] <= A.fdepth[next] || chain.includes(g)) continue;
    const Rg = A.fr[g] * K.cam.s; if (Rg < 14) continue;
    const q = K.toScreen(A.fx[g], A.fy[g]); deeper.push([q[0], q[1], Rg]);
  }
  for (const rr of [0.0, 0.3, 0.5, 0.7, 0.9, 0.97]) for (let a = 0; a < 24; a++) {
    const th = a / 24 * Math.PI * 2, x = c[0] + Math.cos(th) * R * rr, y = c[1] + Math.sin(th) * R * rr;
    if (!onScreen(x, y) || !bodyClear(x, y, -1)) continue;
    if (deeper.some((d) => Math.hypot(d[0] - x, d[1] - y) <= d[2])) continue;
    return [x, y, 'folder'];
  }
  return [c[0], c[1], 'folder-centre'];
}"""


def serve(folder):
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=folder))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def targets(site):
    ix = json.load(open(os.path.join(site, 'kuiper', 'api', 'index.json')))
    lk = json.load(open(os.path.join(site, 'kuiper', 'api', 'lookup.json')))
    out = []
    for r in sorted(ix['repos'], key=lambda r: -r['files'])[:5]:
        paths = sorted(lk['paths'][r['slug']])
        p = paths[len(paths) // 2]
        out.append({'repo': r['repo'], 'slug': r['slug'], 'path': p, 'i': lk['paths'][r['slug']][p]})
    return out


def settle(pg, ms=1600):
    """wait until the camera stops moving (or ms passes)"""
    t0, last = time.time(), None
    while time.time() - t0 < ms / 1000:
        cur = pg.evaluate('KUIPER.ready ? [KUIPER.cam.x, KUIPER.cam.y, KUIPER.cam.s, KUIPER.focus].map(v => +v.toFixed(3)).join() : ""')
        if cur and cur == last:
            return
        last = cur
        pg.wait_for_timeout(60)


def fresh(ctx, url, need_gx=True):
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('console', lambda m: m.type == 'error' and errs.append(m.text))
    pg.goto(url)
    pg.wait_for_function('window.__rkSpeed && window.__rkSpeed.ready' + (' && window.__gx' if need_gx else ''), timeout=20000)
    pg.evaluate('__rkSpeed.load()')
    pg.wait_for_function('__rkSpeed.find("index").length > 0', timeout=20000)
    settle(pg)
    return pg, errs


def query_for(pg, t):
    """what a person types: characters of the file name (or of its most distinctive word), one at a time, until the
    file comes first in the list; the shortest such query wins. Falls back to longer path suffixes."""
    name = t['path'].rsplit('/', 1)[-1]
    words = [name] + [w for w in re.split(r'[-_. ]+', name) if len(w) >= 3]
    first = lambda q: (lambda top: bool(top) and top[0] == t['slug'] and top[2] == t['path'])(
        pg.evaluate('(q) => __rkSpeed.find(q)[0]', q))
    best = None
    for w in words:
        for n in range(1, len(w) + 1):
            if best and n >= len(best):
                break
            if first(w[:n].lower()):
                best = w[:n].lower()
                break
    if best:
        return best
    segs = t['path'].split('/')
    for n in range(2, len(segs) + 1):
        q = '/'.join(segs[-n:])
        if first(q.lower()):
            return q.lower()
    return (t['slug'] + '/' + t['path']).lower()


def run_go(ctx, base, t):
    pg, errs = fresh(ctx, base + 'index.html')
    q = query_for(pg, t)
    star = pg.evaluate('(s) => KUIPER.D.files.findIndex(f => String(f[0]).toLowerCase() === s)', t['slug'])
    t0 = time.time()
    pg.tap('#kb-sp-go')
    pg.keyboard.type(q)
    pg.wait_for_selector('#kp-speed .sp-list li')
    pg.tap('#kp-speed .sp-list li >> nth=0')
    pg.wait_for_function('([b, j]) => __gx.sel && __gx.sel.i === b && __gx.sel.j === j', arg=[star, t['i']], timeout=20000)
    secs = time.time() - t0
    pg.close()
    return {'seconds': round(secs, 2), 'taps': 2, 'typed': len(q), 'query': q,
            'klm_seconds': round(KLM_LOOK + 2 * KLM_TAP + KLM_CHAR * len(q), 1), 'errors': errs}


def run_manual(ctx, base, t):
    pg, errs = fresh(ctx, base + 'index.html')
    star = pg.evaluate('(s) => KUIPER.D.files.findIndex(f => String(f[0]).toLowerCase() === s)', t['slug'])
    taps, notes = 0, []
    t0 = time.time()

    def reach(target, done_js):
        nonlocal taps
        for _ in range(40):
            if pg.evaluate(done_js):
                return True
            pick = pg.evaluate(PICK, target)
            if pick is None:
                notes.append('no tap point')
                return False
            if pick[2] == 'back':
                pg.tap('#tools button[data-k="Backspace"]')
                notes.append('back')
            else:
                pg.touchscreen.tap(pick[0], pick[1])
            taps += 1
            settle(pg)
            if pick[2] == 'body' and not pg.evaluate(done_js):      # crowded: a person would zoom in once
                pg.evaluate('(t) => { const p = KUIPER.toScreen(KUIPER.arr.bx[t], KUIPER.arr.by[t]); KUIPER.zoomAt(p[0], p[1], 2.5); }', target)
                taps += 1
                notes.append('zoom')
                settle(pg)
        return False

    reach(star, f'__rk.sel === {star}')
    # "open its Kuiper" on the star's card
    pg.tap('#card .links a >> nth=0')
    taps += 1
    pg.wait_for_function('window.__rkSpeed && window.__rkSpeed.ready', timeout=20000)
    settle(pg)
    ok = reach(t['i'], f'__rk.sel === {t["i"]}')
    secs = time.time() - t0
    pg.close()
    return {'seconds': round(secs, 2), 'taps': taps, 'typed': 0, 'ok': ok, 'notes': sorted(set(notes)),
            'klm_seconds': round(taps * (KLM_TAP + KLM_LOOK), 1), 'errors': errs}


def bench(site, width=390, height=844):
    from playwright.sync_api import sync_playwright
    srv = serve(site)
    base = 'http://127.0.0.1:%d/kuiper/' % srv.server_port
    rows = []
    try:
        with sync_playwright() as p:
            br = p.chromium.launch()
            ctx = br.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2,
                                 has_touch=True, is_mobile=True)
            ctx.add_init_script("try { localStorage.setItem('kuiper-nav-hint-v1', '1'); } catch (e) {}")
            for t in targets(site):
                rows.append({'file': t['slug'] + '/' + t['path'], 'go': run_go(ctx, base, t),
                             'manual': run_manual(ctx, base, t)})
            br.close()
    finally:
        srv.shutdown()
    tot = {m: {k: round(sum(r[m][k] for r in rows), 2) for k in ('seconds', 'taps', 'typed', 'klm_seconds')}
           for m in ('go', 'manual')}
    return {'viewport': [width, height], 'files': rows, 'total': tot,
            'errors': sorted({e for r in rows for m in ('go', 'manual') for e in r[m]['errors']})}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('site', help='built explore-code folder (with kuiper/ and kuiper/api/)')
    ap.add_argument('--json', help='write the full result here')
    a = ap.parse_args(argv)
    r = bench(a.site)
    for row in r['files']:
        g, m = row['go'], row['manual']
        print('%-70s go %5.2fs %d taps + %2d chars (KLM %4.1fs) | by hand %5.2fs %2d taps (KLM %4.1fs)%s'
              % (row['file'][:70], g['seconds'], g['taps'], g['typed'], g['klm_seconds'], m['seconds'], m['taps'],
                 m['klm_seconds'], '' if m.get('ok') else ' NOT REACHED'))
    t = r['total']
    print('TOTAL 5 files: go %.1fs, %d taps + %d chars (KLM %.1fs) | by hand %.1fs, %d taps (KLM %.1fs) | errors %d'
          % (t['go']['seconds'], t['go']['taps'], t['go']['typed'], t['go']['klm_seconds'], t['manual']['seconds'],
             t['manual']['taps'], t['manual']['klm_seconds'], len(r['errors'])))
    if a.json:
        json.dump(r, open(a.json, 'w'), indent=1)
    return 0 if not r['errors'] and all(x['manual'].get('ok') for x in r['files']) else 1


if __name__ == '__main__':
    sys.exit(main())
