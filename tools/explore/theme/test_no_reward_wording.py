"""No reward devices in Explore Code (owner addenda 38 to 40, 6 December 2026).

    python -m pytest -q tools/explore/theme/test_no_reward_wording.py        (no browser; about a second)

The owner: "keep the app professional not social media casino", "streak and all of that keep it neutral and large
infrastructure government level focus", and "the chess game is in good taste". So: no badges, streaks, visit-day counts,
points, praise notes, daily picks or anything built to pull a person back, in any theme script or any built page.
Considered play of skill, like the chess game (tools/explore/chess, not scanned here), stays welcome.

Scanned, with comments taken out (a comment may say what is not allowed): every theme/*.js, *.css and *.html, and every
page and asset of a site built by inject.py from a small fixture graph (which includes the Drone View page when
theme/pilot.html exists). Set REWARD_SCAN_SITE=<a built explore-code folder> to scan a real build as well: its theme/ and
pilot/ assets in full, and the chrome of every page (the page with its <main> taken out, since <main> quotes estate
READMEs and code, which are not product wording; titles copied from build_graph.json are left out too).
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import inject  # noqa: E402
from test_theme import GRAPH, make_site  # noqa: E402

# Each pattern names one reward or return device. Matched case-insensitively on code and text with comments removed.
FORBIDDEN = [
    (r'["\'`>][^"\'`<\n]*\bbadges?\b(?![-_])', 'badge in a string or text'),   # .badge, the role chip class, is allowed below
    (r'(?<![A-Za-z_$])streak(?![A-Za-z_$])', 'streak'),        # pilot.js keeps its speed-line variable "streaks" (a visual)
    (r'["\'`>][^"\'`<\n]*\bstreaks\b', 'streaks in a string'),
    (r'\b\d+\s*(points|pts|xp)\b|\+\s*\d+\s*(points|xp)\b|\bpoints?\s+(earned|scored|awarded)\b', 'points'),
    (r'\b(leaderboard|achievements?|level\s*up|xp\s*bar)\b', 'score device'),
    (r'\b(earned|unlocked)\b', 'earned / unlocked'),
    (r'\b(well done|great job|good job|nice work|nice one|awesome|amazing|congratulations|congrats|you did it|keep it up|'
     r'keep going|bravo|hooray|woo+hoo|nailed it)\b', 'praise'),
    (r'\b(code of the day|come back tomorrow|days? in a row|don.?t break|pages visited|hunt complete|hunt target|pattern hunt|'
     r'daily (reward|bonus|challenge|pick)|rewards?)\b', 'pull-back device'),
    (r'["\'`>][^"\'`<\n]*\b(visited|collected:)', 'visit or collection mark in a string or text'),   # ide.js visited(i) marks the rail in-page
    (r'\.pl-(badges?|toast|hunt|meter|visited|count|where|flash|target)\b|[.#][\w-]*(streak|badges)\b', 'reward style or element'),
    (r'[⚀-⚅\U0001F3B0\U0001F3B2\U0001F3C6\U0001F389\U0001F38A\U0001F525\U0001F3C5\U0001F396⭐]', 'dice, trophy or party glyph'),
]
ALLOWED = [re.compile(p) for p in (
    r'''(class|cls)\s*[:=]\s*['"][^'"]*\bbadge\b''',            # role chip class from explore.css
    r'\.badge\b',                                              # its CSS selector
)]

_JS = re.compile(r'''('(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|`(?:\\.|[^`\\])*`)|(/\*.*?\*/|(?<![:\\])//[^\n]*)''', re.S)
_CSS = re.compile(r'/\*.*?\*/', re.S)
_HTML_C = re.compile(r'<!--.*?-->', re.S)
_SCRIPT = re.compile(r'(<script\b[^>]*>)(.*?)(</script>)', re.S | re.I)
_STYLE = re.compile(r'(<style\b[^>]*>)(.*?)(</style>)', re.S | re.I)
_MAIN = re.compile(r'<main\b.*?</main>', re.S | re.I)


def strip_js(src: str) -> str:
    return _JS.sub(lambda m: m.group(1) if m.group(1) is not None else ' ', src)


def strip_html(src: str) -> str:
    src = _HTML_C.sub(' ', src)
    src = _SCRIPT.sub(lambda m: m.group(1) + strip_js(m.group(2)) + m.group(3), src)
    return _STYLE.sub(lambda m: m.group(1) + _CSS.sub(' ', m.group(2)) + m.group(3), src)


def stripped(path: Path) -> str:
    src = path.read_text(encoding='utf-8', errors='replace')
    ext = path.suffix.lower()
    if ext in ('.js', '.mjs'):
        return strip_js(src)
    if ext == '.css':
        return _CSS.sub(' ', src)
    if ext in ('.html', '.htm'):
        return strip_html(src)
    return src


def findings(text: str, where: str) -> list[str]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        clean = line
        for a in ALLOWED:
            clean = a.sub(' ', clean)
        for pat, name in FORBIDDEN:
            m = re.search(pat, clean, re.I)
            if m:
                out.append(f'{where}:{i}: {name}: {line.strip()[:160]}')
    return out


def theme_files() -> list[Path]:
    return sorted(p for p in HERE.iterdir()
                  if p.is_file() and p.suffix in ('.js', '.css', '.html') and not p.name.startswith('test_'))


class SelfTest(unittest.TestCase):
    """The scanner trips on the old wording and stays quiet on neutral wording and on comments."""

    def test_trips(self):
        for bad in ("toast('Badge earned: <b>' + b + '</b>')", "whereEl.innerHTML = n + ' pages · streak ' + s + 'd'",
                    "['streak3', '3-day streak', 'Explore on 3 days in a row']", "el('h2', {text: 'Code of the day'})",
                    "'+10 points'", "'Well done!'", ".pl-badge.got b{color:gold}", ".pl-toast{opacity:0}", "text: '✓ visited'", "text: '⚄ Random'", "'Hunt complete'"):
            self.assertTrue(findings(strip_js(bad), 'x'), bad)

    def test_quiet(self):
        for ok in ("/* no badges, streaks or praise toasts (owner addenda 38 and 39) */ var a = 1;",
                   "var streaks = 0; function drawStreaks() {}  // speed streaks",
                   "el('span', { cls: 'badge r-' + r[0] })", "'Random file (key r)'", "'Open the live tool'",
                   "'files not reached from any entry point'", "'Fly there'"):
            self.assertEqual(findings(strip_js(ok), 'x'), [], ok)


class ThemeScripts(unittest.TestCase):
    def test_theme_scripts_carry_no_reward_wording(self):
        bad = []
        for p in theme_files():
            bad += findings(stripped(p), p.name)
        self.assertEqual(bad, [], '\n'.join(bad))

    def test_play_js_keeps_nothing(self):
        js = strip_js((HERE / 'play.js').read_text(encoding='utf-8'))
        self.assertNotIn('setItem', js)          # no progress, visits or days recorded
        self.assertNotRegex(js, r'AudioContext|Notification|IntersectionObserver')   # no chimes, nudges or scroll counting
        self.assertNotRegex(js, r'\b(award|toast|chime|checkBadges|refreshHud)\s*\(')


class BuiltPages(unittest.TestCase):
    def test_built_fixture_site(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            site = make_site(tmp)
            inject.run(site, quiet=True)
            d = json.loads((site / 'theme/play-index.json').read_text(encoding='utf-8'))
            self.assertNotIn('hunts', d)
            self.assertEqual(d['cut'], GRAPH['cut'])
            files = sorted(p for p in site.rglob('*') if p.is_file() and p.suffix in ('.html', '.js', '.css'))
            self.assertTrue(any(p.name == 'play.js' for p in files))
            bad = []
            for p in files:
                bad += findings(stripped(p), p.relative_to(site).as_posix())
            self.assertEqual(bad, [], '\n'.join(bad))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @unittest.skipUnless(os.environ.get('REWARD_SCAN_SITE'), 'set REWARD_SCAN_SITE=<built explore-code folder>')
    def test_real_build(self):
        site = Path(os.environ['REWARD_SCAN_SITE'])
        self.assertTrue((site / 'index.html').is_file(), site)
        # Titles copied from build_graph.json name estate code (a section can be called "V2 Badges Labels"): not product wording.
        g = json.loads((site / 'build_graph.json').read_text(encoding='utf-8')) if (site / 'build_graph.json').is_file() else {}
        titles = {x.get('title', '') for k in ('sections', 'files') for x in g.get(k, [])}
        titles |= {re.sub(r' and \d+ more files?$', '', t.split(' — ', 1)[-1]) for t in list(titles)}   # the parts a page shows alone
        quoted = sorted(titles - {''}, key=len, reverse=True)
        quoted = [q for q in quoted if any(re.search(pat, '>' + q, re.I) for pat, _ in FORBIDDEN)]
        bad, n = [], 0
        for p in sorted(site.rglob('*')):
            if not p.is_file() or p.suffix not in ('.html', '.js', '.css'):
                continue
            rel = p.relative_to(site).as_posix()
            asset = rel.startswith(('theme/', 'pilot/'))
            if p.suffix != '.html' and not asset:
                continue
            text = stripped(p)
            if p.suffix == '.html' and not asset:
                text = _MAIN.sub(' ', text)
                for q in quoted:
                    text = text.replace(html.escape(q, quote=False), ' ').replace(q, ' ')
            n += 1
            bad += findings(text, rel)
        self.assertGreater(n, 0)
        self.assertEqual(bad, [], '\n'.join(bad[:80]))


if __name__ == '__main__':
    unittest.main()
