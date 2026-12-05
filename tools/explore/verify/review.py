#!/usr/bin/env python3
"""tools/explore/verify/review.py - static review scan of the team's new/changed code under tools/explore/.

Flags, with file:line, for a human reviewer to confirm (a flag is a CANDIDATE, not a verdict):
  network     urllib/requests/http.client/socket/fetch/XMLHttpRequest/WebSocket to anything but localhost
  write       open(...,'w'/'a'), write_text/bytes, json.dump to a path, makedirs, copy: path shown so the reviewer can
              see whether it is under /tmp, the agent's folder or an --out argument
  delete      os.remove/unlink/rmdir, shutil.rmtree, Path.unlink, rm -rf
  git         subprocess/os.system running git (read-only plumbing is noted, mutation is HIGH)
  exec        eval/exec/compile/new Function/pickle.load/yaml.load/subprocess shell=True
  secret      token-, key- or password-shaped literals
  religion    words from vaccines.RELIGIOUS_WORDS in comments and strings
  privacy     Kuiper check_proof.leaks digest match
  tests       test functions with no assertion

    python review.py FILE_OR_DIR ... [--json out.json]
"""
import ast
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vaccines as V  # noqa: E402

RULES = [
    ('network', 'HIGH', re.compile(r'\burllib\.request\b|\brequests\.(get|post|put|delete|Session)\b|\bhttp\.client\b|'
                                    r'\bsocket\.(socket|create_connection)\b|\burlopen\(|\bfetch\(\s*[\'"`]https?://|'
                                    r'new\s+WebSocket\(|XMLHttpRequest|\bcurl\b|\bwget\b|gh\s+api')),
    ('delete', 'HIGH', re.compile(r'\bos\.(remove|unlink|rmdir|removedirs)\(|shutil\.rmtree\(|\.unlink\(|\brm\s+-[rf]+|'
                                   r'fs\.(rm|rmSync|unlink|unlinkSync|rmdirSync)\(')),
    ('git', 'HIGH', re.compile(r'[\'"]git[\'"]\s*,|[\'"]git\s+(commit|push|add|reset|checkout|rm|clean|rebase|merge|tag)|'
                                r'os\.system\([^)]*git')),
    ('exec', 'HIGH', re.compile(r'(?<![\w.])(eval|exec)\(|new\s+Function\(|pickle\.loads?\(|yaml\.load\(|shell\s*=\s*True|'
                                 r'os\.system\(|child_process|execSync\(')),
    ('secret', 'HIGH', re.compile(r'(ghp_|github_pat_|sk-[A-Za-z0-9]{20}|AKIA[0-9A-Z]{16}|xox[bp]-)|'
                                   r'(?:[Aa][Pp][Ii][_-]?[Kk][Ee][Yy]|[Ss]ecret|[Pp]assword|passwd|[Tt]oken)\s*[:=]\s*[\'"][^\'"]{8,}[\'"]')),
    ('write', 'MEDIUM', re.compile(r'open\([^)]*[\'"][wa]b?\+?[\'"]|\.write_(text|bytes)\(|\bos\.makedirs\(|shutil\.(copy|move)|'
                                    r'fs\.(writeFileSync|writeFile|mkdirSync)\(')),
]
CODE_EXT = ('.py', '.js', '.mjs', '.html', '.css', '.sh')


def files_under(paths):
    for p in paths:
        if os.path.isfile(p):
            yield p
        else:
            for dp, dns, fns in os.walk(p):
                dns[:] = sorted(d for d in dns if d not in V.SKIP_DIRS)
                for f in sorted(fns):
                    if f.endswith(CODE_EXT + ('.md', '.json')):
                        yield os.path.join(dp, f)


def comments_and_strings(path, text):
    """(line, text) of comments and string literals (Python via tokenize; others via a regex)."""
    out = []
    if path.endswith('.py'):
        import io as _io
        import tokenize
        try:
            for tok in tokenize.generate_tokens(_io.StringIO(text).readline):
                if tok.type in (tokenize.COMMENT, tokenize.STRING):
                    out.append((tok.start[0], tok.string))
        except Exception:
            pass
        return out
    for m in re.finditer(r'//[^\n]*|/\*.*?\*/|<!--.*?-->|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`[^`]*`|>[^<>]+<', text, re.S):
        out.append((text.count('\n', 0, m.start()) + 1, m.group(0)))
    return out


