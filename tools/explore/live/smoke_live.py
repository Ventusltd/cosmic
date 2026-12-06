#!/usr/bin/env python3
"""Live smoke test for Drone View: do the grid layers really load on the deployed site?

Opens the deployed page in real browsers with NO route interception and NO local mirror, in three profiles
(Chromium desktop 1366x768, Chromium phone (Pixel 7), WebKit phone (iPhone, 390x844)), and records every request
to a data host listed in live_urls.json: URL asked, final URL after redirects, status, access-control-allow-origin,
bytes, feature count, time, and which host finally served it (first choice, raw copy or old address).

Then it reads the app's own layer state through one small probe (PROBE_JS below; a PILOT rename is a one-line fix
there): every voltage class and the substations have features above the floor and draw operations above zero,
REPD loads and finds a known project, lightning loads without "could not load".

Exit codes
  0  PASS (possibly WITH WARNING: a file was served by a fallback host; printed loudly)
  1  FAIL (a reason is printed and written for every failure)
  2  COULD NOT RUN from this machine (site or a data host not reachable from the runner, or a browser engine
     missing). Exit 2 is never a pass.

Usage
  python3 smoke_live.py --url https://code.globalgrid2050.com/explore-code/pilot/ [--expect-marker TEXT]
  python3 smoke_live.py --selftest            # offline self-test: local build + routed fake hosts
  python3 smoke_live.py --selftest healthy,redirect --profiles chromium-desktop

Output (default ./live_smoke_out/): live_smoke.json, one screenshot per profile.
Honesty: a self-test result is about this script and the local build only, never about the live hosts.
"""
from __future__ import annotations

import argparse
import datetime as dt
import functools
import http.server
import importlib.util
import json
import os
import re
import shutil
import socketserver
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
URLS_FILE = HERE / 'live_urls.json'
THEME = Path(os.environ.get('SMOKE_THEME', str(HERE.parent / 'theme')))
GA_CLONE = Path(os.environ.get('GA_CLONE', '/home/claude/gridatlas'))
LIVE_DEFAULT = 'https://code.globalgrid2050.com/explore-code/pilot/'
VERSION = '1'

PASS, FAIL, CANNOT = 0, 1, 2

LONDON = (51.5079, -0.0990)          # central London: dense grid, UKPN area
KNOWN_REPD = 'Cleve Hill'            # a known operational REPD project (owner addendum 3)
FAIL_TEXT = re.compile(r'load failed|could not load', re.I)

PROFILES = {
    'chromium-desktop': {'engine': 'chromium', 'device': None, 'viewport': (1366, 768)},
    'chromium-phone': {'engine': 'chromium', 'device': 'Pixel 7', 'viewport': None},
    'webkit-phone': {'engine': 'webkit', 'device': 'iPhone 13', 'viewport': (390, 844)},
    # a slow phone: about 0.5 Mbit/s down, 400 ms latency (Chromium network emulation). Grid only, no REPD or
    # lightning (9.5 MB would take minutes). ADVISORY: its failures are reported loudly but do not fail the run
    # unless --strict-slow, because the app's own 8 s / 30 s timeouts are the thing being measured.
    'chromium-phone-slow': {'engine': 'chromium', 'device': 'Pixel 7', 'viewport': None, 'throttle_kbit': 500, 'latency_ms': 400,
                            'grid_only': True, 'advisory': True},
}
DEFAULT_PROFILES = ['chromium-desktop', 'chromium-phone', 'webkit-phone', 'chromium-phone-slow']

# Network-level failures that mean "this runner cannot reach the host", not "the host is broken".
RUNNER_BLOCK = re.compile(r'TUNNEL_CONNECTION_FAILED|PROXY|agent proxy|ERR_INTERNET_DISCONNECTED|Network is unreachable', re.I)

# ---- the one probe into the app (all PILOT names live here) ----
PROBE_JS = r"""
() => {
  const P = window.PILOT; if (!P || !P.layers) return { ok: false, why: 'window.PILOT missing' };
  const L = id => P.layers().find(l => l.id === id) || null;
  const api = id => { const l = L(id); return l && l._api ? l._api : null; };
  if (!window.__smoke) {
    const Q = window.__smoke = { ops: {}, colours: {}, cur: null };
    const wrap = () => P.layers().forEach(l => {
      if (!l.draw || l.__smw === l.draw) return;
      const d = l.draw; l.draw = function () { const prev = Q.cur; Q.cur = l.id; try { return d.apply(this, arguments); } finally { Q.cur = prev; } };
      l.__smw = l.draw; });
    wrap(); setInterval(wrap, 400);
    const C = CanvasRenderingContext2D.prototype;
    for (const m of ['stroke', 'fill', 'fillRect', 'arc', 'drawImage', 'fillText']) {
      const o = C[m]; C[m] = function () {
        if (Q.cur) { Q.ops[Q.cur] = (Q.ops[Q.cur] || 0) + 1;
          if (m === 'stroke' && Q.cur === 'grid') { const k = String(this.strokeStyle); Q.colours[k] = (Q.colours[k] || 0) + 1; } }
        return o.apply(this, arguments); }; }
  }
  return { ok: true };
}
"""

STATE_JS = r"""
() => {
  const P = window.PILOT; const L = id => (P && P.layers ? P.layers().find(l => l.id === id) : null) || null;
  const g = L('grid'), r = L('repd'), lg = L('lightning'), Q = window.__smoke || { ops: {}, colours: {} };
  const out = { grid: null, repd: null, lightning: null, ops: Q.ops, colours: Q.colours,
                layers: P && P.layers ? P.layers().map(l => ({ id: l.id, title: String(l.title || ''), visible: l.visible !== false })) : [],
                cam: P && P.camLL ? P.camLL() : null };
  if (g && g._api && g._api.state) { out.grid = {}; for (const k of Object.keys(g._api.state)) { const s = g._api.state[k]; out.grid[k] = { state: s.state, count: s.count, err: s.err || '' }; } }
  if (r && r._api) out.repd = { state: r._api.state(), count: r._api.count(), visible: r.visible !== false };
  if (lg && lg._api && lg._api.S) { const S = lg._api.S; out.lightning = { on: !!S.on, busy: !!S.busy, err: S.err || null,
      months: S.G ? S.G.months : null, loaded: S.G ? S.G.loaded : null, failed: S.G ? S.G.failed : null, flashes: S.G ? S.G.n : null,
      fetches: (lg._api.stats && lg._api.stats.fetches || []).slice(-40) }; }
  return out;
}
"""

