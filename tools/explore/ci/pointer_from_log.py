#!/usr/bin/env python3
"""Make what a pointer move needs from an explore-code run's preview-check job log (IG6).

The preview-check job prints two evidence lines (explore-code.yml):
    drone-view-evidence manifest <generation> <sha256> <base64 of manifest.json>
    drone-view-evidence check <generation> <sha256> <base64 of check-<generation>.json>
This writes OUT/pilot-<generation>/manifest.json and OUT/check-<generation>.json with exactly those bytes, after checking
each SHA-256 and that the check record saw this very manifest (its manifest_sha256). Then:
    python3 tools/explore/ci/drone_seal.py live --generation <generation> --from OUT --check OUT/check-<generation>.json
    python3 tools/explore/ci/drone_seal.py state --write

    gh api repos/Ventusltd/cosmic/actions/jobs/<preview-check job id>/logs > job.log
    python3 tools/explore/ci/pointer_from_log.py --log job.log --out /tmp/pointer [--generation ID]
Standard library only.
"""
from __future__ import annotations

import argparse, base64, hashlib, json, re, sys
from pathlib import Path

LINE = re.compile(r'drone-view-evidence (manifest|check) (\d{12}-[0-9a-f]{7}) ([0-9a-f]{64}) ([A-Za-z0-9+/=]+)\s*$')


def read(log: str, want: str | None = None) -> dict:
    found: dict = {}
    for raw in log.splitlines():
        m = LINE.search(raw)
        if not m or (want and m.group(2) != want):
            continue
        kind, gen, sha, b64 = m.groups()
        body = base64.b64decode(b64)
        if hashlib.sha256(body).hexdigest() != sha:
            raise SystemExit(f'pointer_from_log: the {kind} line for {gen} does not match its own SHA-256')
        found.setdefault(gen, {})[kind] = (sha, body)
    if not found:
        raise SystemExit('pointer_from_log: no drone-view-evidence lines' + (f' for {want}' if want else '') + ' in the log')
    return found


def write(found: dict, out: Path) -> list[str]:
    done = []
    for gen, ev in found.items():
        if 'manifest' not in ev or 'check' not in ev:
            raise SystemExit(f'pointer_from_log: {gen} needs both a manifest and a check line, has {sorted(ev)}')
        msha, mbody = ev['manifest']
        check = json.loads(ev['check'][1])
        if check.get('generation') != gen or check.get('manifest_sha256') != msha:
            raise SystemExit(f'pointer_from_log: the check record of {gen} saw manifest {check.get("manifest_sha256")}, not {msha}')
        if json.loads(mbody).get('generation') != gen:
            raise SystemExit(f'pointer_from_log: the manifest does not name {gen}')
        (out / f'pilot-{gen}').mkdir(parents=True, exist_ok=True)
        (out / f'pilot-{gen}' / 'manifest.json').write_bytes(mbody)
        (out / f'check-{gen}.json').write_bytes(ev['check'][1])
        done.append(gen)
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--log', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--generation')
    o = ap.parse_args(argv)
    gens = write(read(o.log.read_text(encoding='utf-8', errors='replace'), o.generation), o.out)
    for g in gens:
        print(f'pointer_from_log: {g}: manifest and check written to {o.out} (SHA-256 checked; the check saw this manifest)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
