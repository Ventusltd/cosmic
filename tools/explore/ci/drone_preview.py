#!/usr/bin/env python3
"""Phone-size preview check of one Drone View generation (GV1, PROTECT-1): the record a pointer move needs.

Opens explore-code/pilot-<generation>/ (the generation's own preview link) in a headless phone-size browser: Chromium
at 390x844 with touch, and WebKit (Safari's engine) at the same size. A pass needs all of:
  * the page's seal says "ok" (every core file and module matched its SHA-256; none was refused) and no refusal line;
  * the page says it is that generation (<meta name="pilot-generation">), and Drone View started (window.PILOT, the
    flight canvas has a size);
  * a tap on the flight view raises no script error; no uncaught error at all.
It also fetches the generation's manifest.json and records its SHA-256, so the pointer can only name what was seen.

    drone_preview.py --base https://code.globalgrid2050.com/explore-code --generation 202612070130-abcdef1 \
        --engine chromium --engine webkit --out check.json [--shots DIR] [--query offline=1]

The record (merged into --out when it exists, one entry per engine) goes to drone_seal.py live --check check.json.
A WebKit that cannot be started here is reported as such, never as a pass. Needs Playwright (Python).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

PHONE = {'viewport': {'width': 390, 'height': 844}, 'device_scale_factor': 3, 'has_touch': True, 'is_mobile': True}
KEYS = {'chromium': 'chromium_mobile', 'webkit': 'webkit'}


def _utc() -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def check_one(pw, engine: str, base: str, gen: str, query: str = '', shots: Path | None = None,
              executable: str | None = None, local_only: bool = False, timeout_ms: int = 45000) -> dict:
    url = f'{base.rstrip("/")}/pilot-{gen}/index.html' + (f'?{query}' if query else '')
    rec = {'result': 'fail', 'utc': _utc(), 'url': url, 'viewport': '390x844 touch', 'engine': engine}
    try:
        bt = getattr(pw, engine)
        b = bt.launch(**({'executable_path': executable} if executable and engine == 'chromium' else {}))
    except Exception as e:   # noqa: BLE001 - the reason is the record
        rec.update(result='unavailable', reason=str(e).splitlines()[0][:200])
        return rec
    errs = []
    try:
        ctx = b.new_context(**PHONE, reduced_motion='reduce')
        pg = ctx.new_page()
        pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
        if local_only:
            host = urlparse(url).hostname
            pg.route('**/*', lambda r: r.continue_() if urlparse(r.request.url).hostname == host else r.abort())
        pg.goto(url, wait_until='load', timeout=timeout_ms)
        pg.wait_for_function('["ok","failed"].includes(document.documentElement.getAttribute("data-dv-seal"))', timeout=timeout_ms)
        seal = pg.evaluate('document.documentElement.getAttribute("data-dv-seal")')
        if seal == 'ok':
            pg.wait_for_function('!!(window.PILOT && document.getElementById("pv"))', timeout=timeout_ms)
            pg.wait_for_timeout(800)
            pg.touchscreen.tap(195, 520)
            pg.wait_for_timeout(500)
        st = pg.evaluate('''() => { const c = document.getElementById('pv'), f = document.getElementById('dv-seal-fail');
            const g = document.querySelector('meta[name="pilot-generation"]');
            return { seal: document.documentElement.getAttribute('data-dv-seal'),
                     failed: document.documentElement.getAttribute('data-dv-failed') || '',
                     refusal: f ? f.textContent : '', generation: g ? g.content : '', shell: g ? g.dataset.shell : '',
                     pilot: !!window.PILOT, canvas: c ? [c.clientWidth, c.clientHeight] : [0, 0] }; }''')
        r = pg.request.get(f'{base.rstrip("/")}/pilot-{gen}/manifest.json', headers={'Cache-Control': 'no-cache'})
        msha = hashlib.sha256(r.body()).hexdigest() if r.ok else None
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(shots / f'{gen}-{engine}.png'))
        ok = (st['seal'] == 'ok' and not st['refusal'] and st['generation'] == gen and st['pilot']
              and min(st['canvas']) > 0 and not errs and msha)
        rec.update(result='pass' if ok else 'fail', seal=st['seal'], shell=st['shell'], manifest_sha256=msha,
                   errors=errs[:5], **({'refused': st['failed'], 'refusal': st['refusal'][:200]} if st['failed'] else {}))
        ctx.close()
    except Exception as e:   # noqa: BLE001
        rec.update(result='fail', reason=str(e).splitlines()[0][:200], errors=errs[:5])
    finally:
        b.close()
    return rec


def check(base: str, gen: str, engines=('chromium', 'webkit'), **kw) -> dict:
    from playwright.sync_api import sync_playwright
    out = {'generation': gen}
    with sync_playwright() as pw:
        for e in engines:
            r = check_one(pw, e, base, gen, **kw)
            out[KEYS[e]] = {k: v for k, v in r.items() if k != 'manifest_sha256'}
            if r.get('manifest_sha256'):
                if out.get('manifest_sha256') not in (None, r['manifest_sha256']):
                    out[KEYS[e]]['result'] = 'fail'; out[KEYS[e]]['reason'] = 'manifest differs between engines'
                out['manifest_sha256'] = r['manifest_sha256']
    return out


def merge(path: Path, rec: dict) -> dict:
    if path.is_file():
        old = json.loads(path.read_text(encoding='utf-8'))
        if old.get('generation') == rec['generation'] and old.get('manifest_sha256') in (None, rec.get('manifest_sha256')):
            rec = old | {k: v for k, v in rec.items() if v is not None}
    path.write_text(json.dumps(rec, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--base', required=True, help='URL of explore-code/ (the folder that holds pilot-<generation>/)')
    ap.add_argument('--generation', required=True)
    ap.add_argument('--engine', action='append', choices=sorted(KEYS))
    ap.add_argument('--query', default='')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--shots', type=Path)
    ap.add_argument('--executable', help='Chromium binary (else Playwright\'s)')
    ap.add_argument('--local-only', action='store_true', help='abort every request to another host')
    o = ap.parse_args(argv)
    rec = check(o.base, o.generation, tuple(o.engine or ('chromium', 'webkit')), query=o.query, shots=o.shots,
                executable=o.executable, local_only=o.local_only)
    rec = merge(o.out, rec)
    for k in KEYS.values():
        if k in rec:
            r = rec[k]
            print(f"drone_preview: {o.generation} {k}: {r['result']}" + (f" ({r.get('reason') or r.get('refusal') or ''})" if r['result'] != 'pass' else ''))
    return 0 if all(rec.get(KEYS[e], {}).get('result') == 'pass' for e in (o.engine or KEYS)) else 1


if __name__ == '__main__':
    sys.exit(main())
