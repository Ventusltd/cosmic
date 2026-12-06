#!/usr/bin/env python3
"""The one browser run of the headless harness (A2, ACCELERATE-10): the twin scenarios of twins.json in Chromium.

Each scenario is a function of twin_probes.js, the same file twins_headless.mjs runs in node. This driver only builds
the page as every Drone View suite does (inject.py, a local server, every other host aborted, GridAtlas hosts answered
from the local clone), sets storage and viewport from twins.json, and saves what each scenario returns. It asserts
nothing: twins_compare.mjs puts the browser's numbers beside the harness's.

It starts a browser, so it runs ONLY through the slot, and its name keeps pytest from collecting it:
    cd <cosmic tree> && /tmp/vk/build/bin/brun.sh A2 python3 tools/explore/theme/headless/twins_browser.py --out FILE
Sites: "train" is the theme this file sits in (or $PILOT_THEME); "b11" is $TWIN_B11_THEME (a snapshot of pkg/B11 with
its pilot-grid hunk), skipped when absent. GridAtlas data: $GA_MIRROR (default /home/claude/gridatlas), read only.
Apache-2.0."""
from __future__ import annotations

import argparse, functools, http.server, importlib.util, json, os, re, shutil, socketserver, subprocess, sys, tempfile, threading, time
from pathlib import Path
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent
THEME = Path(os.environ.get('PILOT_THEME') or HERE.parent).resolve()
B11 = Path(os.environ.get('TWIN_B11_THEME', '/tmp/vk/build/A2/scratch/b11theme'))
GA_MIRROR = Path(os.environ.get('GA_MIRROR', '/home/claude/gridatlas'))
REL = 'atlas/releases/202608300453-atlas-v9/data/'
SPEC = json.loads((HERE / 'twins.json').read_text(encoding='utf-8'))
PROBES = (HERE / 'twin_probes.js').read_text(encoding='utf-8')
SITES = {'train': THEME, 'b11': B11}
LIMIT_MS = {'strayLine': 40000, 'dupLabel': 90000, 'h13': 120000, 'h17': 90000, 'wideKinds': 200000}
BUDGET_S = 500          # brun.sh stops the command at 600 s: scenarios not started by then are recorded as skipped
MIME = {'.geojson': 'application/geo+json', '.json': 'application/json', '.js': 'text/javascript', '.html': 'text/html', '.png': 'image/png', '.csv': 'text/csv'}
GA_PREFIX = ('https://gridatlas.globalgrid2050.com/', 'https://raw.githubusercontent.com/Ventusltd/gridatlas/', 'https://ventusltd.github.io/gridatlas/')


def twin_block(text: str, name: str):
    m = re.search(r'^' + name + r'\s*=\s*r?"""(.*?)"""', text, re.S | re.M)
    return m.group(1).strip() if m else None


def rules_blocks(theme: Path):
    for t in (theme, THEME):
        f = t / 'test_highway_rules.py'
        if f.is_file():
            text = f.read_text(encoding='utf-8')
            out = {k: twin_block(text, k) for k in ('PROBE', 'LAYERS', 'NAV', 'SUBS_COUNT', 'INIT')}
            if all(out.values()):
                return out
    return None


def chromium() -> str:
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