ACT_JS = {
    'grid_all_on': "() => { const l = PILOT.layers().find(l => l.id === 'grid'); if (!l || !l._api) return false; ['400','275','132','66','subs'].forEach(k => l._api.setOn(k, true)); return true; }",
    'fly_london': "([la, lo]) => { const p = PILOT.flyTo(la, lo, { instant: true, alt: 1200, dist: 2500 }); if (p && p.catch) p.catch(() => {}); return true; }",
    'repd_on': "() => { const l = PILOT.layers().find(l => l.id === 'repd'); if (!l || !l._api) return false; PILOT.setLayerVisible('repd', true); l._api.load().catch(() => {}); return true; }",
    'repd_search': "(q) => { const l = PILOT.layers().find(l => l.id === 'repd'); if (!l || !l._api || l._api.state() !== 'ready') return null; return l._api.search(q, 5).map(x => { const r = l._api.rec(x.i) || {}; return { name: r.name, ref: r.repd_ref, status: r.status, technology: r.technology }; }); }",
    'lightning_on': "() => { const l = PILOT.layers().find(l => l.id === 'lightning'); if (!l || !l._api) return false; l._api.setOn(true); return true; }",
    'ops_reset': "() => { if (window.__smoke) { window.__smoke.ops = {}; window.__smoke.colours = {}; } return true; }",
    'fail_text': "(src) => { const rx = new RegExp(src, 'i'); const hits = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);"
                 " while (w.nextNode()) { const t = w.currentNode.nodeValue; if (rx.test(t)) { const e = w.currentNode.parentElement; hits.push(((e && e.closest('[id],[class]') || {}).className || '') + ': ' + t.trim().slice(0, 160)); } } return hits.slice(0, 20); }",
    'pilot_js': "() => { const s = [...document.scripts].map(s => s.src).find(u => /\\/pilot\\.js(\\?|$)/.test(u)); return s || null; }",
}

KV_COLOUR = {'400': '#4080ff', '275': '#ff4d4d', '132': '#33e666', '66': '#ffab2e'}


def utc():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def load_urls(path=URLS_FILE):
    d = json.loads(Path(path).read_text())
    for r in d['requests']:
        if 'path_pattern' in r:
            rx = re.escape(r['path_pattern']).replace(re.escape('{YYYY-MM}'), r'\d{4}-\d{2}')
            rx = re.sub(r'\\\{[A-Za-z_-]+\\\}', '[^/]+', rx)
            r['_rx'] = re.compile('^' + rx + '$')
    return d


def match_entry(urls, url, page_dir):
    """(entry, host key, index in the host order) for a data request URL, or None."""
    u = url.split('#', 1)[0].split('?', 1)[0]
    for r in urls['requests']:
        order = urls['host_order'][r['group']]
        for i, hk in enumerate(order):
            base = page_dir if hk == 'page' else urls['hosts'][hk]
            if not u.startswith(base):
                continue
            rest = u[len(base):]
            if ('path' in r and rest == r['path']) or ('_rx' in r and r['_rx'].match(rest)):
                return r, hk, i
    return None


def data_host_prefixes(urls):
    return [v for k, v in urls['hosts'].items() if k != 'page']


def count_of(entry, body):
    """feature count from the body; None (unknown) when it cannot be read; raises ValueError for non-JSON."""
    kind = entry.get('count')
    if not kind:
        return None
    head = body[:200].lstrip().lower()
    if head.startswith(b'<!doctype') or head.startswith(b'<html') or head.startswith(b'<'):
        raise ValueError('HTML returned for JSON')
    d = json.loads(body)
    v = d.get(kind) if isinstance(d, dict) else None
    if kind == 'nodes' and v is None and isinstance(d, dict):
        v = d.get('nodes')
    return len(v) if isinstance(v, list) else None


def reason_of(att):
    """one short reason for a failed attempt, from what the browser saw."""
    f = att.get('failure') or ''
    st = att.get('status')
    for hop in att.get('hops', []):
        loc = hop.get('location')
        if hop.get('status') and 300 <= hop['status'] < 400 and loc:
            a, b = urlsplit(hop['url']), urlsplit(loc if '://' in loc else hop['url'])
            if (a.scheme, a.netloc) != (b.scheme, b.netloc):
                return f'redirect across origins ({a.netloc} -> {b.netloc})' + ('' if hop.get('acao') else ', no allow-origin on the redirect: blocked by browser')
    if RUNNER_BLOCK.search(f):
        return 'runner cannot reach host (' + f + ')'
    if re.search(r'TIMED_OUT|timeout', f, re.I):
        return 'timeout (' + f + ')'
    if re.search(r'CERT|SSL', f, re.I):
        return 'bad certificate (' + f + ')'
    if re.search(r'NAME_NOT_RESOLVED|DNS', f, re.I):
        return 'host name does not resolve (' + f + ')'
    dv = att.get('devtools_failure') or {}
    if dv.get('cors'):
        return 'blocked by browser: CORS (%s)' % dv['cors'] + (', missing CORS header' if 'AllowOrigin' in dv['cors'] else '')
    if f and st and 200 <= st < 300 and not att.get('acao'):
        return 'missing CORS header: blocked by browser (status %d seen, no access-control-allow-origin)' % st
    if f:
        return 'blocked by browser, no readable status (' + f + ')'
    if st and not 200 <= st < 300:
        return 'HTTP %d' % st
    if att.get('content_error'):
        return att['content_error']
    return ''


