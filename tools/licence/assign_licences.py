#!/usr/bin/env python3
"""tools/licence/assign_licences.py - give every Ventusltd repository that has no licence the estate's licence.

The estate's licence is Apache-2.0: it is already the licence of 27 repositories, including GridAtlas,
VENTUS Grid Engine and Pipeline News, chosen there for the reasons Pipeline News's NOTICE records
(patent grant for adopters, attribution travels with the work). This script copies the exact LICENSE
text those repositories carry (byte-identical to gridatlas/LICENSE) and writes a NOTICE in Pipeline
News's form: name, copyright, why this licence, and what it does not cover (third-party data keeps its
own terms).

A repository is left untouched if it already has any LICENSE, LICENCE, COPYING or UNLICENSE file, in any
letter case or extension. Nothing is overwritten. A NOTICE that already exists is left alone.

Usage:
  python tools/licence/assign_licences.py --clones DIR [--repos a,b,...] [--commit] [--push]
    --clones   folder holding one clone per repository (folder name = repository name)
    --commit   commit LICENSE (and NOTICE) in each changed clone
    --push     push each commit to origin main (needs push access)
Without --commit the script only reports what it would add.
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LICENSE_TEXT = os.path.join(HERE, 'APACHE-2.0.txt')
LICENSE_SHA256 = 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30'
HAS_LICENCE = re.compile(r'^(licen[cs]e|copying|unlicense)(\.[a-z0-9]+)?$', re.I)

NOTICE = """{repo}
Copyright 2026 Ventus Ltd

Author: Vikram (Ventus Ltd)
Project: GlobalGrid2050 | Ventus Core - Open Infrastructure Intelligence
Site: globalgrid2050.com
{about}
Licensed under the Apache License, Version 2.0. You may not use this work
except in compliance with that licence; a copy is in the LICENSE file beside
this one, and at http://www.apache.org/licenses/LICENSE-2.0

WHY THIS LICENCE, recorded so the choice can be argued with rather than
guessed at:

  This estate exists to be adopted. Apache-2.0 grants the patent rights an
  adopter needs alongside the copyright ones, which a permissive licence
  without a patent grant does not, and it requires attribution to travel with
  the work rather than relying on goodwill. It is the licence already used by
  GridAtlas, VENTUS Grid Engine, Pipeline News and the other Apache-licensed
  repositories of this estate.

  Built on public knowledge. The Ventus contribution is the architecture.
  Licensed to the world. Misrepresentation is not permitted.

WHAT THIS LICENCE DOES NOT COVER:

  Third-party data, text, images or code this repository reads, quotes or
  redistributes keep their own terms and are not licensed by this file. That
  includes, where present, government and regulator datasets, network
  operator open data, OpenStreetMap, Ordnance Survey and Environment Agency
  data, map tiles, and any work by other authors. A licence granted here over
  material that was never the licensor's to grant would be worth nothing to
  the adopter who relied on it.
"""


def git(d, *a):
    return subprocess.run(['git', '-C', d] + list(a), capture_output=True, text=True)


def readme_line(d):
    """First real sentence of the root README, for the NOTICE's one-line 'about'."""
    for name in sorted(os.listdir(d)):
        if name.lower().startswith('readme') and os.path.isfile(os.path.join(d, name)):
            text = open(os.path.join(d, name), encoding='utf-8', errors='replace').read()
            for para in re.split(r'\n\s*\n', re.sub(r'<!--.*?-->', '', text, flags=re.S)):
                p = ' '.join(l.strip() for l in para.split('\n') if l.strip() and not l.strip().startswith(('#', '|', '!', '[!', '```', '- ', '* ')))
                p = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', p)
                p = re.sub(r'[*_`]+', '', p).strip()
                if len(p) >= 25 and not re.search(r'\b(ai read|read first|generated|sha-?256|[0-9a-f]{40})\b', p, re.I):
                    m = re.match(r'(.{25,200}?[.!?])(\s|$)', p)
                    return m.group(1) if m else p[:200].rsplit(' ', 1)[0] + '...'
    return ''


