#!/usr/bin/env python3
"""tools/explore/verify/ownership.py - compare `git status` in the cosmic repo with the owners in the Neural Link
roster (/tmp/vk/neural/ROSTER.md). Prints every changed path with its owner(s); UNOWNED = no roster entry claims it.
    python ownership.py [--repo /home/claude/cosmic] [--roster /tmp/vk/neural/ROSTER.md]"""
import argparse
import re
import subprocess


def expand(spec):
    m = re.search(r'\{([^}]*)\}', spec)
    if not m:
        return [spec]
    return [x for alt in m.group(1).split(',') for x in expand(spec[:m.start()] + alt.strip() + spec[m.end():])]


def owners(roster):
    res = []
    last_prefix = ''
    for line in open(roster, encoding='utf-8'):
        parts = [p.strip() for p in line.split('|')]
        if len(parts) < 3:
            continue
        name = parts[0]
        for spec in re.split(r',\s*(?![^{]*\})', parts[2]):
            spec = spec.strip().split(' (')[0].strip()
            if not spec or spec.startswith('/tmp') or spec == 'all':
                continue
            tests = ' + tests' in spec
            spec = spec.split(' + ')[0].strip()
            spec = re.sub(r'^cosmic/', '', spec)
            if '/' not in spec and last_prefix:
                spec = last_prefix + spec  # bare "GRAPH-CONTRACT.md" after a tools/explore/ entry
            if not spec.startswith('tools/') and not spec.startswith('essays') and '/' in spec and last_prefix:
                spec = last_prefix + spec  # "clean/test_noise.py" after "cosmic/tools/explore/clean/noise.py"
            if spec.startswith('tools/explore/'):
                last_prefix = 'tools/explore/'
            for s in expand(spec):
                res.append((name, s.rstrip('/')))
                if tests and s.endswith('.py'):
                    d, f = s.rsplit('/', 1)
                    res.append((name, d + '/test_' + f))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', default='/home/claude/cosmic')
    ap.add_argument('--roster', default='/tmp/vk/neural/ROSTER.md')
    a = ap.parse_args()
    out = subprocess.run(['git', '-C', a.repo, 'status', '--porcelain', '--untracked-files=all'], capture_output=True, text=True).stdout
    own = owners(a.roster)
    for line in out.splitlines():
        st, path = line[:2], line[3:]
        if '__pycache__' in path:
            continue
        who = sorted({n for n, s in own if path == s or path.startswith(s + '/') or
                      (s.endswith('.py') is False and '.' not in s.rsplit('/', 1)[-1] and path.startswith(s))})
        print('%s %-70s %s' % (st, path, ', '.join(who) if who else 'UNOWNED'))


if __name__ == '__main__':
    main()
