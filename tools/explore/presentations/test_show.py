#!/usr/bin/env python3
"""Tests for show.py (story mode). Run: python3 -m pytest -q tools/explore/presentations/test_show.py

Unit tests build a small fixture site (no CPU-heavy inputs). The browser test (Playwright, Chromium) serves the
fixture site and checks the player at 390x844, 820x1180, 1366x768 and 1920x1080: zero console errors, no
sideways scroll, every visible tap target at least 44x44 px, swipe + arrow keys, and the <noscript> copy.
Set SHOW_SITE=<explore-code folder that already has show/> to run the same browser checks on a real build.
"""
import functools
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import show  # noqa: E402

C1 = 'a' * 40
C2 = 'b' * 40
CODE_RE = re.compile(r'(function\s*\w*\s*\(|=>|\bdef \w+\(|\bimport \w|;\s*\}|\{\s*return\b|const \w+ =)')


def fixture_graph():
    files = []
    for i in range(12):
        repo = 'alpha' if i < 8 else 'beta'
        files.append({'id': i, 'repo': repo, 'path': 'src/f%d.js' % i, 'section': 1 + i // 4, 'block': 1 + i % 4,
                      'title': 'File %d' % i, 'role': ['render', 'geodesy'][i % 2], 'dependents': list(range(i % 3))})
    return {'schema': 'explore-build-graph-v1', 'cut': '2026-12-05T00:00:00+00:00',
            'roles': [{'id': 'render', 'title': 'Render (DOM, canvas, maps, HTML)', 'colour': '#ff6666'},
                      {'id': 'geodesy', 'title': 'Geodesy and coordinates', 'colour': '#00ffff'}],
            'repos': [{'repo': 'alpha', 'commit': C1, 'core': True, 'descriptor': 'Alpha draws maps. It also does more.'},
                      {'repo': 'beta', 'commit': C2, 'core': True, 'readme_summary': 'Beta measures distance.'},
                      {'repo': 'gamma', 'commit': C2, 'core': False}],
            'sections': [{'section': k, 'url': 's/%04d.html' % k} for k in (1, 2, 3)],
            'files': files,
            'journeys': [{'id': 'a', 'title': 'Journey A: Map to Site', 'url': 'journeys/a.html',
                          'steps': [{'label': 'Alpha', 'found': True, 'key_files': [0]},
                                    {'label': 'Beta', 'found': False, 'key_files': []}]}]}


def key(i, g):
    f = g['files'][i]
    return '%s@%s %s:1-10 %s' % (f['repo'], C1 if f['repo'] == 'alpha' else C2, f['path'], 'c' * 40)


