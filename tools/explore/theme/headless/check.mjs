// The small reporter the headless tests share (house form of test_gridnav_core.mjs: plain checks, one summary line).
//   const t = suite('name'); t.ok('what must hold', () => assert...); t.skip('why'); await t.done(page);
import assert from 'node:assert/strict';
export { assert };
export function suite(name) {
  const t0 = performance.now(), quiet = process.env.HEADLESS_QUIET === '1';
  let n = 0, skipped = 0, pending = 0; const notes = [];
  return {
    /** A check. opts.unless: a reason such as 'not built yet: WIDE-132 (pkg/B11)'. With it, a failure is reported as
        xfail and the run stays green, as test_highway_rules.py does for features not in the tree; HEADLESS_STRICT=1
        (the release gate) turns every xfail into a failure. */
    ok(what, fn, opts = {}) {
      try { const r = fn(); n++; if (!quiet) console.log(`  ok  ${what}${r !== undefined && r !== null && typeof r !== 'object' ? ': ' + r : ''}`); return r; }
      catch (e) {
        if (opts.unless && process.env.HEADLESS_STRICT !== '1') { pending++; console.log(`  xfail ${what} (${opts.unless}): ${String(e.message).split('\n')[0]}`); return undefined; }
        console.log(`  FAIL ${what}`); throw e;
      }
    },
    /** Something could not be tested here (no data, no node). HEADLESS_NOSKIP=1 makes that a failure: a gate on a
        machine that has the data should not go green on a skip. */
    skip(why) { if (process.env.HEADLESS_NOSKIP === '1') { console.log(`  FAIL skipped: ${why}`); throw new Error('skipped, and HEADLESS_NOSKIP=1: ' + why); } skipped++; console.log(`  skip ${why}`); },
    note(text) { notes.push(text); if (!quiet) console.log(`  note ${text}`); },
    seconds() { return (performance.now() - t0) / 1000; },
    /** Last line: the count and the wall time. Pass the pages so promise rejections nobody handled are seen first. */
    async done(...pages) {
      for (const p of pages) { const bad = await p.done(); assert.deepEqual(bad.map(b => b.kind + ': ' + b.message), [], 'the page reported problems'); }
      console.log(`headless ${name}: ${n} checks passed${pending ? ', ' + pending + ' xfail' : ''}${skipped ? ', ' + skipped + ' skipped' : ''} in ${((performance.now() - t0) / 1000).toFixed(2)} s`);
    }
  };
}
/** A JavaScript block a browser test keeps in a Python raw string (NAME = r"""..."""), so the same instrument runs here. */
export function twinBlock(pyText, name) {
  const m = new RegExp('^' + name + '\\s*=\\s*r?(?:"""|\'\'\')([\\s\\S]*?)(?:"""|\'\'\')', 'm').exec(pyText);
  return m ? m[1].trim() : null;
}