# ---- network log ----
class NetLog:
    def __init__(self, urls, page_url, origin):
        self.urls, self.origin = urls, origin
        self.page_dir = page_url.split('#', 1)[0].split('?', 1)[0].rsplit('/', 1)[0] + '/'
        self.prefixes = data_host_prefixes(urls)
        self.reqs = []          # (request, t0)
        self.t0 = time.time()
        self.hop = {}           # id(request) -> response info of that hop
        self.cdp_url = {}       # Chromium only: CDP requestId -> url
        self.cdp_hop = {}       # url -> redirect or response seen by DevTools (also for responses the page may not read)
        self.cdp_fail = {}      # url -> loadingFailed (errorText, corsError, blockedReason)

    def attach_cdp(self, cdp):
        """Chromium: DevTools sees CORS-refused responses and redirects that Playwright reports only as a failure."""
        def hd(h, k):
            return next((v for kk, v in (h or {}).items() if kk.lower() == k), None)

        def sent(e):
            self.cdp_url[e['requestId']] = e['request']['url']
            r = e.get('redirectResponse')
            if r:
                self.cdp_hop.setdefault(r['url'], {'url': r['url'], 'status': r['status'], 'acao': hd(r.get('headers'), 'access-control-allow-origin'),
                                                   'location': hd(r.get('headers'), 'location'), 'via': 'devtools'})

        def got(e):
            r = e['response']
            self.cdp_hop.setdefault(r['url'], {'url': r['url'], 'status': r['status'], 'acao': hd(r.get('headers'), 'access-control-allow-origin'),
                                               'location': hd(r.get('headers'), 'location'), 'via': 'devtools'})

        def failed(e):
            u = self.cdp_url.get(e['requestId'])
            if u:
                self.cdp_fail[u] = {'error': e.get('errorText'), 'cors': (e.get('corsErrorStatus') or {}).get('corsError'),
                                    'blocked': e.get('blockedReason')}
        cdp.on('Network.requestWillBeSent', sent)
        cdp.on('Network.responseReceived', got)
        def extra(e):           # raw status and headers, also for a redirect the browser refused to follow
            u = self.cdp_url.get(e['requestId'])
            if u and u not in self.cdp_hop:
                h = e.get('headers')
                self.cdp_hop[u] = {'url': u, 'status': e.get('statusCode'), 'acao': hd(h, 'access-control-allow-origin'),
                                   'location': hd(h, 'location'), 'via': 'devtools'}
        cdp.on('Network.loadingFailed', failed)
        cdp.on('Network.responseReceivedExtraInfo', extra)

    def wanted(self, url):
        return any(url.startswith(p) for p in self.prefixes) or match_entry(self.urls, url, self.page_dir) is not None

    def on_request(self, req):
        if req.redirected_from is None and self.wanted(req.url):
            self.reqs.append([req, time.time(), req.url])

    def on_response(self, resp):
        try:
            h = resp.headers
        except Exception:
            h = {}
        self.hop[id(resp.request)] = {'url': resp.url, 'status': resp.status, 'acao': h.get('access-control-allow-origin'),
                                      'location': h.get('location'), 'content_type': h.get('content-type')}

    def rows(self):
        out = []
        for req, t0, asked in self.reqs:
            chain, r = [], req
            while r is not None:          # follow redirects to the last request
                chain.append(r)
                r = r.redirected_to
            last = chain[-1]
            hops = [dict(self.hop.get(id(x), {'url': x.url})) for x in chain]
            if hops and urlsplit(hops[0].get('url', '')).hostname != urlsplit(asked).hostname:
                hops[0]['url'] = asked         # self-test only: the fake host stands in for the asked one
            def dvt(table, x):   # DevTools keeps the URL the page asked for; a self-test route may rewrite x.url
                return table.get(x.url) or (table.get(asked) if x is chain[0] else None)
            for x, hp in zip(chain, hops):     # fill hops Playwright did not report from DevTools
                if hp.get('status') is None and dvt(self.cdp_hop, x):
                    hp.update({k: v for k, v in dvt(self.cdp_hop, x).items() if k != 'url'})
            if last.failure and dvt(self.cdp_hop, last) and len(hops) == len(chain):
                dv = dvt(self.cdp_hop, last)
                if dv.get('location') and dv.get('status', 0) // 100 == 3:
                    hops.append({'url': dv.get('location'), 'status': None, 'note': 'redirect target refused by the browser'})
                    hops[-2].update({k: v for k, v in dv.items() if k != 'url'})
                elif hops[-1].get('status') is None:
                    hops[-1].update({k: v for k, v in dv.items() if k != 'url'})
            info = hops[-1] if hops[-1].get('status') is not None or len(hops) == 1 else hops[-2]
            fail = last.failure
            row = {'url': asked, 'final_url': last.url if len(chain) > 1 else asked, 'redirects': len(chain) - 1, 'hops': hops,
                   'status': info.get('status'), 'acao': info.get('acao'), 'content_type': info.get('content_type'),
                   'failure': fail, 'devtools_failure': self.cdp_fail.get(last.url) or self.cdp_fail.get(asked), 'bytes': None, 'features': None, 'content_error': None,
                   'ms': None, 't_start_s': round(t0 - self.t0, 2)}
            try:
                tm = last.timing
                if tm and tm.get('responseEnd', -1) >= 0:
                    row['ms'] = round(tm['responseEnd'])
            except Exception:
                pass
            m = match_entry(self.urls, asked, self.page_dir)
            row['entry'], row['host'], row['host_index'] = (m[0]['id'], m[1], m[2]) if m else (None, urlsplit(asked).netloc, None)
            if not fail and row['status'] and 200 <= row['status'] < 300:
                try:
                    body = last.response().body()
                    row['bytes'] = len(body)
                    if m:
                        try:
                            row['features'] = count_of(m[0], body)
                        except ValueError as e:
                            row['content_error'] = str(e)
                        except Exception:
                            row['content_error'] = 'not valid JSON'
                except Exception as e:
                    row['body_note'] = 'body not readable after the run: ' + str(e)[:80]
            cross = urlsplit(row['final_url']).netloc != urlsplit(self.origin).netloc
            row['readable'] = bool(not fail and row['status'] and 200 <= row['status'] < 300 and not row['content_error']
                                   and (not cross or row['acao'] in ('*', self.origin)))
            row['reason'] = '' if row['readable'] else reason_of(row)
            out.append(row)
        return out


