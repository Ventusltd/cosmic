#!/usr/bin/env python3
"""Tests for tools/explore/build.py (unittest, no network).

Builds two tiny git repositories (remotes https://github.com/Ventusltd/<name>) and an essays folder in a
temporary directory, runs build() into a temporary output folder and checks titles, README context,
essays, licences, synopses, build_graph.json against GRAPH-CONTRACT.md, sitemaps, JSON-LD and links.

Also a link checker for a real build:  python tools/explore/test_build.py --check-links /tmp/site/explore-code
"""
import contextlib
import html.parser
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402

MIT = """MIT License

Copyright (c) 2026 Ventus Ltd

Permission is hereby granted, free of charge, to any person obtaining a copy of this software...
"""

ALPHA = {
    'LICENSE': MIT,
    'README.md': '# Alpha\n\n[![ci](https://img.shields.io/x.svg)](https://example.org)\n\n'
                 'Alpha maps the 132kV overhead line network for grid engineers and planners.\n\n## More\n\n- a\n- b\n',
    '132kV/README.md': '# 132kV\n\nThis folder holds the coordinates of the 132kV overhead lines used by route checks.\n',
    '132kV/ohl_coordinates.py': 'def coords_of(line):\n    return [(p[0], p[1]) for p in line]\n',
    '132kV/route_check.py': ('from ohl_coordinates import coords_of\n\n\ndef check(line):\n    return len(coords_of(line))\n\n\n'
                             'if __name__ == "__main__":\n    print(check([]))\n'),
    'map/index.html': ('<!doctype html><html><head><title>OHL map</title><script src="app.js"></script></head>'
                       '<body><h1>132kV network map</h1><div id="map"></div></body></html>\n'),
    'map/app.js': ("const map = new maplibregl.Map({container: 'map'});\n"
                   "fetch('data/132kv_ohl.geojson').then(r => r.json());\n"
                   "fetch('https://ukpowernetworks.opendatasoft.com/api/records/1.0/search/?dataset=x');\n"
                   "map.addLayer({id: 'a_roads', type: 'line', source: 'roads'});\n"
                   "document.getElementById('map').innerHTML = '';\n"
                   "function drawLines() { return 1; }\n"),
    'employers_requirments_large_scale_solar/print/index.html': '<!doctype html><html><body><p>x</p></body></html>\n',
    'apps/substation-finder/Si/202609060537-substation-intelligence.js': (
        'function dockLayers(a) {\n  return a;\n}\nfunction restoreLayers(b) {\n  return b;\n}\n'),
    'orphan.js': 'function lonelyHelper(x) {\n  return x * 2;\n}\n',
    '.github/workflows/ci.yml': 'name: CI\non: push\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ok\n',
    'tests/test_alpha.py': 'def test_one():\n    assert 1 + 1 == 2\n',
}
BETA = {
    'README.md': '# Beta\n\nBeta keeps a small list of substations for testing the explorer build.\n',
    'lib/util.js': "export function addOne(x) {\n  return x + 1;\n}\n",
    'main.js': "import { addOne } from './lib/util.js';\nconsole.log(addOne(1));\n",
}
ESSAY = '---\ntitle: Why the 132kV lines matter\n---\n# Heading in essay\n\nPeople wrote this about **132kV** lines.\n\n- one\n- two\n'


def read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def make_repo(root, name, files):
    d = os.path.join(root, name)
    for p, text in files.items():
        full = os.path.join(d, p)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'w') as fh:
            fh.write(text)
    run = lambda *a: subprocess.run(['git', '-C', d] + list(a), check=True, capture_output=True)
    run('init', '-q')
    run('config', 'user.email', 't@example.org')
    run('config', 'user.name', 'T')
    run('add', '-A')
    run('commit', '-qm', 'init')
    run('remote', 'add', 'origin', 'https://github.com/Ventusltd/%s' % name)


