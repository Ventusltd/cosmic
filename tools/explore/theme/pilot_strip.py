#!/usr/bin/env python3
"""Drone View: the bytes a phone downloads. Comments out of the served copy, sources unchanged (B14, INDEX 52).

    python3 tools/explore/theme/pilot_strip.py [--report] [THEME]     # what each file serves, and the first load

inject.py calls served(path) for every Drone View script, style sheet and the page when it writes the site. The
repository keeps every file exactly as written; only the copy under explore-code/pilot/ is lighter.

What is taken out, and nothing more:
  - JavaScript: // and /* */ comments, the indentation at the start of a line and spaces at its end. A real tokenizer
    walks the file: text in quotes, template literals (with their ${ } parts) and regular expression literals pass
    through untouched. Every line break is kept, so a line number in a phone's error is the line in the repository.
    Spaces inside a line are kept as they are (no renaming, no reordering, no joining of lines).
  - CSS: /* */ comments, indentation and end-of-line spaces; text in quotes and url(...) untouched; line breaks kept.
  - The page: <!-- --> comments, except the two markers inject.py writes after; never inside <script> or <style>.
What is kept byte for byte:
  - a comment that carries a licence or a copyright notice (licence, license, copyright, (c), SPDX, CERN-OHL, MIT,
    Apache), and any /*! ... */ comment;
  - a whole file that holds code vendored verbatim (the photon rule: LICENSE-MANIFEST.md names such a file in a row
    that says "verbatim", or the file's own provenance line pins a repository commit beside the word verbatim).
    Those files are served exactly as in the repository, so the vendored blocks stay the bytes their repo@sha names.
If the tokenizer meets anything it cannot follow (an unclosed string, comment, template or regular expression), the
file is served whole. Standard library only. Deterministic: the same source always gives the same bytes.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEEP_RE = re.compile(r'licen[cs]e|copyright|\(c\)|©|SPDX|CERN-OHL|\bMIT\b|Apache', re.I)
MARKERS = ('<!--pilot-module-css-->', '<!--pilot-module-js-->')


class Unsafe(Exception):
    pass


# ---------------------------------------------------------------- JavaScript
# After one of these keywords a '/' starts a regular expression; after any other word, a number, ')' or ']' it divides.
REGEX_AFTER_WORD = {'return', 'typeof', 'instanceof', 'in', 'of', 'new', 'delete', 'void', 'throw', 'case', 'do',
                    'else', 'yield', 'await'}
ID_START = re.compile(r'[A-Za-z_$\u0080-￿]')
ID_CHAR = re.compile(r'[A-Za-z0-9_$\u0080-￿]*')
NUM_RE = re.compile(r'(?:0[xXoObB][0-9a-fA-F_]+n?|(?:\d[\d_]*\.?[\d_]*|\.\d[\d_]*)(?:[eE][+-]?\d+)?n?)')
LINE_TERM = '\n  '


def _ws_run(parts: list[str]) -> str:
    """What a run of spaces and removed comments becomes: its line breaks, or one space when it has none."""
    n = sum(p.count('\n') for p in parts)
    return '\n' * n if n else ' '


def strip_js(src: str) -> str:
    """Comments, indentation and line-end spaces out; strings, templates and regular expressions untouched.
    Raises Unsafe when the source cannot be followed to its end."""
    out: list[str] = []
    i, n = 0, len(src)
    run: list[str] = []          # pending whitespace and removed comments
    prev = ''                    # the last significant token's kind: 'word:<w>', 'num', 'str', 'regex', 'tmpl', or the punctuator
    braces: list[str] = []       # '{' for a block or object, '${' for a template's expression

    def flush():
        if run:
            s = _ws_run(run)
            if out and s == ' ' and (out[-1].endswith('\n') or out[-1].endswith(' ')):
                s = ''
            if s.startswith('\n') and out:
                out[-1] = out[-1].rstrip(' \t')
            if s:
                out.append(s)
            run.clear()

    def emit(tok: str, kind: str):
        nonlocal prev
        flush()
        out.append(tok)
        prev = kind

    def regex_ok() -> bool:
        if prev == '':
            return True
        if prev.startswith('word:'):
            return prev[5:] in REGEX_AFTER_WORD
        if prev in ('num', 'str', 'regex', 'tmpl', ')', ']'):
            return False
        if prev == '}':
            return True          # after a block; an object literal is never divided in this code (the acorn check proves it)
        return True              # after any other punctuator or operator

    def scan_template(j: int) -> tuple[int, bool]:
        """From just after ` (or after the } that ends ${...}): to the end of the template text. Returns (index after
        the closing ` or after '${', True if it stopped at '${')."""
        while j < n:
            c = src[j]
            if c == '\\':
                j += 2; continue
            if c == '`':
                return j + 1, False
            if c == '$' and j + 1 < n and src[j + 1] == '{':
                return j + 2, True
            j += 1
        raise Unsafe('unclosed template literal')

    while i < n:
        c = src[i]
        if c in ' \t\r\n\v\f ﻿  ':
            j = i
            while j < n and src[j] in ' \t\r\n\v\f ﻿  ':
                j += 1
            run.append(src[i:j].replace('\r\n', '\n').replace('\r', '\n').replace(' ', '\n').replace(' ', '\n'))
            i = j; continue
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            j = i + 2
            while j < n and src[j] not in LINE_TERM:
                j += 1
            body = src[i:j]
            if KEEP_RE.search(body):
                flush(); out.append(body)          # kept as written; prev unchanged (a comment is not a token)
            else:
                run.append('')
            i = j; continue
        if c == '/' and i + 1 < n and src[i + 1] == '*':
            j = src.find('*/', i + 2)
            if j < 0:
                raise Unsafe('unclosed comment')
            body = src[i:j + 2]
            if body.startswith('/*!') or KEEP_RE.search(body):
                flush(); out.append(body)
            else:
                run.append('\n' * body.count('\n'))
            i = j + 2; continue
        if c in '\'"':
            j = i + 1
            while j < n and src[j] != c:
                if src[j] == '\\':
                    j += 2; continue
                if src[j] == '\n':
                    raise Unsafe('line break inside a string')
                j += 1
            if j >= n:
                raise Unsafe('unclosed string')
            emit(src[i:j + 1], 'str'); i = j + 1; continue
        if c == '`':
            j, expr = scan_template(i + 1)
            emit(src[i:j], 'tmpl' if not expr else '${')
            if expr:
                braces.append('${')
            i = j; continue
        if c == '/' and regex_ok():
            j, cls = i + 1, False
            while j < n:
                d = src[j]
                if d == '\\':
                    j += 2; continue
                if d == '\n':
                    raise Unsafe('line break inside a regular expression')
                if cls:
                    if d == ']':
                        cls = False
                elif d == '[':
                    cls = True
                elif d == '/':
                    break
                j += 1
            if j >= n:
                raise Unsafe('unclosed regular expression')
            j += 1
            m = ID_CHAR.match(src, j)
            j = m.end()
            emit(src[i:j], 'regex'); i = j; continue
        if ID_START.match(c) or c == '\\':
            m = ID_CHAR.match(src, i + 1)
            j = m.end()
            emit(src[i:j], 'word:' + src[i:j]); i = j; continue
        if c.isdigit() or (c == '.' and i + 1 < n and src[i + 1].isdigit()):
            m = NUM_RE.match(src, i)
            j = m.end() if m and m.end() > i else i + 1
            emit(src[i:j], 'num'); i = j; continue
        if c == '{':
            braces.append('{'); emit(c, '{'); i += 1; continue
        if c == '}':
            if braces and braces[-1] == '${':
                braces.pop()
                j, expr = scan_template(i + 1)
                emit(src[i:j], 'tmpl' if not expr else '${')
                if expr:
                    braces.append('${')
                i = j; continue
            if braces:
                braces.pop()
            emit(c, '}'); i += 1; continue
        # punctuators: take the longest of the common multi-character ones so '/=' and '=>' are one token
        for p in ('>>>=', '...', '===', '!==', '**=', '<<=', '>>=', '>>>', '&&=', '||=', '??=', '=>', '==', '!=', '<=',
                  '>=', '&&', '||', '??', '?.', '++', '--', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '**', '<<', '>>'):
            if src.startswith(p, i):
                if p == '?.' and i + 2 < n and src[i + 2].isdigit():
                    continue
                emit(p, p); i += len(p); break
        else:
            emit(c, c); i += 1
    if braces:
        raise Unsafe('unbalanced braces')
    flush()
    return ''.join(out).lstrip(' ').rstrip(' ')


# ---------------------------------------------------------------- CSS
def strip_css(src: str) -> str:
    out, i, n = [], 0, len(src)   # out: (text, kept as written)
    while i < n:
        c = src[i]
        if c == '/' and src.startswith('/*', i):
            j = src.find('*/', i + 2)
            if j < 0:
                raise Unsafe('unclosed comment')
            body = src[i:j + 2]
            if body.startswith('/*!') or KEEP_RE.search(body):
                out.append((body, True))
            else:
                out.append(('\n' * body.count('\n') if '\n' in body else ' ', False))
            i = j + 2; continue
        if c in '\'"':
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == '\\' else 1
            if j >= n:
                raise Unsafe('unclosed string')
            out.append((src[i:j + 1], True)); i = j + 1; continue
        if src.startswith('url(', i):
            j = src.find(')', i)
            if j < 0:
                raise Unsafe('unclosed url(')
            out.append((src[i:j + 1], True)); i = j + 1; continue
        out.append((c, False)); i += 1
    # indentation and line-end spaces go, line breaks stay; a kept comment, a string or a url(...) is never touched
    res, free = [], []

    def flush_free():
        if free:
            t = re.sub(r'[ \t]*\n[ \t]*', '\n', ''.join(free))
            res.append(t); free.clear()
    for text, kept in out:
        if kept:
            flush_free(); res.append(text)
        else:
            free.append(text)
    flush_free()
    return ''.join(res).lstrip(' \t').rstrip(' \t')


# ---------------------------------------------------------------- the page
RAW_RE = re.compile(r'(<(script|style)\b[^>]*>)(.*?)(</\2>)', re.S | re.I)
HTML_COMMENT_RE = re.compile(r'<!--(?!\[if)(.*?)-->', re.S)


def strip_html(src: str) -> str:
    keep: list[str] = []

    def hold(m):
        keep.append(m.group(0)); return f'\x00{len(keep) - 1}\x00'
    s = RAW_RE.sub(hold, src)
    s = HTML_COMMENT_RE.sub(lambda m: m.group(0) if (m.group(0) in MARKERS or KEEP_RE.search(m.group(1))) else '', s)
    return re.sub(r'\x00(\d+)\x00', lambda m: keep[int(m.group(1))], s)


# ---------------------------------------------------------------- vendored files (the photon rule)
def vendored_whole(theme: Path = HERE) -> set[str]:
    """Files served exactly as in the repository because they hold code vendored verbatim."""
    names: set[str] = set()
    man = theme / 'LICENSE-MANIFEST.md'
    if man.is_file():
        for ln in man.read_text(encoding='utf-8').split('\n'):
            cells = [c.strip() for c in ln.split('|')]
            if len(cells) < 7 or not re.fullmatch(r'[0-9a-f]{40}', cells[2] or ''):
                continue
            dest = cells[5]
            if 'verbatim' not in dest.lower():
                continue
            dest = re.sub(r'\b(?:used by|not copied|bound to)\b[^;)]*', '', dest)
            names.update(re.findall(r'pilot[a-z0-9-]*\.(?:js|css)', dest))
    pin = re.compile(r'verbatim', re.I)
    sha = re.compile(r'@[0-9a-f]{7,40}\b|\bblob [0-9a-f]{40}\b')
    for p in theme.glob('pilot*.js'):
        for ln in p.read_text(encoding='utf-8').split('\n'):
            if pin.search(ln) and sha.search(ln):
                names.add(p.name); break
    return names


_VENDORED: dict[str, set[str]] = {}


_SERVED: dict[tuple, bytes] = {}


def served(path: Path, theme: Path | None = None) -> bytes:
    """The bytes inject.py writes for this source file."""
    path = Path(path)
    theme = Path(theme) if theme else path.parent
    st = path.stat()
    key = (str(path.resolve()), st.st_mtime_ns, st.st_size, str(theme.resolve()))
    if key not in _SERVED:
        _SERVED[key] = _served(path, theme)
    return _SERVED[key]


def _served(path: Path, theme: Path) -> bytes:
    raw = path.read_bytes()
    name = path.name
    key = str(theme.resolve())
    if key not in _VENDORED:
        _VENDORED[key] = vendored_whole(theme)
    if name in _VENDORED[key] or not name.startswith('pilot'):
        return raw
    text = raw.decode('utf-8')
    try:
        if name.endswith('.js'):
            return strip_js(text).encode('utf-8')
        if name.endswith('.css'):
            return strip_css(text).encode('utf-8')
        if name.endswith('.html'):
            return strip_html(text).encode('utf-8')
    except Unsafe:
        return raw
    return raw


def why_whole(path: Path, theme: Path | None = None) -> str | None:
    """Why a file is served whole, or None when it is stripped."""
    path = Path(path); theme = Path(theme) if theme else path.parent
    if path.name in vendored_whole(theme):
        return 'vendored verbatim (photon rule)'
    if not path.name.startswith('pilot'):
        return 'not a Drone View file'
    text = path.read_text(encoding='utf-8')
    try:
        if path.name.endswith('.js'):
            strip_js(text)
        elif path.name.endswith('.css'):
            strip_css(text)
    except Unsafe as e:
        return f'the tokenizer stopped ({e}): served whole'
    return None


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith('--')]
    theme = Path(args[0]) if args else HERE
    rows = []
    for p in sorted(theme.iterdir()):
        if p.name.startswith('pilot') and p.suffix in ('.js', '.css', '.html'):
            a, b = p.stat().st_size, len(served(p, theme))
            rows.append((p.name, a, b, why_whole(p, theme) or ''))
    for r in rows:
        print(f'{r[0]:28s} {r[1]:>8,} {r[2]:>8,}  {r[3]}')
    print(f'{"total":28s} {sum(r[1] for r in rows):>8,} {sum(r[2] for r in rows):>8,}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