def file_rows(urls, reqs, flow_needs):
    """one row per entry in live_urls.json: which host served it, or why not."""
    out = []
    for e in urls['requests']:
        mine = [r for r in reqs if r['entry'] == e['id']]
        order = urls['host_order'][e['group']]
        good = [r for r in mine if r['readable']]
        row = {'id': e['id'], 'layer': e['layer'], 'required': e['required'] and e.get('app_key') in flow_needs,
               'requests': len(mine), 'attempts': [{'host': r['host'], 'status': r['status'], 'reason': r['reason'] or 'ok'} for r in mine]}
        if good:
            g = min(good, key=lambda r: r['host_index'])
            served = order[g['host_index']]
            row.update(served_by=served, served_role=urls['host_role'].get(served, served), final_url=g['final_url'], status=g['status'],
                       acao=g['acao'], bytes=g['bytes'], features=g['features'])
            probs = []
            if e.get('min_bytes') and g['bytes'] is not None and g['bytes'] < e['min_bytes']:
                probs.append('only %d bytes, floor %d' % (g['bytes'], e['min_bytes']))
            if e.get('min_features') and g['features'] is not None and g['features'] < e['min_features']:
                probs.append('only %d %s, floor %d' % (g['features'], e['count'], e['min_features']))
            if probs:
                row.update(verdict='FAIL', reason='; '.join(probs))
            elif g['host_index'] > 0:
                firsts = [r for r in mine if r['host_index'] == 0]
                why = firsts[0]['reason'] if firsts else 'first choice never asked'
                row.update(verdict='WARN', reason='served by fallback (%s); first choice: %s' % (served, why or 'unknown'))
            else:
                row.update(verdict='PASS', reason='served by first choice')
        elif mine:
            firsts = [r for r in mine if r['host_index'] == 0] or mine
            row.update(served_by=None, verdict='FAIL' if row['required'] else 'NOT SERVED (optional)', reason='never ended in a readable 2xx; first choice: ' + (firsts[0]['reason'] or 'unknown'),
                       features=None, bytes=None)
        else:
            row.update(served_by=None, features=None, bytes=None,
                       verdict='FAIL' if row['required'] else 'NOT REQUESTED',
                       reason='never requested by the page' if row['required'] else 'not asked in this flow (not counted)')
        out.append(row)
    return out


