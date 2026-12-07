"""pointer_from_log.py (IG6): the evidence lines of a preview-check log become what drone_seal.py live needs."""
from __future__ import annotations

import base64, hashlib, importlib.util, json
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('pointer_from_log', HERE / 'pointer_from_log.py')
pl = importlib.util.module_from_spec(spec); spec.loader.exec_module(pl)
G = '202612070200-abcdef1'


def line(kind, body, gen=G, sha=None):
    return (f'2026-12-07T02:00:00.1234567Z drone-view-evidence {kind} {gen} {sha or hashlib.sha256(body).hexdigest()} '
            f'{base64.b64encode(body).decode()}')


def evidence(msha_in_check=None):
    manifest = json.dumps({'generation': G, 'files': {'index.html': 'f' * 64}}, indent=1).encode() + b'\n'
    msha = hashlib.sha256(manifest).hexdigest()
    check = json.dumps({'generation': G, 'manifest_sha256': msha_in_check or msha,
                        'chromium_mobile': {'result': 'pass'}, 'webkit': {'result': 'pass'}}).encode()
    return manifest, check


def test_log_to_files_byte_for_byte(tmp_path):
    manifest, check = evidence()
    log = '\n'.join(['noise', line('manifest', manifest), line('check', check), 'more noise'])
    assert pl.write(pl.read(log), tmp_path) == [G]
    assert (tmp_path / f'pilot-{G}' / 'manifest.json').read_bytes() == manifest
    assert (tmp_path / f'check-{G}.json').read_bytes() == check


def test_refuses_a_line_that_does_not_match_its_sha(tmp_path):
    manifest, check = evidence()
    with pytest.raises(SystemExit, match='does not match'):
        pl.read(line('manifest', manifest, sha='0' * 64))


def test_refuses_a_check_that_saw_another_manifest(tmp_path):
    manifest, check = evidence(msha_in_check='1' * 64)
    with pytest.raises(SystemExit, match='saw manifest'):
        pl.write(pl.read('\n'.join([line('manifest', manifest), line('check', check)])), tmp_path)


def test_refuses_a_log_without_evidence(tmp_path):
    with pytest.raises(SystemExit, match='no drone-view-evidence'):
        pl.read('nothing here')
