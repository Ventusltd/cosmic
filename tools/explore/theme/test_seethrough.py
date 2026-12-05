"""Tests for the See Through mode (PERISCOPE-64). Run: python -m unittest tools/explore/theme/test_seethrough.py

Uses See Through's real substation names (kuiper-belt/see-through/<newest>/grid-data.js). The index and browser
tests use a built site when one is given in EC_SITE (default /tmp/vk/seethrough/site) and skip otherwise.
"""
import functools
import http.server
import json
import os
import re
import shutil
import socketserver
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seethrough_index as SI  # noqa: E402

SRC = Path(os.environ.get('EC_SRC', '/home/claude/src'))
ST = SRC / 'kuiper-belt' / 'see-through'
SITE = Path(os.environ.get('EC_SITE', '/tmp/vk/seethrough/site'))
HAVE_ST = (ST.is_dir() and any(ST.glob('*/grid-data.js')))


@functools.lru_cache(maxsize=1)
def names():
    return SI.load_names(SI.newest_folder(ST))


@functools.lru_cache(maxsize=1)
def matcher():
    return SI.Matcher(names())


def found(line):
    return [(n, k) for n, k, a, b in matcher().scan(line)]


@unittest.skipUnless(HAVE_ST, 'See Through source not present')
class RealMatches(unittest.TestCase):
    def test_names_are_see_throughs_own(self):
        self.assertGreater(len(names()), 4000)
        self.assertIn('Cottam Substation', names().values())

    def test_exact(self):
        self.assertEqual(found("    substation: 'Cottam Substation',"), [('Cottam Substation', 'exact')])
        self.assertEqual(found("'a new 400 kV four-bay substation is under construction at Thorpe Marsh',"), [('Thorpe Marsh', 'exact')])

    def test_normalised(self):
        self.assertIn(('Thorpe Marsh', 'normalised'), found('"circuit":"C-drax--thorpe-marsh--400"'))
        self.assertIn(('West Burton', 'normalised'), found('for site, n in (("COTTAM", 4), ("WEST BURTON", 4),'))

    def test_suffix_variant(self):
        self.assertEqual(found('never meets "Norwich Main 400kV Substation"'), [('Norwich Main Substation', 'suffix')])
        self.assertEqual(found("normalise('COWLEY SUBSTATION') === 'COWLEY'"), [('Cowley Substation', 'suffix')])

    def test_longest_wins(self):
        # "Burton Substation" is a name too, but here it is part of "West Burton Substation"
        self.assertEqual(found("substation: 'West Burton Substation',"), [('West Burton Substation', 'exact')])

    def test_single_word_needs_context(self):
        self.assertEqual(found("// a name used twice ('Drax' is 1182 and 1368) as substation"), [('Drax', 'exact')])
        self.assertEqual(found('Drax'), [])


@unittest.skipUnless(HAVE_ST, 'See Through source not present')
class NoFalseMatches(unittest.TestCase):
    LINES = [
        'the pool is idle, so close the file and open the university page',
        'if (pool.idle) close(); // flint, harden, shin, tulip',
        'She moved from Chester to Bradford last year.',
        'Dallas, Texas and Richmond, Virginia are not in Great Britain',
        'Berwick Bank was told its nearest substation is far away',      # a wind farm, not Berwick
        "project: 'Thorpe Marsh Power Station - Battery Energy Storage'",  # a project named after the place
        'Financial close for the West Burton C battery energy storage',
        '#     (Port Talbot: blast furnaces, sinter, coke ovens, BOS)',   # lower-case prose
        'Eccles Grid Stability Ltd',
        'grid substation kv 400 132 33 primary bsp gsp',
        'const station = new Station(grid); // sub station',
        'Kingston upon Thames, Newtown, Greenfield, Belmont grid',
    ]

    def test_common_words(self):
        for line in self.LINES:
            self.assertEqual(found(line), [], line)

    def test_placeholders_and_generic_names_never_link(self):
        m = matcher()
        linkable = {nm for lst in m.full.values() for _, nm, _ in lst}
        for nm in linkable:
            self.assertNotIn('__', nm)
            self.assertIsNone(SI.BELIEF.search(nm), nm)
        self.assertNotIn('33kV Substation', linkable)
        self.assertNotIn('Sub Station', linkable)


def load_index():
    p = SITE / 'seethrough' / 'index.json'
    return json.loads(p.read_text(encoding='utf-8')) if p.is_file() else None