# ---- one profile ----
def run_profile(pw, name, url, urls, out_dir, args, fake=None):
    spec = PROFILES[name]
    res = {'profile': name, 'engine': spec['engine'], 'device': spec['device'], 'ran': False, 'could_not_run': None,
           'page_errors': [], 'fails': [], 'warnings': [], 'steps': [], 'advisory': bool(spec.get('advisory')) and not args.strict_slow}
    if spec.get('throttle_kbit'):
        res['network'] = 'emulated %d kbit/s down and up, %d ms latency' % (spec['throttle_kbit'], spec['latency_ms'])
    bt = getattr(pw, spec['engine'])
    kw = {}
    if not fake and os.environ.get('HTTPS_PROXY') and not args.no_proxy:
        kw['proxy'] = {'server': os.environ['HTTPS_PROXY'], 'bypass': '127.0.0.1,localhost'}
    try:
        browser = bt.launch(**kw)
    except Exception as e:
        exe = sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')) if spec['engine'] == 'chromium' else []
        if not exe:
            res['could_not_run'] = '%s engine not installed or will not start here: %s' % (spec['engine'], str(e).splitlines()[0][:160])
            return res
        browser = bt.launch(executable_path=str(exe[0]), **kw)
    try:
        ckw = dict(pw.devices[spec['device']]) if spec['device'] else {}
        ckw.pop('default_browser_type', None)
        if spec['viewport']:
            ckw['viewport'] = {'width': spec['viewport'][0], 'height': spec['viewport'][1]}
        if fake:
            ckw.update(fake.get('ctx', {}))
        ctx = browser.new_context(**ckw)
        origin = '{0.scheme}://{0.netloc}'.format(urlsplit(url))
        log = NetLog(urls, url, origin)
        if fake:
            fake['install'](ctx)           # self-test only: the live run never routes
        pg = ctx.new_page()
        cdp = None
        if spec['engine'] == 'chromium':
            cdp = ctx.new_cdp_session(pg)
            log.attach_cdp(cdp)
            cdp.send('Network.enable')
        if spec.get('throttle_kbit'):
            bps = spec['throttle_kbit'] * 1000 / 8
            cdp.send('Network.emulateNetworkConditions', {'offline': False, 'latency': spec['latency_ms'],
                                                          'downloadThroughput': bps, 'uploadThroughput': bps})
        pg.on('pageerror', lambda e: res['page_errors'].append(str(e)[:300]))
        pg.on('request', log.on_request)
        pg.on('response', log.on_response)
        res['viewport'] = pg.viewport_size
        t0 = time.time()
        try:
            resp = pg.goto(url, wait_until='load', timeout=60000)
        except Exception as e:
            msg = str(e).splitlines()[0][:200]
            if RUNNER_BLOCK.search(msg) or re.search(r'NAME_NOT_RESOLVED|CONNECTION_REFUSED|ADDRESS_UNREACHABLE', msg):
                res['could_not_run'] = 'page not reachable from this machine: ' + msg
            else:
                res['fails'].append('page did not load: ' + msg)
            return res
        res['ran'] = True
        res['page_status'] = resp.status if resp else None
        if resp and resp.status >= 400:
            res['fails'].append('page answered HTTP %d' % resp.status)
            return res
        try:
            pg.wait_for_function("window.PILOT && PILOT.modules && PILOT.modules().length >= 3 && PILOT.layers().some(l => l.id === 'grid')", timeout=45000)
        except Exception:
            res['fails'].append('app did not start within 45 s (no PILOT with a grid layer)')
            shot(pg, out_dir, name, res)
            return res
        res['steps'].append('app ready after %.1f s' % (time.time() - t0))
        pg.evaluate(PROBE_JS)

        # the owner's path first: GRID and SUBS from the bottom row (recorded, never required: names change)
        for cat in ('GRID', 'SUBS'):
            res['steps'].append(open_category(pg, cat))

        pg.evaluate(ACT_JS['grid_all_on'])
        pg.evaluate(ACT_JS['fly_london'], list(LONDON))
        st = wait_for(pg, lambda s: s['grid'] and all(v['state'] in ('ready', 'failed', 'offline') for v in s['grid'].values()), args.wait)
        pg.wait_for_timeout(800)
        pg.evaluate(ACT_JS['ops_reset'])
        pg.wait_for_timeout(2000)
        st = pg.evaluate(STATE_JS)
        res['layers'] = layer_rows(urls, st, res)
        res['grid_seconds'] = round(time.time() - t0, 1)

        # REPD: switch on, search a known project
        if spec.get('grid_only'):
            res['steps'].append('grid only on this profile: REPD and lightning not switched on')
        elif pg.evaluate(ACT_JS['repd_on']):
            s2 = wait_for(pg, lambda s: s['repd'] and s['repd']['state'] in ('ready', 'failed'), args.wait_repd)
            rp = (s2 or {}).get('repd') or {}
            hits = pg.evaluate(ACT_JS['repd_search'], KNOWN_REPD) if rp.get('state') == 'ready' else None
            res['repd'] = {'state': rp.get('state'), 'count': rp.get('count') if rp.get('state') == 'ready' else None,
                           'search': KNOWN_REPD, 'hits': hits}
            if rp.get('state') != 'ready':
                res['fails'].append('REPD register did not load (state %s)' % rp.get('state'))
            elif not hits:
                res['fails'].append('REPD loaded but search for %r found nothing' % KNOWN_REPD)
        else:
            res['fails'].append('REPD layer or its API not found (probe needs a one-line fix?)')

        # lightning: switch on, wait for the archive
        if spec.get('grid_only'):
            pass
        elif pg.evaluate(ACT_JS['lightning_on']):
            s3 = wait_for(pg, lambda s: s['lightning'] and s['lightning']['on'] and not s['lightning']['busy'], args.wait)
            lt = (s3 or {}).get('lightning') or {}
            res['lightning'] = lt
            if lt.get('busy') or lt.get('busy') is None:
                res['fails'].append('lightning still loading after %d s' % args.wait)
            if lt.get('err'):
                res['fails'].append('lightning: ' + lt['err'])
            if lt.get('failed'):
                res['fails'].append('lightning: %d of %s month files failed' % (lt['failed'], lt.get('months')))
        else:
            res['fails'].append('lightning layer or its API not found (probe needs a one-line fix?)')

        hits = pg.evaluate(ACT_JS['fail_text'], FAIL_TEXT.pattern)
        if hits:
            res['fails'].append('page shows a failure text: ' + ' | '.join(hits[:5]))
        res['fail_text'] = hits
        shot(pg, out_dir, name, res)

        if args.expect_marker:
            res['marker'] = marker(pg, args.expect_marker)
            if not res['marker'].get('present'):
                res['fails'].append('pilot.js marker %r not in the served file (%s)' % (args.expect_marker, res['marker'].get('note', '')))

        pg.wait_for_timeout(500)
        res['requests'] = log.rows()
        res['files'] = file_rows(urls, res['requests'], {'400', '275', '132', '66', 'subs'} if spec.get('grid_only') else {'400', '275', '132', '66', 'subs', 'repd', 'lightning'})
        for f in res['files']:
            if f['verdict'] == 'FAIL' and f['required']:
                res['fails'].append('%s: %s' % (f['id'], f['reason']))
            elif f['verdict'] == 'WARN':
                res['warnings'].append('%s: %s' % (f['id'], f['reason']))
        need = {f['id'] for f in res['files'] if f['required']}
        blocked = sorted({r['host'] for r in res['requests'] if r['entry'] in need and r['reason'].startswith('runner cannot reach host')})
        if blocked:
            res['runner_blocked_hosts'] = blocked
        if res['page_errors']:
            res['fails'].append('page errors: ' + ' | '.join(res['page_errors'][:5]))
        res['seconds'] = round(time.time() - t0, 1)
        ctx.close()
        if res['advisory'] and res['fails']:
            res['advisory_fails'], res['fails'] = res['fails'], []
            res['warnings'].insert(0, 'SLOW NETWORK (%s): %d problem(s), advisory: %s' % (res.get('network'), len(res['advisory_fails']), res['advisory_fails'][0]))
    finally:
        browser.close()
    return res


def open_category(pg, cat):
    try:
        b = pg.get_by_role('button', name=re.compile(r'^\s*' + cat + r'\b', re.I))
        if b.count() == 0:
            return '%s button not found in the bottom row (layers switched on through the probe instead)' % cat
        b.first.click(timeout=3000)
        pg.wait_for_timeout(700)
        pg.keyboard.press('Escape')
        pg.wait_for_timeout(300)
        return '%s opened and closed' % cat
    except Exception as e:
        return '%s could not be opened: %s' % (cat, str(e).splitlines()[0][:100])