def make_site(root, with_inputs=True):
    g = fixture_graph()
    site = os.path.join(root, 'explore-code')
    for d in ('s', 'repos', 'journeys', 'visual', 'clarity', 'lab', 'periodic/furnace', 'seethrough', 'pilot', 'laws'):
        os.makedirs(os.path.join(site, d), exist_ok=True)
    w = lambda rel, obj: open(os.path.join(site, rel), 'w').write(obj if isinstance(obj, str) else json.dumps(obj))
    w('build_graph.json', g)
    for p in ('index.html', 's/0001.html', 's/0002.html', 's/0003.html', 'repos/alpha.html', 'repos/beta.html',
              'journeys/a.html', 'visual/index.html', 'clarity/index.html', 'periodic/index.html', 'periodic/Al.html',
              'periodic/furnace/index.html', 'pilot/index.html'):
        w(p, '<!DOCTYPE html><title>x</title><p>page</p>')
    if not with_inputs:
        return site, g
    w('clarity/clarity.json', {'schema': 'clarity-v1', 'cut': g['cut'], 'categories': ['core', 'copy', 'via', 'unreached'],
                               'counts': {'core': 7, 'copy': 2, 'via': 1, 'unreached': 2},
                               'titles': {'core': 'Unique and in use', 'copy': 'Copies of other code',
                                          'via': 'Reachable only through copies', 'unreached': 'Not reached'}})
    w('clean-manifest.json', {'schema': 'clean-manifest-v1', 'graph_cut': g['cut'],
                              'summary': 'Of 12 files ... Nothing was deleted or edited in any repository.',
                              'main_view': [{'file_id': i} for i in range(10)],
                              'set_aside': [{'file_id': 10, 'key': key(10, g), 'target': key(2, g), 'category': 'near-copy-of',
                                             'confidence': 0.99, 'reason': '99% of its lines are the same as src/f2.js (alpha), which stays.'},
                                            {'file_id': 11, 'key': key(11, g), 'category': 'noise-generated', 'confidence': 0.7}],
                              'counts': {'by_category': {'near-copy-of': 1, 'noise-generated': 1},
                                         'by_repo': {'alpha': {'main_view': 8, 'set_aside': 0}, 'beta': {'main_view': 2, 'set_aside': 2}}}})
    w('lab/communities.json', {'schema': 'explore-lab-overlay-v1', 'cut': g['cut'], 'n': 12,
                               'legend': {'c': ['id', 'label', 'size', 'top_repo', 'top_repo_share', 'repos', 'hub_file'],
                                          'rows': [[0, 'maps tiles draw', 7, 'alpha', 0.8, 2, 3], [1, 'distance sums', 4, 'beta', 1.0, 1, 9]]}})
    w('lab/communities.metrics.json', {'metrics': {'modularity': {'louvain': 0.8, 'repo_partition': 0.4, 'topic_partition': 0.3},
                                                   'louvain_communities': 2}})
    w('periodic/periodic.json', {'schema': 'explore-periodic-v1', 'cut': g['cut'], 'counts': {'files': 12, 'elements': 3},
                                 'axes': {'groups': [{'id': 'render', 'colour': '#ff6666'}]},
                                 'elements': [{'key': 'block:Al', 'symbol': 'Al', 'title': 'Alpha maps', 'file_count': 8, 'group': 'render',
                                               'analogue': {'symbol': 'H', 'rule': 'hydrogen'}, 'tiny_helpers': 30,
                                               'evidence': [key(0, g).rsplit(' ', 1)[0]]},
                                              {'key': 'block:Ux', 'symbol': 'Ux', 'title': 'Unsettled thing', 'file_count': 0,
                                               'state': 'UNSETTLED', 'competing_values': [{'files': 1, 'value': 'x'}, {'files': 2, 'value': 'y'}],
                                               'analogue': {'symbol': 'F', 'rule': 'halogen'}, 'evidence': []},
                                              {'key': 'candidate:B', 'proposed_symbol': '*B', 'title': 'Beta (candidate)', 'file_count': 4}]})
    w('periodic/furnace/receipts.json', {'schema': 'periodic-furnace-receipts-v1', 'graph_cut': g['cut'],
                                         'counts': {'elements': 3, 'agree': 1, 'annihilate': 0, 'not_yet_built': 2,
                                                    'electron_files': 3, 'positron_files': 1},
                                         'elements': [{'Z': 1, 'symbol': 'H', 'row': 1, 'col': 1, 'status': 'agree'},
                                                      {'Z': 2, 'symbol': 'He', 'row': 1, 'col': 18, 'status': 'not yet built'},
                                                      {'Z': 3, 'symbol': 'Li', 'row': 2, 'col': 1, 'status': 'not yet built'}]})
    w('laws/laws.json', {'schema': 'estate-laws-v1', 'graph_cut': g['cut'],
                         'laws': {'gravity': {'id': 'G1', 'name': 'Gravity', 'law': 'Use concentrates: a few files carry most uses.',
                                              'means': 'A small number of files account for most uses.', 'verdict': 'HOLDS',
                                              'evidence': [key(3, g)]},
                                  'entropy': {'id': 'S1', 'name': 'Entropy', 'law': 'Copies spread.', 'means': 'More copies over time.',
                                              'verdict': 'PARTLY', 'evidence': []}}})
    w('seethrough/index.json', {'schema': 'explore-seethrough-v1', 'cut': g['cut'], 'names': 40, 'linked_files': 2,
                                'files': {'1': {'s': 1, 'b': 2, 'k': 'alpha/src/f1.js', 'n': 3, 'm': [['Cowley Substation', 4, 'exact', 'e']]},
                                          '5': {'s': 2, 'b': 2, 'k': 'alpha/src/f5.js', 'n': 1, 'm': [['Iron Acton', 2, 'exact', 'e']]}}})
    w('pilot/places.json', {'schema': 'explore-pilot-places-v1', 'cut': g['cut'],
                            'places': [{'i': 0, 'name': 'London', 'lat': 51.5, 'lon': -0.12,
                                        'files': [{'id': 1, 'key': key(1, g), 'url': 's/0001.html#f2'}, {'id': 2, 'key': key(2, g)}]},
                                       {'i': 1, 'name': 'Leeds', 'lat': 53.8, 'lon': -1.55, 'files': [{'id': 3, 'key': key(3, g)}]}]})
    return site, g