class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids, self.ld = [], set(), []
        self._ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for k in ('href', 'src'):
            if a.get(k):
                self.links.append(a[k])
        for k in ('id', 'name'):
            if a.get(k) and tag != 'meta':
                self.ids.add(a[k])
        self._ld = tag == 'script' and a.get('type') == 'application/ld+json'

    def handle_data(self, data):
        if self._ld:
            self.ld.append(data)

    def handle_endtag(self, tag):
        self._ld = False


def parse(path):
    p = Links()
    with open(path, encoding='utf-8') as fh:
        p.feed(fh.read())
    return p


def check_links(root, anchors=True):
    """Every relative href/src in every .html under root resolves to a file (and its #anchor, if anchors)."""
    bad, pages, n = [], {}, 0
    for dp, dn, fn in os.walk(root):
        for f in fn:
            if f.endswith('.html'):
                pages[os.path.join(dp, f)] = None
    cache = {}

    def ids(path):
        if path not in cache:
            cache[path] = parse(path).ids
        return cache[path]
    for page in pages:
        for link in parse(page).links:
            if re.match(r'^[a-z][a-z0-9+.-]*:', link, re.I) or link.startswith('//') or '${' in link:
                continue
            n += 1
            u = urllib.parse.urlsplit(link)
            target = os.path.normpath(os.path.join(os.path.dirname(page), urllib.parse.unquote(u.path))) if u.path else page
            if not os.path.exists(target):
                bad.append((page, link))
            elif anchors and u.fragment and target.endswith('.html') and u.fragment not in ids(target):
                bad.append((page, link))
    return n, bad


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = cls.tmp.name
        src = os.path.join(t, 'src')
        make_repo(src, 'alpha', ALPHA)
        make_repo(src, 'beta', BETA)
        es = os.path.join(t, 'essays', 'alpha')
        os.makedirs(es)
        with open(os.path.join(es, '132kV.md'), 'w') as fh:
            fh.write(ESSAY)
        with open(os.path.join(t, 'essays', 'README.md'), 'w') as fh:
            fh.write('# format notes, not an essay\n')
        cls.out = os.path.join(t, 'out', 'explore-code')
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            cls.stats = build.build(src, cls.out, 'https://example.org/explore-code/', 10, 40,
                                    os.path.join(t, 'nowhere'), os.path.join(t, 'essays'))
        cls.log = err.getvalue()
        with open(os.path.join(cls.out, 'build_graph.json'), encoding='utf-8') as fh:
            cls.g = json.load(fh)
        cls.byp = {(f['repo'], f['path']): f for f in cls.g['files']}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def f(self, repo, path):
        return self.byp[(repo, path)]

    def section_html(self, repo, path):
        f = self.f(repo, path)
        with open(os.path.join(self.out, 's', '%04d.html' % f['section']), encoding='utf-8') as fh:
            return fh.read()

    # --- titles and name evidence
    def test_titles(self):
        self.assertEqual(self.f('alpha', '132kV/ohl_coordinates.py')['title'], '132kV Overhead Line (OHL) Coordinates')
        self.assertEqual(self.f('alpha', 'employers_requirments_large_scale_solar/print/index.html')['title'],
                         "Employers' Requirements, Large-Scale Solar — Print Page")
        si = self.f('alpha', 'apps/substation-finder/Si/202609060537-substation-intelligence.js')
        self.assertEqual(si['title'], 'Substation Intelligence')
        self.assertIn('version 2026-09-06 05:37', self.section_html('alpha', si['path']))
        self.assertEqual(build.title_of('x', 'cables/202609051921-cable_sizing.py'), 'Cable Sizing')
        page = self.section_html('alpha', '132kV/ohl_coordinates.py')
        self.assertRegex(page, r'<h2>132kV Overhead Line \(OHL\) Coordinates</h2>')

    def test_kind_and_name_words(self):
        self.assertEqual(self.f('alpha', 'map/index.html')['kind'], 'page')
        self.assertEqual(self.f('alpha', 'tests/test_alpha.py')['kind'], 'test')
        self.assertEqual(self.f('alpha', '.github/workflows/ci.yml')['kind'], 'workflow')
        self.assertEqual(self.f('alpha', '132kV/route_check.py')['kind'], 'Python CLI')
        self.assertIn('requirements', self.f('alpha', 'employers_requirments_large_scale_solar/print/index.html')['name_words'])

    def test_achieves_from_name(self):
        si = self.f('alpha', 'apps/substation-finder/Si/202609060537-substation-intelligence.js')
        self.assertTrue(si['achieves'].startswith('Script for Substation Intelligence: defines dockLayers, restoreLayers'), si['achieves'])
        self.assertEqual(si['achieves_provenance'], 'name')
        self.assertNotIn('Not stated in the file', self.section_html('alpha', si['path']))

    def test_achieves_from_readme(self):
        f = self.f('alpha', '132kV/ohl_coordinates.py')
        self.assertEqual(f['achieves_provenance'], 'readme')
        self.assertIn('coordinates of the 132kV overhead lines', f['achieves'])

    # --- context tiers
    def test_readme_context(self):
        f = self.f('beta', 'main.js')
        self.assertEqual(f['essay_status'], 'readme_derived')
        self.assertIn('small list of substations', f['context'])
        page = self.section_html('beta', 'main.js')
        self.assertIn('Environment and domain context', page)
        self.assertEqual(page.count('Beta keeps a small list'), 1)  # once per folder README per page
        self.assertEqual(self.g['repos'][0]['readme_summary'][:5], 'Alpha')
        self.assertNotIn('shields', self.g['repos'][0]['readme_summary'])

    def test_essay_promoted(self):
        f = self.f('alpha', '132kV/route_check.py')
        self.assertEqual(f['essay_status'], 'human')
        page = self.section_html('alpha', f['path'])
        self.assertIn('Written by people', page)
        self.assertIn('People wrote this about <strong>132kV</strong> lines.', page)
        self.assertLess(page.index('Written by people'), page.index('In this section'))
        self.assertEqual(self.f('alpha', 'orphan.js')['essay_status'], 'readme_derived')

    # --- licences
    def test_licences(self):
        lic = {r['repo']: r for r in self.g['repos']}
        self.assertEqual(lic['alpha']['license'], 'MIT')
        self.assertEqual(lic['alpha']['license_file'], 'LICENSE')
        self.assertEqual(lic['beta']['license'], 'none found')
        self.assertIsNone(lic['beta']['license_file'])
        self.assertIn('WARNING: beta: no LICENSE', self.log)
        self.assertNotIn('WARNING: alpha', self.log)
        self.assertEqual(build.license_of('GNU AFFERO GENERAL PUBLIC LICENSE\n Version 3'), 'AGPL-3.0')
        self.assertEqual(build.license_of('CERN Open Hardware Licence'), 'other (see LICENSE)')
        with open(os.path.join(self.out, 'repos', 'beta.html')) as fh:
            self.assertIn('none found', fh.read())

    # --- synopsis
    def test_synopsis(self):
        s = self.f('alpha', 'map/app.js')['synopsis']
        for want in ('maps', '132kV overhead lines', 'A roads', 'UK Power Networks open data', 'Part of Alpha'):
            self.assertIn(want, s)
        self.assertTrue(self.f('alpha', '132kV/route_check.py')['synopsis'].startswith('Python tool for 132kV Route Check'))
        self.assertTrue(self.f('alpha', 'map/index.html')['synopsis'].startswith('Page for'))
        self.assertIn('<p class="syn">%s' % self.f('alpha', 'map/app.js')['synopsis'][:20],
                      self.section_html('alpha', 'map/app.js'))

    # --- graph contract
    def test_graph_contract(self):
        g = self.g
        self.assertEqual(g['schema'], 'explore-build-graph-v1')
        for k in ('cut', 'base', 'topics', 'repos', 'sections', 'files', 'roles'):
            self.assertIn(k, g)
        self.assertEqual([r['id'] for r in g['roles']], [k for k, t, c in build.ROLES])
        self.assertEqual(g['roles'][0]['colour'], '#00ffff')
        for r in g['repos']:
            self.assertRegex(r['commit'], r'^[0-9a-f]{40}$')
            self.assertIsInstance(r['citation'], bool)
        for s in g['sections']:
            self.assertTrue(os.path.exists(os.path.join(self.out, s['url'])))
            self.assertIsInstance(s['title'], str)
        types = {'id': int, 'repo': str, 'path': str, 'folder_hierarchy': list, 'lang': str, 'lines': int, 'section': int,
                 'block': int, 'title': str, 'achieves': str, 'why': str, 'context': str, 'essay_status': str, 'stage': str,
                 'imports': list, 'imports_external': list, 'dependents': list, 'defines': list, 'pure': bool,
                 'role': str, 'pattern': str, 'entry': bool, 'reachable': bool, 'synopsis': str, 'kind': str,
                 'name_words': list}
        n = len(g['files'])
        for i, f in enumerate(g['files']):
            self.assertEqual(f['id'], i)
            for k, t in types.items():
                self.assertIsInstance(f[k], t, k)
            self.assertIn(f['stage'], ('ingest', 'transform', 'output', 'unknown'))
            self.assertIn(f['essay_status'], ('human', 'readme_derived', 'auto'))
            self.assertIn(f['role'], [r['id'] for r in g['roles']])
            self.assertLessEqual(len(f['defines']), 30)
            for j in f['imports']:
                self.assertTrue(0 <= j < n)
                self.assertIn(i, g['files'][j]['dependents'])
            for j in f['dependents']:
                self.assertIn(i, g['files'][j]['imports'])
            if f['entry']:
                self.assertTrue(f['reachable'])

    def test_function_signals(self):
        app, idx = self.f('alpha', 'map/app.js'), self.f('alpha', 'map/index.html')
        self.assertIn(idx['id'], app['dependents'])
        self.assertFalse(app['pure'])
        self.assertEqual(app['stage'], 'output')
        self.assertTrue(app['reachable'])
        self.assertTrue(self.f('alpha', '132kV/route_check.py')['entry'])
        coords = self.f('alpha', '132kV/ohl_coordinates.py')
        self.assertTrue(coords['pure'])
        self.assertEqual(coords['stage'], 'transform')
        self.assertTrue(coords['reachable'])
        self.assertIn('Used by 1 file', coords['why'])
        orphan = self.f('alpha', 'orphan.js')
        self.assertFalse(orphan['entry'])
        self.assertFalse(orphan['reachable'])
        self.assertIn('Not reached from any entry point (candidate for review)', self.section_html('alpha', 'orphan.js'))
        self.assertEqual(self.f('alpha', 'tests/test_alpha.py')['role'], 'test')
        self.assertEqual(self.f('alpha', '.github/workflows/ci.yml')['role'], 'automation')
        self.assertEqual(self.f('alpha', 'map/index.html')['role'], 'render')
        self.assertIn('section.file', read(os.path.join(self.out, 'explore.css')))
        self.assertIn('class="file r-', self.section_html('alpha', 'orphan.js'))

    def test_reachability_reported(self):
        with open(os.path.join(self.out, 'llms.txt')) as fh:
            llms = fh.read()
        self.assertTrue(llms.startswith('# GlobalGrid2050 Explore Code\n\nAttribution: Ventus Ltd — GlobalGrid2050.'))
        self.assertIn('Reachability:', llms)
        self.assertIn('- alpha: MIT', llms)
        with open(os.path.join(self.out, 'index.html')) as fh:
            idx = fh.read()
        for want in ('Colours: what each file does', 'About this estate', 'Licences', 'All repositories A–Z',
                     'Supporting data, simulation and R&amp;D', 'Reachability:', '<details>'):
            self.assertIn(want, idx)
        self.assertLess(idx.index('Start with a topic'), idx.index('Supporting data'))
        self.assertLess(idx.index('Supporting data'), idx.index('All repositories A–Z'))

    # --- SEO
    def test_sitemaps_and_seo(self):
        for n in ('sitemap.xml', 'sitemap-essays.xml', 'sitemap-code.xml', 'robots-sitemaps.txt'):
            self.assertTrue(os.path.exists(os.path.join(self.out, n)), n)
        with open(os.path.join(self.out, 'sitemap.xml')) as fh:
            sm = fh.read()
        self.assertIn('<sitemapindex', sm)
        self.assertIn('https://example.org/explore-code/sitemap-code.xml', sm)
        with open(os.path.join(self.out, 'sitemap-code.xml')) as fh:
            self.assertIn('/s/0001.html', fh.read())
        with open(os.path.join(self.out, 'robots-sitemaps.txt')) as fh:
            self.assertIn('Sitemap: https://example.org/explore-code/sitemap.xml', fh.read())
        titles, lds = [], 0
        for dp, dn, fn in os.walk(self.out):
            for name in fn:
                if not name.endswith('.html'):
                    continue
                path = os.path.join(dp, name)
                text = read(path)
                titles.append(re.search(r'<title>(.*?)</title>', text).group(1))
                self.assertIn('<meta name="author" content="Ventus Ltd — GlobalGrid2050">', text)
                self.assertIn('<link rel="canonical" href="https://example.org/explore-code/', text)
                self.assertIn('Part of:', text)
                for block in parse(path).ld:
                    d = json.loads(block)
                    lds += 1
                    if d.get('@type') == 'SoftwareSourceCode':
                        self.assertEqual(d['author']['name'], 'Ventus Ltd')
                        self.assertTrue(d['codeRepository'].startswith('https://github.com/Ventusltd/'))
                if '/s/' in path:
                    self.assertIn('SoftwareSourceCode', text)
        self.assertEqual(len(titles), len(set(titles)), 'page titles must be unique')
        self.assertGreater(lds, 1)
        alpha = [s for s in self.g['sections'] if 'alpha' in s['repos']][0]
        text = read(os.path.join(self.out, alpha['url']))
        d = json.loads(parse(os.path.join(self.out, alpha['url'])).ld[0])
        self.assertTrue(d['license'].startswith('https://github.com/Ventusltd/alpha/blob/'))
        self.assertIn('href="../repos/alpha.html"', text)
        self.assertIn('href="../topics/', text)

    def test_links_resolve(self):
        n, bad = check_links(self.out)
        self.assertGreater(n, 50)
        # visual/ is written by visualise.py beside the pages in the real build, not by build().
        self.assertEqual([b for b in bad if not b[1].startswith('visual/')], [])

    def test_markdown_and_readme_helpers(self):
        self.assertEqual(build.readme_summary('# T\n\n[![b](x)](y)\n\n- link\n- list\n\nA real paragraph about **cables** and '
                                              '[conductors](http://x) here.\n'),
                         'A real paragraph about cables and conductors here.')
        h = build.md_html('# H\n\nText with `code` and [link](https://x.org).\n\n1. a\n2. b\n\n```\n<x>\n```\n')
        self.assertIn('<h2>H</h2>', h)
        self.assertIn('<code>code</code>', h)
        self.assertIn('<a href="https://x.org">link</a>', h)
        self.assertIn('<ol><li>a</li><li>b</li></ol>', h)
        self.assertIn('&lt;x&gt;', h)
        self.assertNotIn('<a href="javascript', build.md_html('[x](javascript:alert(1))'))


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--check-links':
        n, bad = check_links(sys.argv[2])
        print('%d internal links checked, %d broken' % (n, len(bad)))
        for b in bad[:30]:
            print('BROKEN', *b)
        sys.exit(1 if bad else 0)
    unittest.main()