def wait_for(pg, cond, seconds):
    end, st = time.time() + seconds, None
    while time.time() < end:
        st = pg.evaluate(STATE_JS)
        try:
            if cond(st):
                return st
        except Exception:
            pass
        pg.wait_for_timeout(500)
    return st


def layer_rows(urls, st, res):
    """one row per grid layer from the app's own state: features above floor and draw operations above zero."""
    rows = []
    floors = {e['app_key']: e for e in urls['requests'] if e['group'] == 'gridatlas'}
    g = st.get('grid') or {}
    ops = st.get('ops') or {}
    cols = {k.lower(): v for k, v in (st.get('colours') or {}).items()}
    if not g:
        res['fails'].append('grid layer state not readable (probe needs a one-line fix?)')
    for k in ('400', '275', '132', '66', 'subs'):
        e = floors.get(k, {})
        s = g.get(k) or {}
        layer_id = 'grid-subs' if k == 'subs' else 'grid'
        n = s.get('count') if s.get('state') == 'ready' else None          # unknown, never zero
        row = {'layer': e.get('layer', k), 'app_state': s.get('state'), 'features': n, 'floor': e.get('min_features'),
               'draw_ops': ops.get(layer_id, 0), 'draw_ops_layer': layer_id,
               'stroke_ops_in_class_colour': cols.get(KV_COLOUR[k]) if k in KV_COLOUR else None, 'error': s.get('err') or None}
        why = []
        if s.get('state') != 'ready':
            why.append('app state %s%s' % (s.get('state'), (': ' + s['err']) if s.get('err') else ''))
        elif e.get('min_features') and (n is None or n < e['min_features']):
            why.append('%s features, floor %s' % (n, e['min_features']))
        if not row['draw_ops']:
            why.append('no draw operations on layer %s' % layer_id)
        row['verdict'] = 'FAIL' if why else 'PASS'
        row['reason'] = '; '.join(why)
        if why:
            res['fails'].append('%s: %s' % (row['layer'], row['reason']))
        rows.append(row)
    return rows


def shot(pg, out_dir, name, res):
    p = out_dir / ('screenshot-%s.png' % name)
    try:
        pg.screenshot(path=str(p))
        res['screenshot'] = p.name
    except Exception as e:
        res['screenshot'] = None
        res['screenshot_note'] = str(e)[:120]


def marker(pg, text):
    src = pg.evaluate(ACT_JS['pilot_js'])
    if not src:
        return {'present': False, 'note': 'no pilot.js script tag found'}
    try:
        r = pg.request.get(src, timeout=30000)
        body = r.text()
        return {'present': text in body, 'url': src, 'status': r.status, 'bytes': len(body)}
    except Exception as e:
        return {'present': False, 'url': src, 'note': str(e)[:160]}


# ---- reachability pre-check (no browser) ----
def precheck(url):
    """None when the page answers at all; otherwise why this machine cannot reach it."""
    req = urllib.request.Request(url, headers={'User-Agent': 'drone-view-live-smoke/' + VERSION})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            r.read(256)
        return None
    except urllib.error.HTTPError as e:
        body = ''
        try:
            body = e.read(400).decode('utf-8', 'replace')
        except Exception:
            pass
        if RUNNER_BLOCK.search(body) or RUNNER_BLOCK.search(str(e.headers or '')):
            return 'HTTP %d from a proxy on this machine (%s)' % (e.code, body.strip()[:120])
        return None              # the real site answered (even with an error): let the browser report it
    except Exception as e:
        return str(getattr(e, 'reason', e))[:200]


# ---- verdict ----
def verdict(profiles):
    fails = [(p['profile'], f) for p in profiles for f in p['fails']]
    warns = [(p['profile'], w) for p in profiles for w in p['warnings']]
    cannot = [(p['profile'], p['could_not_run']) for p in profiles if p['could_not_run']]
    cannot += [(p['profile'], 'runner cannot reach data host(s): ' + ', '.join(p['runner_blocked_hosts']))
               for p in profiles if p.get('runner_blocked_hosts')]
    if fails and not cannot:
        return FAIL, 'FAIL', fails, warns, cannot
    if fails and cannot:
        real = [f for f in fails if not any(f[0] == c[0] for c in cannot)]
        if real:
            return FAIL, 'FAIL', fails, warns, cannot
        return CANNOT, 'COULD NOT RUN', fails, warns, cannot
    if cannot:
        return CANNOT, 'COULD NOT RUN', fails, warns, cannot
    return PASS, 'PASS WITH WARNING' if warns else 'PASS', fails, warns, cannot


def report(doc):
    print()
    print('=' * 78)
    print('Drone View live smoke: %s   (%s)' % (doc['verdict'], doc['mode']))
    print('url: %s   at %s' % (doc['url'], doc['ended']))
    for p in doc['profiles']:
        print('-- %s (%s)%s%s' % (p['profile'], p['engine'], ': COULD NOT RUN: ' + p['could_not_run'] if p['could_not_run'] else '',
                                 '  [advisory: slow network]' if p.get('advisory') else ''))
        for f in p.get('advisory_fails', []):
            print('   SLOW NETWORK (advisory): ' + f)
        for f in p.get('files', []):
            if f['verdict'] == 'NOT REQUESTED':
                continue
            print('   %-18s %-5s host=%-15s status=%-4s bytes=%-9s features=%-6s %s' % (
                f['id'], f['verdict'], f.get('served_by') or '-', f.get('status') or '-', f.get('bytes') if f.get('bytes') is not None else 'unknown',
                f.get('features') if f.get('features') is not None else 'unknown', f['reason']))
        for l in p.get('layers', []):
            print('   layer %-18s %-4s features=%-6s ops=%-6s %s' % (l['layer'], l['verdict'], l['features'] if l['features'] is not None else 'unknown', l['draw_ops'], l['reason']))
    if doc['warnings']:
        print()
        print('!' * 78)
        print('WARNING (fallback host served a file, or the slow-network profile had problems; testers on slow phones pay the 8 s first wait):')
        for pr, w in doc['warnings']:
            print('  [%s] %s' % (pr, w))
        print('!' * 78)
    for pr, f in doc['fails']:
        print('FAIL [%s] %s' % (pr, f))
    for pr, c in doc['could_not_run']:
        print('COULD NOT RUN [%s] %s' % (pr, c))
    print('exit %d  ->  %s' % (doc['exit_code'], os.path.join(doc['out_dir'], 'live_smoke.json')))
    print('=' * 78)


