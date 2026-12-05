"""Tests for the FEEDER-47 engineering-domain player (run: python3 test_FEEDER-47.py)."""
import importlib.util
import os

_spec = importlib.util.spec_from_file_location('feeder47', os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                      'FEEDER-47.py'))
F = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F)


def _rec(**kw):
    r = {'title': 'Cable Rating', 'kind': 'Python module', 'repo': 'demo', 'path': 'tools/cable_rating.py',
         'folder_hierarchy': ['demo', 'tools'], 'defines': [], 'ctx': {}}
    r.update(kw)
    return r


def test_iec60287_and_voltage():
    src = '# IEC 60287 continuous rating for a 33kV cable\ndef cable_rating(r):\n    return r * derate\n'
    out = F.translate(_rec(defines=['cable_rating']), src)
    text = ' '.join(out.values())
    assert 'IEC 60287' in text and '33kV' in text and '`cable_rating`' in text


def test_haversine_structure_without_word():
    src = 'function dist(a,b){const R=6371;return 2*R*Math.asin(Math.sqrt(Math.sin(1)**2));}'
    out = F.translate(_rec(kind='script', defines=['dist']), src)
    assert 'great-circle' in out['synopsis'] and 'haversine' not in ' '.join(out.values()).lower()


def test_no_invented_source_or_banned_words():
    out = F.translate(_rec(title='Plain'), 'def add(a, b):\n    return a + b\n')
    text = ' '.join(out.values())
    assert 'REPD' not in text and 'NESO' not in text and not F.BANNED.search(text)


if __name__ == '__main__':
    for k, v in list(globals().items()):
        if k.startswith('test_'):
            v()
    print('ok')
