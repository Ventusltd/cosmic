"""Tests for the Explore Code page layer (theme/play.*): python -m pytest tools/explore/theme/test_theme.py (or run directly).

Checks: injection is idempotent, page text/ids are unchanged, no external hosts, tags land in <head> with the
right relative paths, the digest copies build_graph.json values only, and the Pilot page hook is a plain copy."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import inject  # noqa: E402

GRAPH = {
    "schema": "explore-build-graph-v1", "cut": "2026-12-05T15:19:52+00:00",
    "roles": [{"id": "render", "title": "Rendering", "colour": "#ff6666"}, {"id": "geodesy", "title": "Geodesy", "colour": "#00ffff"}],
    "topics": [{"id": "cables", "title": "Cables and conductors", "sections": 2}],
    "sections": [{"section": 1, "url": "s/0001.html", "topic": "cables", "title": "One"},
                 {"section": 2, "url": "s/0002.html", "topic": "cables", "title": "Two"}],
    "files": [
        {"id": 0, "repo": "r1", "section": 1, "block": 1, "title": "A", "pattern": "huntMe", "role": "render", "lang": "JavaScript",
         "published": "https://example.org/tool/", "data_contracts": {"crs": ["WGS84 / EPSG:4326"]}},
        {"id": 1, "repo": "r1", "section": 1, "block": 2, "title": "B", "pattern": "huntMe", "role": "geodesy", "lang": "Python",
         "published": "", "data_contracts": {"crs": []}},
        {"id": 2, "repo": "r2", "section": 2, "block": 1, "title": "C", "pattern": "huntMe", "role": "render", "lang": "Python",
         "published": "", "data_contracts": {"crs": []}},
    ],
}
PAGE = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{t}</title><link rel="stylesheet" href="{r}explore.css">'
        '<script type="application/ld+json">{{"a":1}}</script></head><body><header><h1 id="top">{t}</h1>'
        '<p class="k">Cut 2026-12-05T15:19:52+00:00. Notes.</p></header><nav><a href="{r}index.html">All topics</a></nav>'
        '<main><section id="f1" class="file r-render"><h2>A</h2><p>Text &amp; more</p></section></main></body></html>')


class TextOnly(HTMLParser):
    """Visible text, ids and anchors of a page (script/style bodies left out)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text, self.ids, self.skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.skip += 1
        for k, v in attrs:
            if k in ('id', 'name'):
                self.ids.append(v)

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.skip:
            self.skip -= 1

    def handle_data(self, d):
        if not self.skip:
            self.text.append(d)


def text_of(html: str):
    p = TextOnly()
    p.feed(html)
    return ''.join(p.text), p.ids


def make_site(root: Path) -> Path:
    site = root / 'explore-code'
    for rel in ('index.html', 's/0001.html', 's/0002.html', 'topics/cables.html', 'visual/index.html'):
        f = site / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(PAGE.format(t=rel, r='../' * rel.count('/')), encoding='utf-8')
    (site / 'build_graph.json').write_text(json.dumps(GRAPH), encoding='utf-8')
    return site


class InjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.site = make_site(self.tmp)
        self.orig = {p: p.read_text(encoding='utf-8') for p in self.site.rglob('*.html')}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def snapshot(self):
        return {p: p.read_bytes() for p in sorted(self.site.rglob('*')) if p.is_file()}

    def test_idempotent(self):
        first = inject.run(self.site, quiet=True)
        self.assertEqual(first['changed'], 5)
        snap = self.snapshot()
        second = inject.run(self.site, quiet=True)
        self.assertEqual(second['changed'], 0)
        self.assertEqual(snap, self.snapshot())

    def test_text_ids_and_body_unchanged(self):
        inject.run(self.site, quiet=True)
        for p, old in self.orig.items():
            new = p.read_text(encoding='utf-8')
            self.assertEqual(text_of(old), text_of(new), p)
            self.assertEqual(old[old.index('</head>'):], new[new.index('</head>'):], p)  # body byte-identical
            self.assertEqual(inject.TAG_RE.sub('', new), old, p)                      # only tagged additions

    def test_one_link_one_deferred_script_in_head(self):
        inject.run(self.site, quiet=True, ide=False)
        for p in self.orig:
            h = p.read_text(encoding='utf-8')
            head = h[:h.index('</head>')]
            self.assertEqual(len(re.findall(r'<link[^>]*data-ec-theme="play"', head)), 1, p)
            self.assertEqual(len(re.findall(r'<script defer src="[^"]*theme/play\.js\?v=\w+" data-ec-theme="play"></script>', head)), 1, p)
            self.assertNotIn('data-ec-theme', h[h.index('</head>'):])
        s1 = (self.site / 's/0001.html').read_text(encoding='utf-8')
        self.assertIn('href="../theme/play.css?v=', s1)
        self.assertIn('href="theme/play.css?v=', (self.site / 'index.html').read_text(encoding='utf-8'))
        self.assertTrue((self.site / 'theme/play.js').is_file() and (self.site / 'theme/play.css').is_file())

    def test_no_external_hosts(self):
        inject.run(self.site, quiet=True)
        for name in ('play.css', 'play.js'):
            src = (HERE / name).read_text(encoding='utf-8')
            self.assertIsNone(re.search(r'(https?:)?//[a-z0-9.-]+\.[a-z]{2,}', src.split('*/', 1)[-1] if name.endswith('.css') else
                                        re.sub(r'^\s*(/\*|\*|//).*$', '', src, flags=re.M)), name)
            self.assertNotRegex(src, r'@import|cdn\.|googleapis|jsdelivr|unpkg')
        for p in self.orig:
            tags = ''.join(m.group(0) for m in inject.TAG_RE.finditer(p.read_text(encoding='utf-8')))
            self.assertNotRegex(tags, r'(https?:)?//')

    def test_digest_copies_graph(self):
        inject.run(self.site, quiet=True)
        d = json.loads((self.site / 'theme/play-index.json').read_text(encoding='utf-8'))
        self.assertEqual(d['cut'], GRAPH['cut'])
        self.assertEqual(d['patterns'], ['huntMe'])
        self.assertNotIn('hunts', d)                              # no hunt list (owner addenda 38 and 39)
        self.assertEqual(d['urls'], ['https://example.org/tool/'])
        self.assertEqual([f[4] for f in d['files']], [1, 0, 0])   # crs flag only where the graph names one
        self.assertEqual(d['topics'][0][3], [2, 1])               # role counts per topic
        self.assertEqual([s[1] for s in d['sections']], ['s/0001.html', 's/0002.html'])

    def test_rerun_replaces_old_version_tags(self):
        p = self.site / 'index.html'
        p.write_text(self.orig[p].replace('</head>', '<link rel="stylesheet" href="theme/play.css?v=old" data-ec-theme="play"></head>'))
        inject.run(self.site, quiet=True)
        self.assertEqual(p.read_text(encoding='utf-8').count('data-ec-theme="play"'), 2)  # one link + one script

    def test_pilot_hook_copies_when_present(self):
        fake = self.tmp / 'theme'
        fake.mkdir()
        for n in ('play.css', 'play.js'):
            shutil.copy(HERE / n, fake / n)
        (fake / 'pilot.html').write_text('<!doctype html><html><head><title>P</title></head><body data-pl-nohud>Pilot</body></html>')
        (fake / 'pilot.js').write_text('//p')
        (fake / 'pilot-places.json').write_text('{}')
        old = inject.HERE
        inject.HERE = fake
        try:
            inject.run(self.site, quiet=True)
            snap = self.snapshot()
            self.assertEqual(inject.run(self.site, quiet=True)['changed'], 0)
            self.assertEqual(snap, self.snapshot())
        finally:
            inject.HERE = old
        page = (self.site / 'pilot/index.html').read_text()
        self.assertNotIn('data-ec-theme', page)   # Drone View carries no play layer (owner addenda 38 and 39)
        self.assertEqual(text_of(page)[0], 'PPilot')
        self.assertEqual((self.site / 'pilot/places.json').read_text(), '{}')
        self.assertFalse((self.site / 'pilot/pilot.css').exists())

    def test_storage_only_cleared_and_wrapped(self):
        js = (HERE / 'play.js').read_text(encoding='utf-8')
        self.assertNotIn('setItem', js)                           # keeps no progress (owner addenda 38 and 39)
        self.assertNotIn('getItem', js)
        self.assertEqual(len(re.findall(r'localStorage', js.split('*/', 1)[-1])), 2)   # Object.keys(...) and removeItem only
        self.assertRegex(js, r'try \{\s*Object\.keys\(localStorage\)\.forEach\(function \(k\) \{ if \(k\.indexOf\(\'ec-play:\'\) === 0\) localStorage\.removeItem\(k\); \}\);\s*\} catch')
        self.assertNotRegex(js.lower(), r'\b(god|divine|holy|heaven|sacred|prayer|blessed|maya)\b')

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_play_js_parses(self):
        r = subprocess.run(['node', '--check', str(HERE / 'play.js')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class RealSiteTest(unittest.TestCase):
    """Optional: the latest local build, copied, injected twice."""
    SRC = Path('/tmp/site8/explore-code')

    @unittest.skipUnless(SRC.is_dir(), 'no local build')
    def test_real_build(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            site = tmp / 'explore-code'
            shutil.copytree(self.SRC, site, ignore=shutil.ignore_patterns('*.parquet', 'theme', 'pilot'))
            pages = sorted(p for p in site.rglob('*.html'))
            sample = pages[::97]
            before = {p: p.read_text(encoding='utf-8') for p in sample}
            st = inject.run(site, quiet=True, ide=False)
            self.assertEqual(st['pages'], len(pages))
            self.assertEqual(inject.run(site, quiet=True, ide=False)['changed'], 0)
            for p, old in before.items():
                self.assertEqual(text_of(old), text_of(p.read_text(encoding='utf-8')), p)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