def run(url, profiles, out_dir, args, fake=None, mode='live', skip_precheck=False):
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = load_urls(args.urls)
    doc = {'schema': 'drone-view.live-smoke.v1', 'tool_version': VERSION, 'mode': mode, 'url': url, 'started': utc(),
           'expect_marker': args.expect_marker, 'urls_file': str(args.urls), 'out_dir': str(out_dir),
           'runner': {'github_run': os.environ.get('GITHUB_SERVER_URL', '') + '/' + os.environ.get('GITHUB_REPOSITORY', '') + '/actions/runs/' + os.environ['GITHUB_RUN_ID'] if os.environ.get('GITHUB_RUN_ID') else None,
                      'commit': os.environ.get('GITHUB_SHA')},
           'honesty': ('Real browsers against the deployed site and the real data hosts; no route interception, no local mirror. '
                       'WebKit on Linux is not Safari on an iPhone.') if mode == 'live' else
                      ('SELF-TEST: local build with routed fake data hosts (local mirror). Says nothing about the live hosts.'),
           'profiles': []}
    why = None if skip_precheck else precheck(url)
    if why:
        doc['profiles'] = [{'profile': p, 'engine': PROFILES[p]['engine'], 'ran': False, 'fails': [], 'warnings': [],
                            'could_not_run': 'host not reachable from this machine: ' + why} for p in profiles]
    else:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            for p in profiles:
                print('smoke: %s ...' % p, flush=True)
                try:
                    doc['profiles'].append(run_profile(pw, p, url, urls, out_dir, args, fake))
                except Exception as e:
                    doc['profiles'].append({'profile': p, 'engine': PROFILES[p]['engine'], 'ran': False, 'fails': ['smoke script error: ' + repr(e)[:300]],
                                            'warnings': [], 'could_not_run': None})
    code, word, fails, warns, cannot = verdict(doc['profiles'])
    doc.update(ended=utc(), exit_code=code, verdict=word, fails=fails, warnings=warns, could_not_run=cannot)
    (out_dir / 'live_smoke.json').write_text(json.dumps(doc, indent=1, default=str))
    report(doc)
    return doc


# ---- self-test: local build + fake hosts (the only part runnable in the agent sandbox) ----
# Playwright adds an allow-origin header to every response it fulfils itself, so CORS, redirect and certificate
# faults go to a real local HTTPS fake (self-signed) through route.continue_(url=...): there the browser applies
# its own CORS, redirect and certificate rules to real response headers.
CASES = {
    # case: (fault on every GridAtlas host, expected exit, reason expected for the grid files)
    'healthy': (None, PASS, 'served by first choice'),
    'redirect': ('redirect', FAIL, 'redirect across origins'),
    'cors': ('cors', FAIL, 'missing CORS header'),
    'cert': ('cert', FAIL, 'bad certificate'),
    'timeout': ('timeout', FAIL, 'timeout'),
    'http404': ('http404', FAIL, 'HTTP 404'),
    'html': ('html', FAIL, 'HTML returned for JSON'),
    'fallback': ('first-only', PASS, 'served by fallback'),
}
SELFTEST_DEFAULT = ['healthy', 'redirect', 'cors', 'cert']


def serve_local():
    spec = importlib.util.spec_from_file_location('inject', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='live-smoke-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')

    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(H, directory=str(tmp)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, tmp, 'http://127.0.0.1:%d/pilot/index.html' % srv.server_address[1]


def serve_fake_https(urls, tmp):
    """local HTTPS fake data host (self-signed). The mode and the asked URL arrive in request headers."""
    import ssl
    import subprocess
    key, crt = tmp / 'fake-key.pem', tmp / 'fake-crt.pem'
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', str(key), '-out', str(crt),
                    '-days', '2', '-subj', '/CN=smoke-selftest-fake'], check=True, capture_output=True)
    ga = [urls['hosts'][k] for k in urls['host_order']['gridatlas']]

    class F(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            mode, asked = self.headers.get('x-smoke-mode', ''), self.headers.get('x-smoke-asked', '')
            i = next((j for j, b in enumerate(ga) if asked.startswith(b)), 0)
            rel = asked[len(ga[i]):].split('?', 1)[0]
            if mode == 'redirect':      # cross-origin redirect with no allow-origin, like a bare Pages redirect
                self.send_response(301)
                self.send_header('Location', ga[(i + 1) % len(ga)] + rel)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            f = (GA_CLONE / rel).resolve()
            body = f.read_bytes() if str(f).startswith(str(GA_CLONE.resolve())) and f.is_file() else b'{}'
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            if mode != 'cors':
                self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(body)

    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), F)
    srv.daemon_threads = True
    cx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    cx.load_cert_chain(str(crt), str(key))
    srv.socket = cx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, 'https://127.0.0.1:%d/' % srv.server_address[1]