def asserts_missing(path, text):
    res = []
    if not (os.path.basename(path).startswith('test') and path.endswith('.py')):
        return res
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        return [(e.lineno or 0, 'test file does not parse')]
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test'):
            src = ast.get_source_segment(text, node) or ''
            if not re.search(r'\bassert|self\.assert|self\.fail|pytest\.raises|assertRaises|check\w*\(|expect\(|verify\w*\(', src):
                res.append((node.lineno, 'test %s has no assertion' % node.name))
            elif re.fullmatch(r'\s*def [^\n]*\n(\s*("""[^"]*"""|#[^\n]*)\n)*\s*(self\.)?assert(True)?\(?\s*True\)?\s*', src):
                res.append((node.lineno, 'test %s asserts only True' % node.name))
    return res


def scan(path):
    text = V._read(path)
    lines = text.split('\n')
    flags = []
    is_test = os.path.basename(path).startswith('test')
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if path.endswith('.md') or path.endswith('.json'):
            break
        for kind, sev, rx in RULES:
            if rx.search(line):
                if kind == 'network' and re.search(r'127\.0\.0\.1|localhost', line):
                    continue
                if kind == 'exec' and re.search(r'\.exec\(|re\.compile|regex|RegExp|\bexec\(\s*\)', line):
                    continue
                if kind == 'exec' and s.startswith(('#', '//', '*', "'", '"')):
                    continue
                if kind in ('network', 'git', 'exec', 'delete') and re.search(r'[\'"].*\b(fetch|eval|exec|git|urlopen|rm)\b.*[\'"]\s*[,:)]', line) and \
                        re.search(r'(re\.compile|RX|PAT|WORDS|=\s*\(|\'process\'|\'network\')', line):
                    continue  # a pattern table that detects the call, not a call
                sev2 = sev
                if kind == 'git' and not re.search(r'[\'"](commit|push|add|reset|checkout|clean|rebase|merge|tag|rm|config|remote)[\'"\s]', line):
                    sev2 = 'LOW'  # read-only git plumbing (rev-parse, ls-files, cat-file, log)
                if kind == 'delete' and re.search(r'tmp|tempfile|mkdtemp|TemporaryDirectory', line):
                    sev2 = 'LOW'
                if kind == 'network' and re.search(r'assert(IsNone|NotIn|False)|re\.search', line):
                    sev2 = 'LOW'  # a test asserting the call is absent
                if kind == 'write' and re.search(r'/tmp|tmp|args\.out|\bout\b|OUT|outdir|out_dir', line):
                    sev2 = 'LOW'
                if is_test and sev2 != 'HIGH':
                    sev2 = 'LOW'
                flags.append((sev2, kind, n, s[:160]))
    rx = re.compile(r'\b(%s)\b' % '|'.join(map(re.escape, V.RELIGIOUS_WORDS)), re.I)
    seen = set()
    for n, t in comments_and_strings(path, text) if not path.endswith(('.md', '.json')) else enumerate(lines, 1):
        for m in rx.finditer(t):
            w = m.group(1).lower()
            if (n, w) in seen:
                continue
            seen.add((n, w))
            guard = len(set(x.lower() for x in rx.findall(t))) >= 4 and '|' in t  # a detector's word list
            sev = 'LOW' if w == 'vedic' or guard else 'MEDIUM'  # VEDIC is the estate's existing statement name; reported, not ranked high
            flags.append((sev, 'religion', n, '"%s" in %s' % (m.group(1), ' '.join(t.split())[:120])))
    if V._leaks()(text):
        flags.append(('HIGH', 'privacy', 0, '%d token(s) match a non-public digest' % V._leaks()(text)))
    for n, msg in asserts_missing(path, text):
        flags.append(('MEDIUM', 'tests', n, msg))
    return flags


def main(argv):
    out_json = None
    if '--json' in argv:
        i = argv.index('--json')
        out_json = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    allf = {}
    for p in files_under(argv):
        allf[p] = scan(p)
    order = {'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}
    rows = sorted(((sev, kind, p, n, s) for p, fl in allf.items() for sev, kind, n, s in fl), key=lambda r: (order[r[0]], r[1], r[2], r[3]))
    for r in rows:
        print('%-6s %-8s %s:%d  %s' % r)
    if out_json:
        json.dump([dict(zip(('severity', 'kind', 'file', 'line', 'text'), r)) for r in rows], open(out_json, 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
