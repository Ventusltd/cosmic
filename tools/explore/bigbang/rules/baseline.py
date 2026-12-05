"""baseline - the current tools/explore/describe.py output, as a Big Bang player (owned by TALLY-58, arbiter).

translate(rec, src) returns describe.describe(evidence) for the evidence the arena passes in rec['ctx'], so the
baseline is exactly what describe.py would publish today for that file.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import describe  # noqa: E402

NAME = 'baseline (describe.py)'
STRATEGY = 'Current describe.describe() output from the same evidence; the reference every writer must beat.'


def translate(rec, src):
    ev = dict((rec.get('ctx') or {}).get('evidence') or {})
    if not ev:
        ev = {'title': rec.get('title', ''), 'kind': rec.get('kind', ''), 'role': rec.get('role', ''),
              'repo': rec.get('repo', ''), 'path': rec.get('path', ''), 'defines': rec.get('defines', [])}
    d = describe.describe(ev)
    return {'title': d['title'], 'synopsis': d['synopsis'], 'achieves': d['achieves']}