@unittest.skipUnless(HAVE_ST and load_index(), 'no built site with seethrough/index.json')
class IndexEvidence(unittest.TestCase):
    def setUp(self):
        self.idx = load_index()
        self.g = json.loads((SITE / 'build_graph.json').read_text(encoding='utf-8'))
        self.files = {str(f['id']): f for f in self.g['files']}

    def test_every_match_is_on_its_line(self):
        known = set(names().values())
        checked = 0
        for fid, rec in self.idx['files'].items():
            f = self.files[fid]
            self.assertEqual(rec['k'], '%s/%s' % (f['repo'], f['path']))
            self.assertEqual((rec['s'], rec['b']), (f['section'], f['block']))
            lines = (SRC / f['repo'] / f['path']).read_text(encoding='utf-8', errors='replace').splitlines()
            for name, line, kind, ev in rec['m']:
                self.assertIn(name, known)
                self.assertIn(kind, ('exact', 'normalised', 'suffix'))
                if line:
                    hits = [n for n, k, a, b in matcher().scan(lines[line - 1])]
                    self.assertIn(name, hits, '%s:%d' % (rec['k'], line))
                    checked += 1
        self.assertGreater(checked, 50)

    def test_deep_link_opens_that_name(self):
        nm = names()
        for rec in self.idx['files'].values():
            for m in rec['m'][:5]:
                self.assertEqual(SI.landing(nm, m[0]), m[0])

    def test_repos_are_exact_cosmos_names(self):
        tsv = SI.load_repos(ST.parent / 'cosmos')
        for repo, name in self.idx['repos'].items():
            self.assertIn(name, tsv)
            self.assertEqual(repo.lower(), name.lower())

    def test_sections_point_at_linked_files(self):
        for sec, ids in self.idx['sections'].items():
            for i in ids:
                self.assertEqual(str(self.idx['files'][str(i)]['s']), sec)


class PageTextUnchanged(unittest.TestCase):
    def test_inject_touches_only_the_head(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / 's').mkdir()
            (tmp / 'repos').mkdir()
            page = '<!doctype html><html><head><title>T</title></head><body><h1>Cottam Substation</h1><p>x</p></body></html>'
            (tmp / 's' / '0001.html').write_text(page, encoding='utf-8')
            (tmp / 'repos' / 'r.html').write_text(page, encoding='utf-8')
            SI.inject(tmp)
            SI.inject(tmp)                      # idempotent
            for p in (tmp / 's' / '0001.html', tmp / 'repos' / 'r.html'):
                t = p.read_text(encoding='utf-8')
                self.assertEqual(t.split('</head>')[1], page.split('</head>')[1])
                self.assertEqual(t.count('data-ec-seethrough'), 2)
            self.assertTrue((tmp / 'theme' / 'seethrough.js').is_file())
        finally:
            shutil.rmtree(tmp)

    def test_no_belief_words_in_shipped_files(self):
        for name in ('seethrough.js', 'seethrough.css'):
            t = (HERE / name).read_text(encoding='utf-8')
            self.assertIsNone(re.search(r'(?i)\b(god|holy|divine|sacred|heaven|prayer|church|temple|spirit|soul)\b', t), name)

    def test_live_app_by_url(self):
        self.assertEqual(SI.LIVE, 'https://ventusltd.github.io/kuiper-belt/see-through/')


def _serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    h = functools.partial(Quiet, directory=str(root))
    s = socketserver.ThreadingTCPServer(('127.0.0.1', 0), h)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


try:
    from playwright.sync_api import sync_playwright  # noqa: F401
    HAVE_PW = True
except Exception:  # pragma: no cover
    HAVE_PW = False


@unittest.skipUnless(HAVE_PW and load_index() and (SITE / 'theme' / 'seethrough.js').is_file(), 'needs playwright and an injected site')
class Browser(unittest.TestCase):
    """The page's own text is the same with and without seethrough.js; the button opens the deep link."""

    def test_section_page(self):
        from playwright.sync_api import sync_playwright
        idx = load_index()
        sec = sorted(idx['sections'], key=int)[0]
        rec = idx['files'][str(idx['sections'][sec][0])]
        srv = _serve(SITE)
        url = 'http://127.0.0.1:%d/s/%04d.html' % (srv.server_address[1], int(sec))
        strip = """() => { const c = document.body.cloneNode(true); c.querySelectorAll('[data-st]').forEach(n => n.remove());
                   return c.textContent.replace(/\\s+/g, ' ').trim(); }"""
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_page(viewport={'width': 390, 'height': 844})
                pg.route('**/theme/seethrough.js', lambda r: r.abort())
                pg.route('**/kuiper-belt/**', lambda r: r.abort())
                pg.goto(url); pg.wait_for_timeout(3000)
                before = pg.evaluate(strip)
                pg2 = b.new_page(viewport={'width': 390, 'height': 844})
                pg2.route(re.compile(r'^(?!http://127\.0\.0\.1).*'), lambda r: r.abort())
                pg2.goto(url); pg2.wait_for_timeout(3000)
                self.assertEqual(pg2.evaluate(strip), before)
                btn = pg2.locator('[data-st-file] button, button[data-st-file]').first
                btn.scroll_into_view_if_needed(); btn.click()
                if pg2.locator('.st-pick').count():
                    pg2.locator('.st-pick').first.click()
                src = pg2.locator('.st-overlay iframe').get_attribute('src')
                self.assertTrue(src.startswith(idx['base'] + '#sub='), src)
                self.assertTrue(src.endswith('&view=3d'))
                self.assertIn('mentioned in ' + rec['k'], pg2.locator('.st-where').inner_text())
                pg2.locator('.st-x').click()
                self.assertEqual(pg2.locator('.st-overlay').count(), 0)
                b.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    unittest.main()
