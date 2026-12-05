"""Tests for ship.py: a failing optional step is skipped with a warning; only build.py failing stops the run.

Runs against tiny stub step scripts in a temporary tools folder (no clones, no real build: cheap on CPU).
    python -m pytest tools/explore/test_ship.py -q
"""
import json
import os
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ship  # noqa: E402

BUILD_OK = '''
import argparse, json, os
ap = argparse.ArgumentParser(); ap.add_argument('--src'); ap.add_argument('--out'); ap.add_argument('--base')
ap.add_argument('--kuiper-tools', default=''){extra}
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
json.dump({{'contract': 'explore-build-graph-v1'}}, open(os.path.join(a.out, 'build_graph.json'), 'w'))
open(os.path.join(a.out, 'index.html'), 'w').write('<html lang="en"><title>x</title></html>')
open(os.path.join(a.out, 'args.json'), 'w').write(json.dumps(vars(a)))
'''
BUILD_FAIL = 'import sys; print("boom"); sys.exit(3)\n'
WRITES = '''
import argparse, os
ap = argparse.ArgumentParser(); ap.add_argument('--site'); ap.add_argument('--out'); ap.add_argument('--graph')
ap.add_argument('--base'); ap.add_argument('--src'); ap.add_argument('--timeout'); ap.add_argument('--link-index', action='store_true')
ap.add_argument('--quiet', action='store_true')
a, _ = ap.parse_known_args()
d = a.out or a.site
os.makedirs(os.path.join(d, '{folder}'), exist_ok=True)
open(os.path.join(d, '{folder}', 'index.html'), 'w').write('<p>{folder}</p>')
'''
FAIL = 'import sys; sys.stderr.write("optional step broke\\n"); sys.exit(2)\n'
SLEEP = 'import time; time.sleep(30)\n'
MANY = '''
import argparse, os
ap = argparse.ArgumentParser(); ap.add_argument('--site'); a, _ = ap.parse_known_args()
d = os.path.join(a.site, 'bigextra'); os.makedirs(d, exist_ok=True)
for i in range(520):
    open(os.path.join(d, 'p%d.html' % i), 'w').write('x')
blob = os.urandom(60 * 1024)
for n in ('dup1.bin', 'dup2.bin'):
    open(os.path.join(a.site, n), 'wb').write(blob)
'''


class ShipTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.tools = os.path.join(self.d, 'tools')
        self.src = os.path.join(self.d, 'clones')
        os.makedirs(os.path.join(self.src, 'repo1'))
        self.out = os.path.join(self.d, 'site', 'explore-code')
        self.report = os.path.join(self.d, 'ship', 'SHIP-REPORT.md')

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, code):
        p = os.path.join(self.tools, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w').write(textwrap.dedent(code))

    def full_tools(self, build=None, **over):
        self.put('build.py', build if build is not None else BUILD_OK.format(extra=''))
        scripts = {'visualise.py': WRITES.format(folder='visual'), 'extras.py': WRITES.format(folder='more'),
                   'periodic/feed.py': WRITES.format(folder='periodic'),
                   'theme/inject.py': 'import sys; sys.exit(9)\n',  # extras.py runs theme/periodic, never ship.py
                   'verify/vaccines.py': 'import sys; sys.exit(0)\n'}
        scripts.update(over)
        for rel, code in scripts.items():
            if code is not None:
                self.put(rel, code)

    def run_ship(self, *extra):
        argv = ['--src', self.src, '--out', self.out, '--report', self.report, '--tools', self.tools,
                '--clean-proposals', os.path.join(self.d, 'noproposals'), '--clean-out',
                os.path.join(self.d, 'ship', 'clean', 'manifest.json')] + list(extra)
        rc = ship.main(argv)
        rec = json.load(open(os.path.splitext(self.report)[0] + '.json'))
        return rc, {s['name']: s for s in rec['steps']}, open(self.report).read(), rec

    def test_all_ok(self):
        self.full_tools()
        rc, st, rep, _ = self.run_ship()
        self.assertEqual(rc, 0)
        for n in ('clean', 'build', 'duckdb', 'visualise', 'extras', 'verify'):
            self.assertIn(n, st)
        for n in ('build', 'visualise', 'extras', 'verify'):
            self.assertEqual(st[n]['status'], 'ok', n)
        self.assertNotIn('theme', st)
        self.assertNotIn('periodic', st)
        self.assertFalse(os.path.isdir(os.path.join(self.out, 'periodic')))
        self.assertFalse(os.path.isdir(os.path.join(self.out, 'theme')))
        self.assertIn('| 2 | build (required) | ok |', rep)

    def test_failing_optional_step_is_skipped_and_run_continues(self):
        self.full_tools(**{'visualise.py': FAIL})
        rc, st, rep, _ = self.run_ship()
        self.assertEqual(rc, 0)
        self.assertEqual(st['visualise']['status'], 'warning')
        self.assertIn('exit 2', st['visualise']['reason'])
        self.assertEqual(st['extras']['status'], 'ok')
        self.assertEqual(st['verify']['status'], 'ok')
        self.assertIn('**visualise** (warning)', rep)

    def test_missing_optional_script_is_skipped(self):
        self.full_tools(**{'extras.py': None})
        rc, st, rep, _ = self.run_ship()
        self.assertEqual(rc, 0)
        self.assertEqual(st['extras']['status'], 'skipped')
        self.assertIn('script not found', st['extras']['reason'])
        self.assertEqual(st['verify']['status'], 'ok')

    def test_optional_timeout_is_skipped(self):
        self.full_tools(**{'visualise.py': SLEEP})
        rc, st, _, _ = self.run_ship('--timeout-visualise', '1')
        self.assertEqual(rc, 0)
        self.assertEqual(st['visualise']['status'], 'warning')
        self.assertIn('timed out', st['visualise']['reason'])
        self.assertEqual(st['extras']['status'], 'ok')

    def test_build_failure_stops_the_run(self):
        self.full_tools(build=BUILD_FAIL)
        rc, st, rep, _ = self.run_ship()
        self.assertEqual(rc, 1)
        self.assertEqual(st['build']['status'], 'FAILED')
        for n in ('visualise', 'extras', 'verify'):
            self.assertEqual(st[n]['status'], 'skipped', n)
            self.assertIn('build.py failed', st[n]['reason'])
        self.assertIn('BUILD FAILED', rep)

    def test_build_without_outputs_counts_as_failure(self):
        self.full_tools(build='print("did nothing")\n')
        rc, st, _, _ = self.run_ship()
        self.assertEqual(rc, 1)
        self.assertIn('wrote no build_graph.json', st['build']['reason'])

    def test_clean_manifest_passed_only_when_supported(self):
        man = os.path.join(self.d, 'manifest.json')
        json.dump({'dry_run': True}, open(man, 'w'))
        self.full_tools()
        rc, st, _, _ = self.run_ship('--clean-manifest', man)
        self.assertNotIn('clean_manifest', json.load(open(os.path.join(self.out, 'args.json'))))
        self.assertIn('no --clean-manifest yet', st['build']['note'])
        self.full_tools(build=BUILD_OK.format(extra="\nap.add_argument('--clean-manifest', default='')"))
        rc, st, _, _ = self.run_ship('--clean-manifest', man)
        self.assertEqual(json.load(open(os.path.join(self.out, 'args.json')))['clean_manifest'], man)

    def test_duckdb_vendor_copied(self):
        v = os.path.join(self.d, 'vendor')
        os.makedirs(v)
        for f in ('duckdb-browser.mjs', 'duckdb-eh.wasm', 'VERSION'):
            open(os.path.join(v, f), 'w').write('x')
        self.full_tools()
        rc, st, _, _ = self.run_ship('--duckdb-vendor', v)
        self.assertEqual(st['duckdb']['status'], 'ok')
        self.assertTrue(os.path.isfile(os.path.join(self.out, 'vendor', 'duckdb', 'duckdb-eh.wasm')))
        rc, st, _, _ = self.run_ship()
        self.assertEqual(st['duckdb']['status'], 'skipped')

    def test_duckdb_dir_handed_to_build_when_supported(self):
        v = os.path.join(self.d, 'vendor')
        os.makedirs(v)
        for f in ('duckdb-browser.mjs', 'duckdb-eh.wasm'):
            open(os.path.join(v, f), 'w').write('x')
        build = BUILD_OK.format(extra="\nap.add_argument('--duckdb-dir', default='')") + textwrap.dedent('''
            import shutil
            if a.duckdb_dir:
                shutil.copytree(a.duckdb_dir, os.path.join(a.out, 'vendor', 'duckdb'), dirs_exist_ok=True)
            ''')
        self.full_tools(build=build)
        rc, st, _, _ = self.run_ship('--duckdb-vendor', v)
        self.assertEqual(json.load(open(os.path.join(self.out, 'args.json')))['duckdb_dir'], v)
        self.assertEqual(st['duckdb']['status'], 'ok')
        self.assertIn('build.py --duckdb-dir', st['duckdb']['note'])
        self.assertEqual(st['duckdb']['files_added'], 2)

    def test_size_budget_top_of_report(self):
        self.full_tools(**{'extras.py': MANY})
        rc, st, rep, rec = self.run_ship()
        self.assertEqual(rc, 0)
        self.assertLess(rep.index('## Size budget'), rep.index('## Steps'))
        self.assertTrue(any('bigextra' in w for w in rec['budget']['warnings']), rec['budget']['warnings'])
        dup = rec['budget']['duplicates']
        self.assertEqual(len(dup), 1)
        self.assertEqual(sorted(dup[0]['paths']), ['dup1.bin', 'dup2.bin'])
        self.assertIsNone(rec['budget']['prev_files'])
        rc, st, rep, rec2 = self.run_ship()
        self.assertEqual(rec2['budget']['prev_files'], rec['budget']['files'])
        self.assertIn('| file count |', rep)

    def test_small_duplicates_ignored(self):
        root = os.path.join(self.d, 'r')
        os.makedirs(root)
        for n in ('a', 'b'):
            open(os.path.join(root, n), 'w').write('same')
        self.assertEqual(ship.duplicate_groups(root), [])
        self.assertEqual(len(ship.duplicate_groups(root, min_bytes=1)), 1)


if __name__ == '__main__':
    unittest.main()
