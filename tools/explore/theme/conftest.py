"""conftest.py: on the build machine a test may start a browser only inside the shared browser slot.

Why. The build machine has two cores and many agents. One browser runs at a time, taken in turn through
/tmp/vk/build/bin/brun.sh, which keeps the lock file /tmp/vk/build/locks/browser.lock open while its command runs.
Twice on 6 December 2026 a browser was started outside the slot by mistake (a -k filter does not keep out a test
that uses a browser fixture), and a timing test in another agent's run may have gone red because of it.

What it does. Before a test that uses a fixture named browser, page or context is set up, and before Playwright
launches or connects to a browser, it checks that this process, or one of those that started it, holds the slot's lock file open.
brun.sh does; so does a gate that takes the lock itself. If not, the test fails with one plain sentence that says
what to type, and no browser starts. Tests that need no browser, and tests that skip, are not touched. Playwright is
imported here only at the moment a test is about to be refused.

Where it does nothing. On a machine that has no slot (no /tmp/vk/build/locks/browser*.lock: CI, a laptop).
PILOT_BROWSER_SLOT=<folder> names another lock folder; PILOT_BROWSER_SLOT=off switches the guard off (for the push
holder, if the guard itself is ever at fault). If /proc cannot be read the guard lets the test run.
"""
import glob
import os
import sys

import pytest

_SLOT = os.environ.get('PILOT_BROWSER_SLOT', '/tmp/vk/build/locks')
_FIXTURES = ('browser', 'page', 'context')
_SENTENCE = ('This test starts a browser, and on this machine a browser may start only inside the shared slot. '
             'Run it through brun.sh, for example: /tmp/vk/build/bin/brun.sh <your id> python3 -m pytest -q <this test file> '
             '(a -k filter does not keep a browser test out; the rules are in /tmp/vk/build/RULES.md).')


def _slot_locks():
    """(device, inode) of each lock file of the slot; empty when this machine has none or the guard is off."""
    found = set()
    if _SLOT != 'off':
        for path in glob.glob(os.path.join(_SLOT, 'browser*.lock')):
            try:
                st = os.stat(path)
                found.add((st.st_dev, st.st_ino))
            except OSError:
                pass
    return found


_LOCKS = _slot_locks()
_inside = None


def inside_slot():
    """True when this process, or one that started it, holds a lock file of the slot open; True too when there is no slot."""
    global _inside
    if _inside is None:
        _inside = _walk()
    return _inside


def _walk():
    if not _LOCKS:
        return True
    pid = os.getpid()
    for _ in range(64):
        try:
            for fd in os.listdir('/proc/%d/fd' % pid):
                try:
                    st = os.stat('/proc/%d/fd/%s' % (pid, fd))
                except OSError:
                    continue
                if (st.st_dev, st.st_ino) in _LOCKS:
                    return True
            with open('/proc/%d/stat' % pid) as f:
                pid = int(f.read().rsplit(')', 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return True                      # cannot tell: let the test run
        if pid <= 1:
            return False
    return False


def _refuse_outside_slot():
    if not inside_slot():
        pytest.fail(_SENTENCE, pytrace=False)


def _wrap_playwright():
    """Once Playwright has been imported by a test file, make its ways of starting a browser ask first."""
    cls = getattr(sys.modules.get('playwright.sync_api'), 'BrowserType', None)
    if cls is None or getattr(cls, '_slot_guarded', False):
        return

    def asking(inner):
        def call(self, *args, **kwargs):
            _refuse_outside_slot()
            return inner(self, *args, **kwargs)
        call.__name__ = getattr(inner, '__name__', 'call')
        call.__doc__ = getattr(inner, '__doc__', None)
        return call

    for name in ('launch', 'launch_persistent_context', 'connect', 'connect_over_cdp'):
        inner = getattr(cls, name, None)
        if inner is not None:
            setattr(cls, name, asking(inner))
    cls._slot_guarded = True


def pytest_report_header(config):
    if _LOCKS:
        return 'browser slot: %s' % ('inside (this run may start a browser)' if inside_slot()
                                     else 'OUTSIDE: tests that start a browser will be refused; use brun.sh')
    return None


def pytest_collection_finish(session):
    if _LOCKS:
        _wrap_playwright()


def _playwright_present():
    try:
        import playwright.sync_api  # noqa: F401
    except Exception:
        return False                     # absent, or the pilot gate's stand-in: no browser can start, nothing to guard
    return True


def pytest_runtest_setup(item):
    # Not tryfirst, on purpose: skip marks are judged first, so a test that skips is never refused. This still runs
    # before pytest sets up the test's fixtures.
    if not _LOCKS:
        return
    _wrap_playwright()
    if set(_FIXTURES) & set(getattr(item, 'fixturenames', ())) and not inside_slot() and _playwright_present():
        _refuse_outside_slot()
