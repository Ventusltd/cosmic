#!/usr/bin/env python3
"""Tests for laws.py (unittest, no network). A tiny synthetic estate checks each law's arithmetic and its
verdict in both directions; a smoke test runs the real estate when the inputs exist and checks determinism
and that every sentence is grounded in the record.

Run:  python3 -m unittest test_laws -v      (from tools/explore/laws)
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import laws  # noqa: E402

CUT = '2026-12-05T15:00:00+00:00'
OLD = '2026-12-05T13:00:00+00:00'


def fmeta(i, repo, path, dc_in=(), dc_out=(), prov='comment', lines=10, stage='transform'):
    return {'id': i, 'repo': repo, 'path': path, 'lines': lines, 'section': 1, 'title': 'File %d' % i,
            'synopsis': 's', 'achieves_provenance': prov, 'stage': stage, 'canonical_status': 'production_core',
            'data_contracts': {'in': list(dc_in), 'out': list(dc_out), 'crs': [], 'voltages': []}}


def ident(i, repo, path, fams, verdict='unique', of=None, sim=None):
    return {'id': i, 'repo': repo, 'path': path,
            'keys': {'commit': 'c' * 40, 'git_blob': 'b%039d' % i, 'sha256': 's%063d' % i,
                     'key': '%s@%s %s:1-10 b%039d' % (repo, 'c' * 40, path, i)},
            'functions': [{'family_sha': f, 'verdict': 'copy' if f.startswith('x') else 'unique'} for f in fams],
            'verdict': {'verdict': verdict, 'of_file': of, 'similarity': sim}}


def build_fixture(d, user_changes=True):
    """Eight files. 0 is heavy (used by 1..5). Two copies of a small system: 6 uses 0 and 7 uses 5.
    Copy family A = {6, 7}, family B = {0, 5}; 0 and 5 differ in functions, and 6/7 differ when user_changes."""
    files = [fmeta(0, 'r1', 'lib/core.js', dc_out=['JSON file a.json']),
             fmeta(1, 'r1', 'app/one.js', dc_in=['JSON file a.json']),
             fmeta(2, 'r1', 'app/two.js', dc_in=['JSON file missing.json']),
             fmeta(3, 'r1', 'app/three.js', prov='name'),
             fmeta(4, 'r2', 'x/four.js'),
             fmeta(5, 'r2', 'releases/202609051921/core.js'),
             fmeta(6, 'r2', 'releases/202609051921/use.js'),
             fmeta(7, 'r2', 'releases/202609061921/use.js', dc_out=['web page'])]
    edges = [[1, 0, 'import', ''], [2, 0, 'import', ''], [3, 0, 'import', ''], [4, 0, 'import', ''],
             [5, 0, 'import', ''], [6, 0, 'import', ''], [7, 5, 'import', ''], [1, 2, 'comment-url', '']]
    g = {'schema': 'explore-build-graph-v1', 'cut': CUT,
         'repos': [{'repo': 'r1', 'commit': 'c' * 40, 'core': True}, {'repo': 'r2', 'commit': 'c' * 40, 'core': False}],
         'files': files, 'edges': edges}
    g_old = json.loads(json.dumps(g))
    g_old['cut'] = OLD
    g_old['files'][1]['synopsis'] = 'older words'
    I = {str(f['id']): ident(f['id'], f['repo'], f['path'], ['u%d' % f['id']]) for f in files}
    I['0']['functions'] = [{'family_sha': 'B0', 'verdict': 'unique'}]
    I['5'] = ident(5, 'r2', files[5]['path'], ['B5', 'x1'], 'near-copy-of', 0, 0.9)
    I['6']['functions'] = [{'family_sha': 'A6', 'verdict': 'unique'}]
    I['7'] = ident(7, 'r2', files[7]['path'], ['A7', 'x2'] if user_changes else ['A6'], 'near-copy-of', 6, 0.95)
    idn = {'schema': 'explore-identity-v1', 'graph': {'cut': OLD, 'sha256': '0' * 64},
           'checks': {'files_blob_found_at_clone_head': len(files),
                      'modular': {'number_to_several_family_shas': 0, 'family_sha_to_several_numbers': 0}},
           'counts': {'functions': 10, 'function_verdicts': {'copy': 6, 'unique': 4},
                      'verdicts': {'unique': 6, 'near-copy-of': 2}},
           'files': I}
    man = {'graph_cut': OLD, 'graph_sha256': '0' * 64,
           'main_view': [{'file_id': i, 'key': 'k%d' % i} for i in range(7)],
           'set_aside': [{'file_id': 7, 'evidence': ['line-jaccard 0.95']}]}
    lines = '# Every unique line\n\n3 unique lines, numbered 1 to 5. text\n\n```text\n1\ta\n2\tb\n5\tc\n```\n'
    paths = {}
    for name, obj in (('graph', g), ('graph_old', g_old), ('identity', idn), ('manifest', man)):
        p = os.path.join(d, name + '.json')
        with open(p, 'w') as fh:
            json.dump(obj, fh)
        paths[name] = p
    p = os.path.join(d, 'LINES.md')
    with open(p, 'w') as fh:
        fh.write(lines)
    paths['lines'] = p
    paths['wafer'] = os.path.join(d, 'none.tsv')
    paths['repos'] = os.path.join(d, 'none.tsv')
    return paths


def rj(p):
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def wj(p, obj):
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh)


def rt(p):
    with open(p, encoding='utf-8') as fh:
        return fh.read()


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.E = laws.Estate(build_fixture(self.d))
        self.R = laws.measure(self.E)

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_mass_excludes_mentions(self):
        self.assertEqual(self.E.mass[0], 6)
        self.assertEqual(self.E.mass[2], 0)  # only a comment-url points at file 2

    def test_gravity_concentrated(self):
        g = self.R['G1']
        self.assertEqual(g['numbers']['use_edges'], 7)
        self.assertEqual(g['numbers']['top5pct_files'], 1)
        self.assertAlmostEqual(g['numbers']['top5pct_share'], 6 / 7, places=4)
        self.assertEqual(g['verdict'], 'HOLDS')

    def test_field_closed_share(self):
        f = self.R['F1']['numbers']
        self.assertEqual(f['named_items_read'], 2)
        self.assertEqual(f['closed_items'], 1)
        self.assertEqual(self.R['F1']['verdict'], 'HOLDS')  # 1/2 = 50% meets the threshold
        self.assertEqual(f['pairs_also_joined_by_a_code_edge'], 1)  # 1 imports 0

    def test_conservation_holds_and_counts_words(self):
        c = self.R['C1']
        self.assertEqual(c['verdict'], 'HOLDS')
        self.assertEqual(c['numbers']['two_cuts']['synopsis_kept'], 7)
        self.assertEqual(c['numbers']['lines_md']['rows'], 3)

    def test_conservation_breaks_on_reused_number(self):
        with open(self.E.paths['lines'], 'a') as fh:
            fh.write('5\tdup\n')
        R = laws.measure(laws.Estate(self.E.paths))
        self.assertEqual(R['C1']['verdict'], 'DOES NOT HOLD')

    def test_conservation_partly_when_modular_not_one_to_one(self):
        idn = rj(self.E.paths['identity'])
        idn['checks']['modular']['number_to_several_family_shas'] = 3
        wj(self.E.paths['identity'], idn)
        R = laws.measure(laws.Estate(self.E.paths))
        self.assertEqual(R['C1']['verdict'], 'PARTLY')
        self.assertIn('3 numbers', R['C1']['note'])

    def test_kirchhoff_leak(self):
        k = self.R['K9']
        # files taking in: 1..7 (use edges or inputs); leaks are those with no user and no output
        self.assertIn(1, k['_leaks'])
        self.assertNotIn(5, k['_leaks'])   # used by 7
        self.assertNotIn(7, k['_leaks'])   # gives out a web page
        self.assertEqual(k['verdict'], 'DOES NOT HOLD')

    def test_induction_table(self):
        n = self.R['FA']['numbers']
        self.assertEqual(n['replicated_pairs'], 1)
        self.assertEqual(n['used_changed_user_changed'], 1)

    def test_induction_counts_unchanged_user(self):
        d = tempfile.mkdtemp()
        try:
            R = laws.measure(laws.Estate(build_fixture(d, user_changes=False)))
            self.assertEqual(R['FA']['numbers']['used_changed_user_same'], 1)
            self.assertEqual(R['FA']['verdict'], 'DOES NOT HOLD')
        finally:
            shutil.rmtree(d)

    def test_key_law_counts_name_only(self):
        k = self.R['K1']
        self.assertEqual(k['numbers']['descriptions_from_name_only'], 1)
        self.assertEqual(k['verdict'], 'PARTLY')

    def test_light_ages(self):
        l = self.R['L11']['numbers']
        self.assertTrue(l['all_stamped_with_offset'])
        self.assertEqual(l['age_minutes_behind_newest']['identity (graph it read)'], 120.0)

    def test_light_fails_on_bare_clock(self):
        g = rj(self.E.paths['graph'])
        g['cut'] = '2026-12-05T15:00:00'
        wj(self.E.paths['graph'], g)
        R = laws.measure(laws.Estate(self.E.paths))
        self.assertEqual(R['L11']['verdict'], 'DOES NOT HOLD')

    def test_sentences_grounded(self):
        s = dict((l, t) for l, t in laws.sentences(self.E, 0, self.R))
        self.assertTrue(s['G1'].startswith('Used by 6 files in 2 repositories'))
        s2 = dict(laws.sentences(self.E, 2, self.R))
        self.assertEqual(s2['F1'], 'Reads JSON file missing.json; no file in the estate is recorded as writing it.')
        s1 = dict(laws.sentences(self.E, 1, self.R))
        self.assertIn('which File 0 writes', s1['F1'])
        s7 = dict(laws.sentences(self.E, 7, self.R))
        self.assertIn('near copy (95% of lines shared) of File 6', s7['S1'])
        self.assertIn('Key: r2@', s7['C1'])
        self.assertEqual(s7['L11'], 'As of %s.' % CUT)

    def test_spearman_and_gini(self):
        self.assertEqual(laws.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertEqual(laws.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertIsNone(laws.spearman([1, 1, 1], [1, 2, 3]))
        self.assertEqual(laws.gini([1, 1, 1, 1]), 0.0)
        self.assertGreater(laws.gini([0, 0, 0, 10]), 0.7)

    def test_no_religious_wording(self):
        words = re.compile(r'\b(god|gods|divine|holy|sacred|heaven|soul|miracle|prayer|scripture|bible|church)\b', re.I)
        for p in ('laws.py', 'LAWS.md', os.path.join('demo', 'index.html')):
            fp = os.path.join(HERE, p)
            if os.path.exists(fp):
                self.assertIsNone(words.search(rt(fp)), p)


REAL = all(os.path.exists(laws.DEFAULTS[k]) for k in ('graph', 'identity', 'manifest'))


@unittest.skipUnless(REAL, 'real estate inputs not present')
class RealEstate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.E = laws.Estate(dict(laws.DEFAULTS), read_lines=False)
        cls.R = laws.measure(cls.E)

    def test_every_law_has_a_verdict_and_rules(self):
        for k, v in laws.public(self.R).items():
            self.assertIn(v['verdict'], ('HOLDS', 'PARTLY', 'DOES NOT HOLD'), k)
            self.assertTrue(v['visual'] and v['translation'] and v['falsified_by'], k)

    def test_known_results(self):
        self.assertEqual(self.R['C1']['numbers']['identity']['identity_blob_found_at_clone_head'], self.E.n)
        self.assertEqual(self.R['K1']['numbers']['files_keyed'], self.E.n)
        self.assertEqual(self.R['FA']['verdict'], 'HOLDS')
        self.assertEqual(self.R['I1']['verdict'], 'DOES NOT HOLD')

    def test_deterministic(self):
        R2 = laws.measure(laws.Estate(dict(laws.DEFAULTS), read_lines=False))
        a = json.dumps(laws.public(self.R), sort_keys=True, default=list)
        b = json.dumps(laws.public(R2), sort_keys=True, default=list)
        self.assertEqual(a, b)

    def test_sentences_use_only_record_facts(self):
        for i in laws.sample_ids(self.E):
            for law, text in laws.sentences(self.E, i, self.R):
                if law == 'G1':
                    self.assertIn(str(self.E.mass[i]), text)
                if law == 'C1':
                    self.assertIn(self.E.key(i), text)
                self.assertNotIn('comes from outside', text)

    def test_demo_data_offline(self):
        dd = laws.demo_data(self.E, self.R, self.R['_comp'])
        self.assertLessEqual(len(dd['nodes']), 260)
        for e in dd['edges']:
            self.assertTrue(0 <= e[0] < len(dd['nodes']) and 0 <= e[1] < len(dd['nodes']))
        html = rt(os.path.join(HERE, 'demo', 'index.html'))
        self.assertNotRegex(html, r'(src|href)=["\']https?://')


if __name__ == '__main__':
    unittest.main()