def fake_hosts(urls, fault, fake_base):
    """routes for the self-test. The lightning index and month files are synthetic FIXTURES, labelled as such."""
    hosts = urls['hosts']
    ga = [hosts[k] for k in urls['host_order']['gridatlas']]
    lt = hosts['lightning_raw']
    today = dt.date.today()
    idx = json.dumps({'schema': 'uk-lightning-history-index.v2', 'note': 'FIXTURE (smoke self-test), not real data',
                      'generated_utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                      'cutoff_date_utc': (today - dt.timedelta(days=400)).isoformat(),
                      'days': [{'date': today.replace(day=1).isoformat(), 'count': 1}] + [{'date': (today - dt.timedelta(days=i)).isoformat(), 'count': 0} for i in range(1, 60)]}).encode()
    grid = json.dumps({'schema': 'uk-lightning-history-grid.v1', 'note': 'FIXTURE (smoke self-test), not real data', 'days': [], 'cells': []}).encode()

    def ga_handler(i):
        def h(route):
            f = fault if fault != 'first-only' else ('timeout' if i == 0 else None)
            if f == 'timeout':
                route.abort('timedout')
            elif f == 'http404':
                route.fulfill(status=404, body='<html>404</html>', headers={'content-type': 'text/html', 'access-control-allow-origin': '*'})
            elif f == 'html':
                route.fulfill(status=200, body='<!DOCTYPE html><html><body>Site not found</body></html>', headers={'content-type': 'text/html', 'access-control-allow-origin': '*'})
            else:   # healthy, redirect, cors, cert: a real HTTPS response from the local fake
                hd = dict(route.request.headers)
                hd.update({'x-smoke-mode': f or 'ok', 'x-smoke-asked': route.request.url})
                route.continue_(url=fake_base + 'f/' + route.request.url.split('://', 1)[1], headers=hd)
        return h

    def lt_handler(route):
        u = route.request.url.split('?', 1)[0]
        body = idx if u.endswith('history/index.json') else grid if '/history/grid/' in u else b'{"type":"FeatureCollection","features":[]}'
        route.fulfill(status=200, body=body, headers={'content-type': 'application/json', 'access-control-allow-origin': '*'})

    def install(ctx):
        # everything off-machine that is not a data host fails fast (tiles, ticker, fonts): the self-test is offline
        ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1|localhost).*'), lambda r: r.abort('blockedbyclient'))
        ctx.route(lt + '**', lt_handler)
        for i, base in enumerate(ga):
            ctx.route(base + '**', ga_handler(i))
    # the certificate case is the only one where the browser must refuse the self-signed fake
    return {'install': install, 'ctx': {'ignore_https_errors': fault != 'cert'}}


def selftest(cases, args):
    urls = load_urls(args.urls)
    srv, tmp, url = serve_local()
    fsrv, fake_base = serve_fake_https(urls, tmp)
    results = []
    try:
        for c in cases:
            fault, want_code, want_reason = CASES[c]
            out = Path(args.out) / ('selftest-' + c)
            doc = run(url, args.profiles, out, args, fake=fake_hosts(urls, fault, fake_base), mode='selftest:' + c, skip_precheck=True)
            texts = []
            for p in doc['profiles']:
                for f in p.get('files', []):
                    if f['id'].startswith('grid_'):
                        texts.append(f['reason'])
            grid_reasons = ' | '.join(sorted(set(texts)))
            good = doc['exit_code'] == want_code and want_reason.lower() in grid_reasons.lower()
            if c == 'fallback':
                good = good and bool(doc['warnings'])
            results.append({'case': c, 'want_exit': want_code, 'got_exit': doc['exit_code'], 'want_reason': want_reason,
                            'grid_file_reasons': grid_reasons, 'ok': good})
    finally:
        srv.shutdown()
        fsrv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print('SELF-TEST (local build, fake hosts; says nothing about the live hosts)')
    for r in results:
        print('  %-9s %s  exit %d (want %d)  reason: %s' % (r['case'], 'ok  ' if r['ok'] else 'BAD ', r['got_exit'], r['want_exit'], r['grid_file_reasons'][:150]))
    Path(args.out).mkdir(parents=True, exist_ok=True)
    (Path(args.out) / 'selftest.json').write_text(json.dumps({'at': utc(), 'cases': results}, indent=1))
    return 0 if all(r['ok'] for r in results) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--url', default=None, help='deployed Drone View page (LIVE = %s)' % LIVE_DEFAULT)
    ap.add_argument('--profiles', default=','.join(DEFAULT_PROFILES), help='comma list of: ' + ', '.join(PROFILES))
    ap.add_argument('--strict-slow', action='store_true', help='failures on the slow-network profile fail the run')
    ap.add_argument('--expect-marker', default=None, help='text that must be in the served pilot.js (pushed commit marker)')
    ap.add_argument('--out', default='live_smoke_out', help='output folder for live_smoke.json and screenshots')
    ap.add_argument('--urls', default=str(URLS_FILE), help='the URL list (default: live_urls.json beside this script)')
    ap.add_argument('--wait', type=int, default=100, help='seconds to wait for grid and lightning data (fallbacks take 8 s + 20 s + 20 s)')
    ap.add_argument('--wait-repd', type=int, default=150, help='seconds to wait for the 9.5 MB REPD register')
    ap.add_argument('--no-proxy', action='store_true', help='ignore HTTPS_PROXY for the browsers')
    ap.add_argument('--selftest', nargs='?', const=','.join(SELFTEST_DEFAULT), default=None,
                    help='offline self-test cases (default %s; also: %s)' % (','.join(SELFTEST_DEFAULT), ', '.join(c for c in CASES if c not in SELFTEST_DEFAULT)))
    args = ap.parse_args(argv)
    args.profiles = [p.strip() for p in args.profiles.split(',') if p.strip()]
    bad = [p for p in args.profiles if p not in PROFILES]
    if bad:
        ap.error('unknown profile(s): ' + ', '.join(bad))
    if args.selftest:
        cases = [c.strip() for c in args.selftest.split(',') if c.strip()]
        badc = [c for c in cases if c not in CASES]
        if badc:
            ap.error('unknown self-test case(s): ' + ', '.join(badc))
        return selftest(cases, args)
    url = args.url or LIVE_DEFAULT
    if url.upper() == 'LIVE':
        url = LIVE_DEFAULT
    return run(url, args.profiles, Path(args.out), args)['exit_code']


if __name__ == '__main__':
    sys.exit(main())