def run(site, *extra):
    return show.main(['--site', site, '--clean', os.path.join(site, 'clean-manifest.json')] + list(extra))


class TestStories(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.site, self.g = make_site(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def stories(self):
        idx = json.load(open(os.path.join(self.site, 'show', 'stories.json')))
        return idx, {s['id']: json.load(open(os.path.join(self.site, 'show', s['url']))) for s in idx['stories']}

    def test_all_six_stories(self):
        self.assertEqual(run(self.site), 0)
        idx, S = self.stories()
        self.assertEqual(idx['schema'], show.INDEX_SCHEMA)
        self.assertEqual([s['id'] for s in idx['stories']], show.ORDER)
        for s in S.values():
            self.assertEqual(s['schema'], show.STORY_SCHEMA)
            self.assertTrue(s['cards'])
            for c in s['cards']:
                self.assertIn(c['pic']['type'], ('bars', 'waffle', 'number', 'tiles', 'steps', 'scatter', 'ptable'))
                self.assertTrue(1 <= len(c['say']) <= 2, c['say'])
                self.assertTrue(c['alt'])
                self.assertTrue(c['deeper']['href'] and c['deeper']['label'])
                self.assertTrue(c['keys'], 'every card names evidence: %s' % c['say'])

    def test_numbers_come_from_inputs(self):
        run(self.site)
        _, S = self.stories()
        self.assertIn('Of 12 files, 10 stay in the cleaned view and 2 are set aside.', S['clean']['cards'][0]['say'])
        self.assertIn('2 core engines', S['engines']['cards'][0]['say'][0])
        self.assertIn('Alpha draws maps.', S['engines']['cards'][1]['say'][0])
        self.assertIn('1 of 2 steps', S['engines']['cards'][-1]['say'][1])
        self.assertIn('0.80 against 0.40', S['communities']['cards'][0]['say'][1])
        self.assertIn('2 physical-style laws', S['laws']['cards'][0]['say'][0])
        self.assertIn('1 agree', S['periodic']['cards'][-1]['say'][1])
        self.assertIn('London appears in the most files (2)', S['seethrough']['cards'][-1]['say'][1])

    def test_keys_link_to_real_section_pages(self):
        run(self.site)
        _, S = self.stories()
        hrefs = [k['href'] for s in S.values() for c in s['cards'] for k in c['keys'] if k['href']]
        self.assertTrue(hrefs)
        for h in hrefs:
            self.assertTrue(os.path.exists(os.path.join(self.site, 'show', h.split('#')[0])), h)
        near = S['clean']['cards'][1]['keys']
        self.assertEqual(near[0]['href'], '../s/0003.html#f3')  # file 10 -> section 3 block 3

    def test_deeper_links_only_to_existing_pages(self):
        run(self.site)
        _, S = self.stories()
        for s in S.values():
            for c in s['cards']:
                p = c['deeper']['href'].split('#')[0].split('?')[0]
                self.assertTrue(os.path.exists(os.path.normpath(os.path.join(self.site, 'show', p))), p)
        # chess is not in the fixture site: falls back to the visualiser community colouring
        self.assertEqual(S['communities']['cards'][-1]['deeper']['href'], '../visual/index.html#colour=community')

    def test_massless_no_code_text(self):
        run(self.site)
        for dp, _, fns in os.walk(os.path.join(self.site, 'show', 'stories')):
            for f in fns:
                t = open(os.path.join(dp, f)).read()
                self.assertIsNone(CODE_RE.search(t), f)
                self.assertLess(len(t), 40000, 'a story stays small')

    def test_noscript_has_every_card(self):
        run(self.site)
        page = open(os.path.join(self.site, 'show', 'index.html')).read()
        ns = page[page.index('<noscript>'):page.index('</noscript>')]
        _, S = self.stories()
        self.assertEqual(ns.count('<li>'), sum(len(s['cards']) for s in S.values()))
        self.assertIn('Of 12 files, 10 stay in the cleaned view', ns)
        self.assertNotIn('http://', page.replace('http://www.w3.org', ''))
        self.assertNotRegex(page, r'<(script|link)[^>]+(src|href)="(https?:)?//')

    def test_missing_inputs_skip_with_warning(self):
        site, _ = make_site(tempfile.mkdtemp(dir=self.tmp), with_inputs=False)
        self.assertEqual(show.main(['--site', site]), 0)
        idx = json.load(open(os.path.join(site, 'show', 'stories.json')))
        self.assertEqual([s['id'] for s in idx['stories']], ['engines'])
        self.assertEqual(show.main(['--site', site, '--strict']), 1)

    def test_bad_input_is_fail_safe(self):
        open(os.path.join(self.site, 'laws', 'laws.json'), 'w').write('{not json')
        self.assertEqual(run(self.site), 0)
        idx, _ = self.stories()
        self.assertNotIn('laws', [s['id'] for s in idx['stories']])

    def test_no_graph_fails(self):
        os.remove(os.path.join(self.site, 'build_graph.json'))
        self.assertEqual(show.main(['--site', self.site]), 1)

    def test_only_and_cross_cut_key_resolution(self):
        # lab from another cut: hub ids resolve through keys.json by repo/path, not by id
        lab = os.path.join(self.site, 'lab')
        d = json.load(open(os.path.join(lab, 'communities.json')))
        d['cut'] = 'older'
        d['legend']['rows'][0][6] = 0
        json.dump(d, open(os.path.join(lab, 'communities.json'), 'w'))
        json.dump({'k': ['beta@%s:src/f9.js' % C2[:12]]}, open(os.path.join(lab, 'keys.json'), 'w'))
        self.assertEqual(run(self.site, '--only', 'communities'), 0)
        idx, S = self.stories()
        self.assertEqual([s['id'] for s in idx['stories']], ['communities'])
        hubkeys = [k for c in S['communities']['cards'] for k in c['keys'] if k['k'].startswith('beta@')]
        self.assertTrue(hubkeys)
        self.assertEqual(hubkeys[0]['href'], '../s/0003.html#f2')  # file 9 by repo/path in this cut

    def test_parse_key(self):
        self.assertEqual(show.parse_key('r@%s a/b.js:1-9 %s' % (C1, C2)), ('r', 'a/b.js'))
        self.assertEqual(show.parse_key('r@abcdef123456:a/b.js'), ('r', 'a/b.js'))
        self.assertIsNone(show.parse_key('block:Al'))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(root):
    h = functools.partial(Quiet, directory=root)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


VIEWS = [(390, 844), (820, 1180), (1366, 768), (1920, 1080)]
TAPS = """() => { const out = []; document.querySelectorAll('a, button, summary').forEach(e => {
  const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
  if (!r.width || !r.height || cs.visibility === 'hidden' || r.right < 0 || r.bottom < 0 || r.left > innerWidth) return;
  if (r.width < 44 || r.height < 44) out.push(e.tagName + ' ' + (e.textContent || '').trim().slice(0, 40) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height)); });
  return out; }"""
SIDEWAYS = '() => document.documentElement.scrollWidth - innerWidth'


@unittest.skipIf(os.environ.get('SHOW_NO_BROWSER'), 'browser tests disabled')
class TestPlayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest('playwright not installed')
        cls.tmp = tempfile.mkdtemp()
        real = os.environ.get('SHOW_SITE')
        if real:
            cls.site = real
        else:
            cls.site, _ = make_site(cls.tmp)
            run(cls.site)
        cls.srv = serve(cls.site)
        cls.base = 'http://127.0.0.1:%d/show/' % cls.srv.server_address[1]
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception as ex:  # no browser on this machine
            cls.pw.stop()
            raise unittest.SkipTest('chromium unavailable: %s' % ex)
        cls.ids = [s['id'] for s in json.load(open(os.path.join(cls.site, 'show', 'stories.json')))['stories']]

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.srv.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def page(self, w, h, **kw):
        ctx = self.browser.new_context(viewport={'width': w, 'height': h}, **kw)
        pg = ctx.new_page()
        errs = []
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        return ctx, pg, errs

    def test_viewports(self):
        for w, h in VIEWS:
            with self.subTest(view='%dx%d' % (w, h)):
                ctx, pg, errs = self.page(w, h, has_touch=w < 1000)
                pg.goto(self.base + 'index.html')
                pg.wait_for_selector('#list a')
                self.assertEqual(pg.locator('#list a').count(), len(self.ids))
                self.assertLessEqual(pg.evaluate(SIDEWAYS), 0, 'list sideways scroll')
                self.assertEqual(pg.evaluate(TAPS), [], 'list taps')
                for sid in self.ids:
                    pg.goto(self.base + 'index.html#%s/1' % sid)
                    pg.wait_for_selector('#card figure svg')
                    n = json.load(open(os.path.join(self.site, 'show', 'stories', sid + '.json')))['cards']
                    for i in range(len(n)):
                        pg.wait_for_function('document.querySelector("#count").textContent.indexOf("%d of %d") >= 0' % (i + 1, len(n)))
                        pg.wait_for_timeout(200)
                        pg.evaluate('() => { const d = document.querySelector("#card details"); if (d) d.open = true; }')
                        self.assertLessEqual(pg.evaluate(SIDEWAYS), 0, '%s card %d sideways scroll' % (sid, i + 1))
                        self.assertEqual(pg.evaluate(TAPS), [], '%s card %d taps' % (sid, i + 1))
                        if i < len(n) - 1:
                            pg.keyboard.press('ArrowRight')
                self.assertEqual(errs, [])
                ctx.close()

    def test_swipe_keys_and_back(self):
        ctx, pg, errs = self.page(390, 844, has_touch=True)
        sid = self.ids[0]
        pg.goto(self.base + 'index.html#%s/1' % sid)
        pg.wait_for_selector('#card figure svg')
        box = pg.locator('#card').bounding_box()
        y = box['y'] + 60
        pg.evaluate("""([x0, x1, y]) => { const c = document.getElementById('card');
          const ev = (t, x) => c.dispatchEvent(new PointerEvent(t, {clientX: x, clientY: y, pointerType: 'touch', bubbles: true}));
          ev('pointerdown', x0); ev('pointerup', x1); }""", [box['x'] + 300, box['x'] + 40, y])
        pg.wait_for_function('location.hash.endsWith("/2")')
        self.assertFalse(pg.locator('#list').is_visible(), 'story list hidden while a story plays')
        pg.keyboard.press('ArrowLeft')
        pg.wait_for_function('location.hash.endsWith("/1")')
        self.assertTrue(pg.locator('#prev').is_disabled())
        pg.keyboard.press('Escape')
        pg.wait_for_selector('#list a')
        self.assertEqual(errs, [])
        ctx.close()

    def test_reduced_motion_and_noscript(self):
        ctx, pg, errs = self.page(390, 844, reduced_motion='reduce')
        pg.goto(self.base + 'index.html#%s/1' % self.ids[0])
        pg.wait_for_selector('#card figure svg')
        pg.locator('#next').click()
        # with reduced motion the next card is drawn at once, without the slide class
        self.assertEqual(pg.evaluate('document.getElementById("card").className'), 'card')
        ctx.close()
        ctx, pg, errs = self.page(390, 844, java_script_enabled=False)
        pg.goto(self.base + 'index.html')
        txt = pg.inner_text('main')
        self.assertIn('plain text', txt)
        self.assertGreater(pg.locator('.plain li').count(), 3)
        self.assertLessEqual(pg.evaluate(SIDEWAYS), 0)
        ctx.close()


if __name__ == '__main__':
    unittest.main()