def git_sha(d: Path):
    try:
        return subprocess.run(['git', '-C', str(d), 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


def build_site(theme: Path, fx: Path) -> Path:
    """The published page, as the other suites build it: inject.py's own copy and tags."""
    spec = importlib.util.spec_from_file_location('inject_twins_%d' % abs(hash(str(theme))), theme / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    site = Path(tempfile.mkdtemp(prefix='twins-site-'))
    vers = inj.copy_assets(site); inj.sync_pilot(site, vers)
    (site / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (site / 'favicon.ico').write_bytes(b'')
    (site / 'theme').mkdir(exist_ok=True); (site / 'theme' / 'play-index.json').write_text('{}')
    shutil.copytree(fx, site / 'ga')
    return site


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(site: Path):
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(site)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, 'http://127.0.0.1:%d/pilot/index.html' % srv.server_address[1]


def mirror_file(url: str):
    """The local file for a GridAtlas URL (the rule of test_highway_rules.py mirror_route), or None."""
    u = urlsplit(url); p = unquote(u.path)
    if u.netloc == 'raw.githubusercontent.com':
        rel = p.split('/', 4)[4] if p.count('/') >= 4 else ''          # /Ventusltd/gridatlas/<ref>/<rel>
    elif u.netloc == 'ventusltd.github.io':
        rel = p.split('/gridatlas/', 1)[-1]
    else:
        rel = p.lstrip('/')
    if not rel or rel.endswith('/'):
        return None
    f = (GA_MIRROR / rel).resolve()
    return f if str(f).startswith(str(GA_MIRROR.resolve()) + os.sep) and f.is_file() else None


def make_router(mirror: bool):
    def router(route):
        u = route.request.url
        if u.startswith('http://127.0.0.1'):
            return route.continue_()
        if mirror and u.startswith(GA_PREFIX):
            f = mirror_file(u)
            if f is not None:
                return route.fulfill(status=200, body=f.read_bytes(), headers={'content-type': MIME.get(f.suffix, 'application/octet-stream'), 'access-control-allow-origin': '*'})
            return route.fulfill(status=404, body='not in local mirror', headers={'access-control-allow-origin': '*'})
        return route.abort()
    return router


def fill(a, rules):
    return rules if a == '@rules' else SPEC['A'] if a == '@A' else SPEC['REGIONAL'] if a == '@REGIONAL' else a


RUN = """([name, args, limit]) => Promise.race([__twin[name].apply(null, args),
  new Promise((_, rej) => setTimeout(() => rej(new Error('twin: scenario ' + name + ' passed its limit of ' + limit + ' ms')), limit))])"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default='/tmp/vk/build/A2/twins-browser.json')
    ap.add_argument('--only', default='')
    ap.add_argument('--dry', action='store_true', help='build the sites and print the plan; start no browser')
    a = ap.parse_args(argv)
    only = [x for x in a.only.split(',') if x]
    t_start = time.time()
    fx = Path(tempfile.mkdtemp(prefix='twins-fx-'))
    subprocess.run(['node', str(HERE / 'twins_headless.mjs'), '--fixtures', str(fx)], check=True, capture_output=True, timeout=120, env=dict(os.environ, PILOT_THEME=str(THEME)))
    have_mirror = all((GA_MIRROR / REL / f).is_file() for f in ('grid_400kv.geojson', 'grid_275kv.geojson', 'grid_132kv.geojson', 'grid_66kv.geojson', 'grid_substations.geojson'))
    out = {'meta': {'engine': None, 'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'sites': {}, 'mirror': str(GA_MIRROR) if have_mirror else None}, 'scenarios': {}}
    served = {}
    plan = []
    for sc in SPEC['scenarios']:
        if only and sc['id'] not in only:
            continue
        theme = SITES[sc['site']]
        if not (theme / 'pilot.js').is_file() or not (theme / 'inject.py').is_file():
            out['scenarios'][sc['id']] = {'skipped': "no theme for site '%s' at %s" % (sc['site'], theme)}; continue
        if sc['data'] == 'mirror' and not have_mirror:
            out['scenarios'][sc['id']] = {'skipped': 'GridAtlas atlas-v9 files are not at %s' % (GA_MIRROR / REL)}; continue
        if sc['site'] not in served:
            site = build_site(theme, fx); srv, url = serve(site); served[sc['site']] = (srv, site, url)
            out['meta']['sites'][sc['site']] = {'theme': str(theme), 'sha': git_sha(theme)}
        plan.append(sc)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    save = lambda: Path(a.out).write_text(json.dumps(out, indent=1))
    save()
    if a.dry:
        for sc in plan:
            print('would run', sc['id'], 'on', served[sc['site']][2])
        print('dry run: no browser started; plan of %d scenarios, sites %s' % (len(plan), {k: v[2] for k, v in served.items()}))
        for srv, site, _ in served.values():
            srv.shutdown(); shutil.rmtree(site, ignore_errors=True)
        shutil.rmtree(fx, ignore_errors=True)
        return 0
    from playwright.sync_api import sync_playwright
    bad = 0
    with sync_playwright() as p:
        ch = chromium()
        browser = p.chromium.launch(**({'executable_path': ch} if ch else {}))
        out['meta']['engine'] = 'Chromium ' + browser.version
        for sc in plan:
            if time.time() - t_start > BUDGET_S:
                out['scenarios'][sc['id']] = {'skipped': 'the run passed %d s before this scenario could start' % BUDGET_S}; save(); continue
            t0 = time.time(); rec = {'ok': False}; ctx = None
            try:
                theme = SITES[sc['site']]; rules = rules_blocks(theme)
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=sc['dpr'],
                                          reduced_motion='reduce' if sc['reduced'] else 'no-preference')
                store = {k: (v if isinstance(v, str) else json.dumps(v)) for k, v in sc['storage'].items()}
                ctx.add_init_script('(() => { try { const s = %s; for (const k in s) localStorage.setItem(k, s[k]); } catch (e) {} })();' % json.dumps(store))
                ctx.add_init_script(PROBES)
                if sc.get('init') == '@rules.INIT':
                    ctx.add_init_script(rules['INIT'])
                ctx.route('**/*', make_router(sc['data'] == 'mirror'))
                pg = ctx.new_page(); errs = []
                pg.on('pageerror', lambda e, errs=errs: errs.append('pageerror: ' + str(e)[:300]))
                pg.on('console', lambda m, errs=errs: errs.append('console.error: ' + m.text[:300]) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
                url = served[sc['site']][2] + ('?ga=/ga/%s/' % sc['data'][3:] if sc['data'].startswith('fx:') else '') + sc['url']
                pg.goto(url, wait_until='load')
                if 'calibration' not in out['meta']:
                    out['meta']['calibration'] = pg.evaluate('() => ({ serial: __twin.serial(), font: __twin.labelFont(), ua: navigator.userAgent, dpr: devicePixelRatio, webdriver: navigator.webdriver })')
                limit = min(LIMIT_MS[sc['call']], max(5000, int((BUDGET_S - (time.time() - t_start)) * 1000)))   # never past the slot's 600 s
                rec['result'] = pg.evaluate(RUN, [sc['call'], [fill(x, rules) for x in sc['args']], limit])
                rec['ok'] = True; rec['errors'] = errs
            except Exception as e:   # one scenario's failure must not cost the others their only run
                rec['error'] = str(e)[:2000]; bad += 1
            finally:
                rec['seconds'] = round(time.time() - t0, 2)
                out['scenarios'][sc['id']] = rec; save()
                print('%s: %s in %.1f s' % (sc['id'], 'ran' if rec['ok'] else 'FAILED: ' + rec.get('error', '')[:300], rec['seconds']), flush=True)
                try:
                    if ctx is not None:
                        ctx.close()
                except Exception:
                    pass
        browser.close()
    for srv, site, _ in served.values():
        srv.shutdown(); shutil.rmtree(site, ignore_errors=True)
    shutil.rmtree(fx, ignore_errors=True)
    out['meta']['seconds'] = round(time.time() - t_start, 1); save()
    print('twins: %d scenarios ran, %d failed, %d skipped in %.0f s; written %s' % (sum(1 for s in out['scenarios'].values() if s.get('ok')), bad,
          sum(1 for s in out['scenarios'].values() if 'skipped' in s), time.time() - t_start, a.out), flush=True)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