def wrap(text, width=78):
    out, line = [], ''
    for w in text.split():
        if len(line) + len(w) + 1 > width:
            out.append(line)
            line = w
        else:
            line = (line + ' ' + w).strip()
    if line:
        out.append(line)
    return '\n'.join(out)


def has_licence(d):
    return [n for n in os.listdir(d) if HAS_LICENCE.match(n)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--clones', required=True)
    ap.add_argument('--repos', default='')
    ap.add_argument('--commit', action='store_true')
    ap.add_argument('--push', action='store_true')
    a = ap.parse_args()
    lic = open(LICENSE_TEXT, 'rb').read()
    if hashlib.sha256(lic).hexdigest() != LICENSE_SHA256:
        sys.exit('APACHE-2.0.txt does not match the estate LICENSE (sha256 %s)' % LICENSE_SHA256)
    wanted = [r for r in a.repos.split(',') if r]
    changed, skipped, failed = [], [], []
    for repo in sorted(os.listdir(a.clones), key=str.lower):
        d = os.path.join(a.clones, repo)
        if not os.path.isdir(os.path.join(d, '.git')) or (wanted and repo not in wanted):
            continue
        url = git(d, 'config', '--get', 'remote.origin.url').stdout.strip()
        if not url.lower().startswith('https://github.com/ventusltd/'):
            continue
        existing = has_licence(d)
        if existing:
            skipped.append((repo, existing[0]))
            continue
        add = ['LICENSE'] + ([] if os.path.exists(os.path.join(d, 'NOTICE')) else ['NOTICE'])
        if not a.commit:
            changed.append((repo, '+'.join(add) + ' (dry run)'))
            continue
        open(os.path.join(d, 'LICENSE'), 'wb').write(lic)
        if 'NOTICE' in add:
            about = readme_line(d)
            open(os.path.join(d, 'NOTICE'), 'w', encoding='utf-8', newline='\n').write(
                NOTICE.format(repo=repo, about=('\n' + wrap(about) + '\n') if about else ''))
        if a.commit:
            git(d, 'add', *add)
            r = git(d, '-c', 'user.name=Claude', '-c', 'user.email=noreply@anthropic.com', 'commit', '-q', '-m',
                    'Add Apache-2.0 LICENSE and NOTICE (estate licence)\n\n'
                    'Same licence text as GridAtlas, VENTUS Grid Engine and Pipeline News (sha256 %s).\n'
                    'NOTICE records why, and that third-party data keeps its own terms.\n'
                    'Written by tools/licence/assign_licences.py in Ventusltd/cosmic at the owner\'s request.\n\n'
                    'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n'
                    'Claude-Session: https://claude.ai/code/session_015ELZDE6TmnksKXryh91ALT' % LICENSE_SHA256[:16])
            if r.returncode:
                failed.append((repo, 'commit: ' + r.stderr.strip()[:200]))
                continue
            if a.push:
                branch = git(d, 'rev-parse', '--abbrev-ref', 'HEAD').stdout.strip() or 'main'
                r = git(d, '-c', 'push.negotiate=true', 'push', 'origin', 'HEAD:' + branch)
                if r.returncode:
                    failed.append((repo, 'push: ' + r.stderr.strip().splitlines()[-1][:200] if r.stderr.strip() else 'push failed'))
                    continue
        changed.append((repo, '+'.join(add)))
    for repo, what in changed:
        print('ADDED   %-55s %s' % (repo, what))
    for repo, f in skipped:
        print('HAS     %-55s %s' % (repo, f))
    for repo, why in failed:
        print('FAILED  %-55s %s' % (repo, why))
    print('%d added, %d already licensed, %d failed' % (len(changed), len(skipped), len(failed)))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
